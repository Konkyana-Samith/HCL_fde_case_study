import json

from app.reports import summarize_unanswered


def _write(path, questions):
    with open(path, "w", encoding="utf-8") as f:
        for i, q in enumerate(questions):
            f.write(json.dumps({"question": q, "ts": f"2026-12-19T10:00:0{i}Z"}) + "\n")


def test_different_wordings_of_one_topic_are_grouped(tmp_path):
    path = tmp_path / "unanswered.jsonl"
    _write(path, ["Do you support Zoom integration?", "zoom integration", "Can I connect to Salesforce?", "salesforce connect"])
    report = summarize_unanswered(str(path))
    assert [g["count"] for g in report] == [2, 2]


def test_unrelated_questions_stay_separate(tmp_path):
    path = tmp_path / "unanswered.jsonl"
    _write(path, ["Is there a mobile app?", "Can I connect to Salesforce?"])
    assert len(summarize_unanswered(str(path))) == 2


def test_report_sorted_by_count(tmp_path):
    path = tmp_path / "unanswered.jsonl"
    _write(path, ["Can I connect to Salesforce?", "Is there a mobile app?", "salesforce connect", "Connect Salesforce"])
    report = summarize_unanswered(str(path))
    assert report[0]["count"] == 3 and "salesforc" in report[0]["topic"]
    assert report[1]["count"] == 1
    assert report[0]["last_asked"] == "2026-12-19T10:00:03Z"
    assert len(report[0]["examples"]) == 3


def test_missing_file_gives_empty_report(tmp_path):
    assert summarize_unanswered(str(tmp_path / "none.jsonl")) == []
