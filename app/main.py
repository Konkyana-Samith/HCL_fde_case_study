import json
import logging
import math
import os
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .auth import AuthError, Authenticator, User, parse_users
from .config import Settings
from .embedder import load_embedder
from .guard import RateLimiter, mask_pii
from .reports import summarize_unanswered
from .retriever import Retriever, load_docs

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("docs_qa")
settings = Settings.from_env()
STATIC_DIR = Path(__file__).parent / "static"

ANY_ROLE = ("admin", "editor", "manager")
EDITORS = ("editor",)
REPORT_READERS = ("editor", "manager")
MANAGERS = ("manager",)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class DocIn(BaseModel):
    doc_id: str = Field(pattern=r"^[A-Za-z0-9-]{1,20}$")
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=20_000)


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _log(event: str, **fields) -> None:
    log.info(json.dumps({"event": event, "ts": _now(), **fields}))


def _append_jsonl(path: str, entry: dict) -> None:
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError as exc:
        log.warning("could not write %s: %s", path, exc)


def _load_suggestions(path: str) -> list[dict]:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f).get("suggestions", [])
    except FileNotFoundError:
        return []


@asynccontextmanager
async def lifespan(app: FastAPI):
    started = time.perf_counter()
    app.state.auth = Authenticator(parse_users(settings.auth_users))
    app.state.docs = load_docs(settings.docs_path)
    app.state.embedder = load_embedder(settings)
    app.state.retriever = Retriever(app.state.docs, settings, app.state.embedder)
    app.state.docs_lock = threading.Lock()
    app.state.write_lock = threading.Lock()
    app.state.suggestions = _load_suggestions(settings.suggestions_path)
    app.state.limiter = RateLimiter(settings.rate_limit_per_minute)
    _log(
        "index_ready",
        mode=app.state.retriever.mode,
        docs=len(app.state.docs),
        chunks=len(app.state.retriever.chunks),
        auth_configured=app.state.auth.configured,
        seconds=round(time.perf_counter() - started, 2),
    )
    yield


app = FastAPI(title="Solstice Docs Q&A", lifespan=lifespan, docs_url="/api-docs", redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.exception_handler(AuthError)
async def auth_error_handler(request: Request, exc: AuthError):
    headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None
    return JSONResponse({"detail": exc.message}, status_code=exc.status, headers=headers)


def require(*roles: str):
    def dependency(request: Request, authorization: str | None = Header(default=None)) -> User:
        return request.app.state.auth.authorize(authorization, roles)

    return dependency


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health(request: Request):
    retriever = request.app.state.retriever
    ready = len(retriever.chunks) > 0
    body = {
        "status": "ok" if ready else "no_documents",
        "mode": retriever.mode,
        "docs": len(request.app.state.docs),
        "chunks": len(retriever.chunks),
        "auth_configured": request.app.state.auth.configured,
    }
    return JSONResponse(body, status_code=200 if ready else 503)


@app.get("/suggestions")
def suggestions(request: Request):
    return {"suggestions": request.app.state.suggestions, "support_email": settings.support_email}


@app.get("/me")
def me(user: User = Depends(require(*ANY_ROLE))):
    return {"name": user.name, "role": user.role}


@app.post("/ask")
def ask(body: AskRequest, request: Request, user: User = Depends(require(*ANY_ROLE))):
    request_id = uuid.uuid4().hex[:12]
    retry_after = request.app.state.limiter.check(user.name)
    if retry_after:
        _log("rate_limited", request_id=request_id, user=user.name)
        return JSONResponse(
            {"detail": "Too many questions. Please wait a moment."},
            status_code=429,
            headers={"Retry-After": str(math.ceil(retry_after))},
        )

    started = time.perf_counter()
    result = request.app.state.retriever.ask(body.question.strip())
    _log(
        "ask",
        request_id=request_id,
        user=user.name,
        role=user.role,
        answered=result.answered,
        reason=result.reason,
        doc_id=result.doc_id,
        coverage=result.coverage,
        cosine=result.cosine,
        latency_ms=round((time.perf_counter() - started) * 1000, 1),
    )
    if not result.answered:
        entry = {
            "request_id": request_id,
            "question": mask_pii(result.question),
            "reason": result.reason,
            "coverage": result.coverage,
            "cosine": result.cosine,
            "ts": _now(),
        }
        _log("unanswered", **entry)
        with request.app.state.write_lock:
            _append_jsonl(settings.unanswered_path, entry)
    return {**result.to_dict(), "request_id": request_id, "support_email": settings.support_email}


def _save_docs_and_reindex(app_state, docs: list[dict]) -> Retriever:
    new_retriever = Retriever(docs, settings, app_state.embedder)
    tmp_path = f"{settings.docs_path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump({"docs": docs}, f, indent=2)
    os.replace(tmp_path, settings.docs_path)
    app_state.docs = docs
    app_state.retriever = new_retriever
    return new_retriever


def _audit(app_state, user: User, action: str, doc_id: str) -> None:
    entry = {"ts": _now(), "user": user.name, "role": user.role, "action": action, "doc_id": doc_id}
    _log("audit", **entry)
    with app_state.write_lock:
        _append_jsonl(settings.audit_path, entry)


@app.get("/docs")
def list_docs(request: Request, user: User = Depends(require(*EDITORS))):
    return {"docs": request.app.state.docs}


@app.post("/docs")
def upsert_doc(doc: DocIn, request: Request, user: User = Depends(require(*EDITORS))):
    state = request.app.state
    with state.docs_lock:
        docs = [d for d in state.docs if d["doc_id"] != doc.doc_id]
        action = "updated" if len(docs) < len(state.docs) else "added"
        docs.append(doc.model_dump())
        retriever = _save_docs_and_reindex(state, docs)
    _audit(state, user, action, doc.doc_id)
    return {"doc_id": doc.doc_id, "action": action, "docs": len(docs), "chunks": len(retriever.chunks)}


@app.delete("/docs/{doc_id}")
def delete_doc(doc_id: str, request: Request, user: User = Depends(require(*EDITORS))):
    state = request.app.state
    with state.docs_lock:
        docs = [d for d in state.docs if d["doc_id"] != doc_id]
        if len(docs) == len(state.docs):
            raise HTTPException(status_code=404, detail=f"Doc '{doc_id}' not found")
        retriever = _save_docs_and_reindex(state, docs)
    _audit(state, user, "deleted", doc_id)
    return {"doc_id": doc_id, "action": "deleted", "docs": len(docs), "chunks": len(retriever.chunks)}


@app.get("/unanswered")
def unanswered(user: User = Depends(require(*REPORT_READERS))):
    report = summarize_unanswered(settings.unanswered_path)
    return {"total": sum(g["count"] for g in report), "topics": report}


@app.get("/audit")
def audit(limit: int = 100, user: User = Depends(require(*MANAGERS))):
    try:
        with open(settings.audit_path, encoding="utf-8") as f:
            entries = [json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:
        entries = []
    return {"entries": list(reversed(entries))[: max(1, min(limit, 1000))]}
