import os
import tempfile

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

os.environ["EMBEDDINGS_ENABLED"] = "false"
os.environ["RATE_LIMIT_PER_MINUTE"] = "1000"
os.environ["REPORT_TOKEN"] = "test-token"
os.environ["UNANSWERED_PATH"] = os.path.join(tempfile.mkdtemp(), "unanswered.jsonl")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["mode"] == "keyword_only"


def test_ask_answers(client):
    body = client.post("/ask", json={"question": "How do I reset my password?"}).json()
    assert body["answered"] and body["doc_id"] == "D-01"


def test_ask_refuses(client):
    body = client.post("/ask", json={"question": "Can I connect Solstice to Salesforce?"}).json()
    assert not body["answered"] and body["doc_id"] is None


@pytest.mark.parametrize("payload", [{"question": ""}, {"question": "x" * 501}, {}])
def test_invalid_input_rejected(client, payload):
    assert client.post("/ask", json=payload).status_code == 422


def test_suggestions(client):
    assert client.get("/suggestions").json()["suggestions"]


def test_unanswered_report_needs_token(client):
    assert client.get("/unanswered").status_code == 401
    assert client.get("/unanswered", headers={"X-Report-Token": "wrong"}).status_code == 401


def test_unanswered_report_groups_refusals(client):
    for q in ("Do you support Zoom integration?", "zoom integration", "Is there a mobile app? mail me at a@b.com"):
        client.post("/ask", json={"question": q})
    body = client.get("/unanswered", headers={"X-Report-Token": "test-token"}).json()
    top = body["topics"][0]
    assert top["count"] >= 2 and "zoom" in top["topic"]
    assert all("a@b.com" not in ex for t in body["topics"] for ex in t["examples"])
