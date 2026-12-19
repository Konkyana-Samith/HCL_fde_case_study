import json
import os
import shutil
import tempfile
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp())
shutil.copy(ROOT / "data/docs.json", TMP / "docs.json")

ADMIN, EDITOR, MANAGER = "admin-key-0000000001", "editor-key-000000002", "manager-key-00000003"
os.environ.update(
    {
        "EMBEDDINGS_ENABLED": "false",
        "RATE_LIMIT_PER_MINUTE": "1000",
        "DOCS_PATH": str(TMP / "docs.json"),
        "SUGGESTIONS_PATH": str(ROOT / "data/suggested_questions.json"),
        "UNANSWERED_PATH": str(TMP / "unanswered.jsonl"),
        "AUDIT_PATH": str(TMP / "audit.jsonl"),
        "AUTH_USERS": json.dumps(
            {
                ADMIN: {"name": "new-admin", "role": "admin"},
                EDITOR: {"name": "docs-editor", "role": "editor"},
                MANAGER: {"name": "support-manager", "role": "manager"},
            }
        ),
    }
)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

NEW_DOC = {
    "doc_id": "D-99",
    "title": "Webinar Recordings",
    "content": "Webinar recordings are kept for 90 days. You can find them under Settings > Media > Recordings.",
}
NEW_DOC_QUESTION = "How long are webinar recordings kept?"


def key(k):
    return {"Authorization": f"Bearer {k}"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["mode"] == "keyword_only" and body["auth_configured"]


def test_ask_without_key_is_401(client):
    assert client.post("/ask", json={"question": "How do I reset my password?"}).status_code == 401


def test_ask_with_invalid_key_is_401(client):
    r = client.post("/ask", json={"question": "How do I reset my password?"}, headers=key("not-a-real-key-000000"))
    assert r.status_code == 401


def test_admin_gets_answer(client):
    body = client.post("/ask", json={"question": "How do I reset my password?"}, headers=key(ADMIN)).json()
    assert body["answered"] and body["doc_id"] == "D-01"


def test_admin_gets_refusal(client):
    body = client.post("/ask", json={"question": "Can I connect Solstice to Salesforce?"}, headers=key(ADMIN)).json()
    assert not body["answered"] and body["doc_id"] is None


@pytest.mark.parametrize("payload", [{"question": ""}, {"question": "x" * 501}, {}])
def test_invalid_question_is_422(client, payload):
    assert client.post("/ask", json=payload, headers=key(ADMIN)).status_code == 422


def test_suggestions_are_public(client):
    assert client.get("/suggestions").json()["suggestions"]


@pytest.mark.parametrize("k", [ADMIN, MANAGER])
def test_only_editors_can_add_docs(client, k):
    assert client.post("/docs", json=NEW_DOC, headers=key(k)).status_code == 403


def test_invalid_doc_is_422(client):
    bad = {**NEW_DOC, "doc_id": "bad id with spaces"}
    assert client.post("/docs", json=bad, headers=key(EDITOR)).status_code == 422


def test_editor_adds_doc_and_it_becomes_answerable(client):
    before = client.post("/ask", json={"question": NEW_DOC_QUESTION}, headers=key(ADMIN)).json()
    assert not before["answered"]
    r = client.post("/docs", json=NEW_DOC, headers=key(EDITOR))
    assert r.status_code == 200 and r.json()["action"] == "added"
    after = client.post("/ask", json={"question": NEW_DOC_QUESTION}, headers=key(ADMIN)).json()
    assert after["answered"] and after["doc_id"] == "D-99"


def test_editor_updates_doc(client):
    r = client.post("/docs", json={**NEW_DOC, "title": "Webinar Recordings (updated)"}, headers=key(EDITOR))
    assert r.json()["action"] == "updated"


def test_delete_missing_doc_is_404(client):
    assert client.delete("/docs/D-404", headers=key(EDITOR)).status_code == 404


def test_editor_deletes_doc_and_it_stops_being_answered(client):
    assert client.delete("/docs/D-99", headers=key(EDITOR)).status_code == 200
    body = client.post("/ask", json={"question": NEW_DOC_QUESTION}, headers=key(ADMIN)).json()
    assert not body["answered"]


def test_audit_is_manager_only_and_names_the_editor(client):
    assert client.get("/audit", headers=key(EDITOR)).status_code == 403
    entries = client.get("/audit", headers=key(MANAGER)).json()["entries"]
    assert [e["action"] for e in entries[:3]] == ["deleted", "updated", "added"]
    assert all(e["user"] == "docs-editor" for e in entries[:3])


def test_unanswered_report_access(client):
    assert client.get("/unanswered").status_code == 401
    assert client.get("/unanswered", headers=key(ADMIN)).status_code == 403
    assert client.get("/unanswered", headers=key(EDITOR)).status_code == 200


def test_unanswered_report_groups_and_masks(client):
    for q in ("Do you support Zoom integration?", "zoom integration", "Is there a mobile app? mail me at a@b.com"):
        client.post("/ask", json={"question": q}, headers=key(ADMIN))
    body = client.get("/unanswered", headers=key(MANAGER)).json()
    zoom = next(t for t in body["topics"] if "zoom" in t["topic"])
    assert zoom["count"] >= 2
    assert all("a@b.com" not in ex for t in body["topics"] for ex in t["examples"])


@pytest.mark.parametrize("k,role", [(ADMIN, "admin"), (EDITOR, "editor"), (MANAGER, "manager")])
def test_me_returns_role(client, k, role):
    assert client.get("/me", headers=key(k)).json()["role"] == role


def test_me_without_key_is_401(client):
    assert client.get("/me").status_code == 401


def test_only_editors_can_list_docs(client):
    assert client.get("/docs", headers=key(ADMIN)).status_code == 403
    assert client.get("/docs", headers=key(MANAGER)).status_code == 403
    docs = client.get("/docs", headers=key(EDITOR)).json()["docs"]
    assert {d["doc_id"] for d in docs} >= {"D-01", "D-06"}


def test_builtin_api_docs_do_not_shadow_docs_endpoint(client):
    assert client.get("/docs").status_code == 401
    assert client.get("/api-docs").status_code == 200
