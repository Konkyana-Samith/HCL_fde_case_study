import hmac
import json
import logging
import math
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .config import Settings
from .embedder import load_embedder
from .guard import RateLimiter, mask_pii
from .reports import summarize_unanswered
from .retriever import Retriever, load_docs

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("docs_qa")
settings = Settings.from_env()
STATIC_DIR = Path(__file__).parent / "static"


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


def _log(event: str, **fields) -> None:
    log.info(json.dumps({"event": event, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **fields}))


def _load_suggestions(path: str) -> list[dict]:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f).get("suggestions", [])
    except FileNotFoundError:
        return []


@asynccontextmanager
async def lifespan(app: FastAPI):
    started = time.perf_counter()
    app.state.retriever = Retriever(load_docs(settings.docs_path), settings, load_embedder(settings))
    app.state.suggestions = _load_suggestions(settings.suggestions_path)
    app.state.limiter = RateLimiter(settings.rate_limit_per_minute)
    _log(
        "index_ready",
        mode=app.state.retriever.mode,
        chunks=len(app.state.retriever.chunks),
        seconds=round(time.perf_counter() - started, 2),
    )
    yield


app = FastAPI(title="Solstice Docs Q&A", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health(request: Request):
    retriever = request.app.state.retriever
    return {"status": "ok", "mode": retriever.mode, "chunks": len(retriever.chunks)}


@app.get("/suggestions")
def suggestions(request: Request):
    return {"suggestions": request.app.state.suggestions, "support_email": settings.support_email}


@app.get("/unanswered")
def unanswered(x_report_token: str | None = Header(default=None)):
    if not settings.report_token:
        raise HTTPException(status_code=404, detail="Report is disabled")
    if not x_report_token or not hmac.compare_digest(x_report_token, settings.report_token):
        raise HTTPException(status_code=401, detail="Missing or invalid report token")
    report = summarize_unanswered(settings.unanswered_path)
    return {"total": sum(g["count"] for g in report), "topics": report}


@app.post("/ask")
def ask(body: AskRequest, request: Request):
    request_id = uuid.uuid4().hex[:12]
    retry_after = request.app.state.limiter.check(_client_ip(request))
    if retry_after:
        _log("rate_limited", request_id=request_id)
        return JSONResponse(
            {"detail": "Too many questions. Please wait a moment."},
            status_code=429,
            headers={"Retry-After": str(math.ceil(retry_after))},
        )

    started = time.perf_counter()
    result = request.app.state.retriever.ask(body.question.strip())
    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    _log(
        "ask",
        request_id=request_id,
        answered=result.answered,
        reason=result.reason,
        doc_id=result.doc_id,
        coverage=result.coverage,
        cosine=result.cosine,
        latency_ms=latency_ms,
    )
    if not result.answered:
        _record_unanswered(request_id, result)
    return {**result.to_dict(), "request_id": request_id, "support_email": settings.support_email}


def _record_unanswered(request_id: str, result) -> None:
    entry = {
        "request_id": request_id,
        "question": mask_pii(result.question),
        "reason": result.reason,
        "coverage": result.coverage,
        "cosine": result.cosine,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    _log("unanswered", **entry)
    try:
        with open(settings.unanswered_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError as exc:
        log.warning("could not write unanswered log: %s", exc)
