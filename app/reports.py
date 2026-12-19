import json

from .text import tokenize

SAME_TOPIC_OVERLAP = 0.5


def topic_terms(question: str) -> frozenset[str]:
    return frozenset(tokenize(question))


def _overlap(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def summarize_unanswered(path: str) -> list[dict]:
    try:
        with open(path, encoding="utf-8") as f:
            entries = [json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:
        return []

    groups: list[dict] = []
    for entry in entries:
        terms = topic_terms(entry["question"])
        group = max(groups, key=lambda g: _overlap(terms, g["terms"]), default=None)
        if group is None or _overlap(terms, group["terms"]) < SAME_TOPIC_OVERLAP:
            group = {"terms": terms, "count": 0, "examples": [], "last_asked": ""}
            groups.append(group)
        group["count"] += 1
        group["last_asked"] = max(group["last_asked"], entry.get("ts", ""))
        if entry["question"] not in group["examples"] and len(group["examples"]) < 3:
            group["examples"].append(entry["question"])

    report = [
        {"topic": " ".join(sorted(g["terms"])), "count": g["count"], "examples": g["examples"], "last_asked": g["last_asked"]}
        for g in groups
    ]
    return sorted(report, key=lambda g: (-g["count"], g["topic"]))
