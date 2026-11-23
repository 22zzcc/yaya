import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from yaya.core.orchestrator import verse
from yaya.core.prompts.templates import VERSE_REVIEW_SYSTEM, VERSE_REWRITE_SYSTEM
from yaya.main import app

client = TestClient(app)
FIRST = "我沿着旧铁轨追赶星光"
SECOND = "末班车驶过沉睡的海港"
THIRD = "等不到晴光｜脚印埋进冰霜"
FOURTH = "我听见钟声宣布开场"


def _compose(lines, **kwargs):
    response = client.post("/api/verse", json={"text": "\n".join(lines), **kwargs})
    assert response.status_code == 200
    return json.loads([line[6:] for line in response.text.splitlines() if line.startswith("data: ")][-1])


def test_offline_rhyme_and_flow():
    result = _compose([FIRST, SECOND, THIRD, "忽然望见月光"], bpm=90)
    assert result["review"] == "not_run"
    assert result["rhyme_ok"] is False
    assert set(result["rhyme_issues"]) == {"4"}
    assert [row["status"] for row in result["lines"]] == ["anchor", "anchor", "matched", "mismatch"]
    assert result["lines"][2]["internal_rhymes"][0]["to_phrase"] == 2
    assert result["lines"][2]["flow"]["bar_seconds"] == 2.67
    assert result["anchors"][0]["candidates"][0]["text"] == "冰霜"
    events = client.get("/api/traces", params={"trace_id": result["trace_id"]}).json()["events"]
    retrievals = [event for event in events if event["event"] == "rhyme.retrieved"]
    assert [event["group"] for event in retrievals] == ["A", "B"]
    assert events[-2]["event"] == "verse.result"


def test_aabb_anchors_and_distinct_groups():
    result = _compose([FIRST, THIRD, SECOND, FOURTH], scheme="AABB")
    assert result["rhyme_ok"] is True
    assert [anchor["line"] for anchor in result["anchors"]] == [1, 3]
    duplicate_groups = client.post("/api/verse", json={"text": "\n".join([FIRST, THIRD, SECOND, FOURTH])})
    assert duplicate_groups.status_code == 400


def test_review_rewrites_only_flagged_lines(monkeypatch):
    revised_fourth = "我把离别唱成下一场的开场"
    review_count = 0

    def model(system, payload):
        nonlocal review_count
        if system == VERSE_REVIEW_SYSTEM:
            review_count += 1
            return {"issues": [{"line": 4, "reason": "这句需要接住离别主题"}] if review_count == 1 else []}
        assert system == VERSE_REWRITE_SYSTEM
        if set(payload["待修改"]) == {3}:
            return {"edits": [
                {"line": 1, "text": "越权，参照句不许改"},
                {"line": 3, "text": "忽然望见月光"},
                {"line": 3, "text": THIRD},
            ]}
        assert set(payload["待修改"]) == {4}
        return {"edits": [{"line": 4, "text": revised_fourth}]}

    monkeypatch.setattr(verse, "settings", SimpleNamespace(model_configured=True))
    monkeypatch.setattr(verse, "call_model", model)
    result = _compose([FIRST, SECOND, "满街都是车灯", FOURTH])
    assert result["rhyme_ok"] is True
    assert result["review"] == "passed"
    assert result["text"].splitlines() == [FIRST, SECOND, THIRD, revised_fourth]
    assert [(edit["line"], edit["accepted"]) for edit in result["revisions"]] == [
        (3, False), (3, True), (4, True),
    ]
