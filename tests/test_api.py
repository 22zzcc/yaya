import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from yaya.core.orchestrator import workflow
from yaya.core.config_files import parameters
from yaya.main import app

client = TestClient(app)


def _last_data(response):
    payloads = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    return payloads[-1]


def test_workspace_exposes_form_defaults_without_model_credentials():
    data = client.get("/api/workspace").json()
    assert data["model"] == {"configured": False, "name": ""}
    assert data["single"]["size"] == parameters.single.size
    assert data["verse"]["max_bpm"] == parameters.verse.max_bpm
    assert data["limits"]["intent"] == parameters.limits.intent


def test_generate_wordbank_mode_streams_done():
    payload = {"text": "最后一班车开过操场", "target": "开场", "size": 2, "mode": "group", "session": ""}
    response = client.post("/api/generate", json=payload)
    assert response.status_code == 200
    assert "event: done" in response.text
    state = _last_data(response)
    assert state["session"]
    assert state["result"]["words"]
    assert state["result"]["trace"][0]["stage"] == "词库检索"


def test_generate_invalid_target_returns_400():
    payload = {"text": "操场", "target": "", "size": 3, "mode": "strict", "session": ""}
    response = client.post("/api/generate", json=payload)
    assert response.status_code == 400
    assert "error" in response.json()


def test_rhyme_search_matches_both_syllables():
    response = client.post("/api/rhyme/search", json={"target": "星光。", "context": "冬夜 离别"})
    assert response.status_code == 200
    data = response.json()
    assert data["rhyme_key"] == "ing|uang"
    texts = [match["text"] for match in data["matches"]]
    assert texts[0] == "冰霜"
    assert "月光" not in texts
    assert "星光" not in texts
    assert all(sound["同韵母"] for sound in data["matches"][0]["sounds"])


def test_request_trace_is_written_and_can_be_queried_by_id():
    response = client.post("/api/rhyme/search", json={"target": "星光", "size": 2, "context": "私有草稿"})
    trace_id = response.headers["x-trace-id"]
    assert response.json()["trace_id"] == trace_id

    result = client.get("/api/traces", params={"trace_id": trace_id}).json()
    events = result["events"]
    assert [event["event"] for event in events] == ["request.started", "rhyme.retrieved", "request.finished"]
    assert all(event["trace_id"] == trace_id for event in events)
    assert events[1]["rhyme_key"] == "ing|uang"
    assert events[1]["source"] == "milvus"
    assert events[2]["http_status"] == 200
    assert "私有草稿" not in str(events)


def test_generate_keeps_rhyming_drafts_when_review_rejects_all(monkeypatch):
    def model(system, payload):
        if system == workflow.REVIEW_SYSTEM:
            return {"reviews": [{"index": 0, "fit": False, "reason": "语义有偏移"}]}
        return {"candidates": [{"text": "想说的话散在长街"}]}

    monkeypatch.setattr(workflow, "settings", SimpleNamespace(model_configured=True))
    monkeypatch.setattr(workflow, "call_model", model)
    response = client.post("/api/generate", json={"text": "我把心事藏进夜", "mode": "group"})
    assert response.status_code == 200
    result = _last_data(response)["result"]
    assert result["candidates"][0]["strategy"] == "待确认"
    assert result["candidates"][0]["reason"] == "语义有偏移"
    assert "0 条通过" in result["trace"][-1]["detail"]


def test_materials_and_select_roundtrip():
    added = client.post("/api/materials", json={"kind": "作品", "body": "测试素材", "tags": "测试"})
    assert added.status_code == 200
    material_id = added.json()["id"]

    generated = client.post("/api/generate", json={
        "text": "最后一班车开过操场", "target": "开场", "size": 2, "mode": "group", "session": "",
    })
    state = _last_data(generated)
    session, round_id = state["session"], state["round"]

    invalid = client.post("/api/select", json={"session": session, "round": round_id, "index": 99})
    assert invalid.status_code == 400

    removed = client.post("/api/materials/delete", json={"id": material_id})
    assert removed.status_code == 200
