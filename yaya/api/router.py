"""API 路由层：HTTP 请求与 SSE 流式响应。"""
import json
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from yaya.core.config import settings
from yaya.core.config_files import parameters
from yaya.core.memory.manager import memory
from yaya.core.orchestrator.verse import plan_verse, stream_verse
from yaya.core.orchestrator.workflow import prepare, stream_generate
from yaya.core.tracing import recent_events, traced_rhyme_search
from yaya.schemas.api import GenerateRequest, MaterialDelete, MaterialIn, RhymeSearchRequest, SelectRequest
from yaya.schemas.verse import VerseRequest

router = APIRouter()
WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def sse(event, data):
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html", media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-cache"})


@router.get("/api/workspace")
def workspace():
    return {
        "model": {"configured": settings.model_configured, "name": settings.llm_model if settings.model_configured else ""},
        "single": parameters.single.model_dump(include={"size", "mode", "policy", "skill"}),
        "verse": parameters.verse.model_dump(include={"scheme", "size", "mode", "min_bpm", "max_bpm"}),
        "limits": parameters.limits.model_dump(),
    }


@router.get("/api/materials")
def list_materials():
    return memory.list_materials()


@router.get("/api/traces")
def list_traces(limit: int = Query(default=30, ge=1, le=200), trace_id: UUID | None = None):
    events = recent_events(limit, trace_id.hex if trace_id else None)
    return {"trace_id": trace_id.hex if trace_id else None, "count": len(events), "events": events}


@router.post("/api/rhyme/search")
def rhyme_search(req: RhymeSearchRequest, request: Request):
    trace = request.state.run_trace
    result = traced_rhyme_search(trace, **req.model_dump())
    result["trace_id"] = trace.id
    if not result["available"]:
        return JSONResponse(status_code=503, content={"error": result["note"], **result})
    return result


@router.post("/api/verse")
def compose_verse(req: VerseRequest, request: Request):
    anchors = plan_verse(req)
    trace = request.state.run_trace

    def stream():
        for event in stream_verse(req, anchors, trace=trace):
            if event["event"] == "done":
                event["trace_id"] = trace.id
            yield sse(event["event"], event)

    return StreamingResponse(stream(), media_type="text/event-stream; charset=utf-8",
                             headers={"Cache-Control": "no-store"})


@router.get("/api/session/{session_id}")
def get_session(session_id: str):
    try:
        session = str(UUID(session_id))
    except ValueError:
        raise ValueError("无效的会话编号。")
    state = memory.load_session(session)
    if not state:
        return JSONResponse(status_code=404, content={"error": "未找到会话。"})
    return state


@router.post("/api/generate")
def generate(req: GenerateRequest, request: Request):
    prepared = prepare(req)  # 校验目标韵脚与修改行；失败抛 ValueError -> 400
    session = str(UUID(req.session)) if req.session else str(uuid4())
    previous = memory.load_session(session) or {}
    round_id = str(uuid4())
    task_dict = req.model_dump(exclude={"session"})
    task_dict["target"] = prepared["target"]
    trace = request.state.run_trace

    def stream():
        result = None
        for event in stream_generate(req, previous, trace=trace):
            if event["event"] == "result":
                result = event["result"]
                continue
            yield sse(event["event"], event)
        state = {
            "session": session,
            "task": task_dict,
            "result": result,
            "selected_text": previous.get("selected_text", ""),
            "history": previous.get("history", [])[-9:],
            "round": round_id,
            "trace_id": trace.id,
        }
        memory.save_session(session, state)
        yield sse("done", state)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


@router.post("/api/select")
def select(req: SelectRequest):
    session = str(UUID(req.session))
    state = memory.load_session(session)
    if not state or req.round != state["round"]:
        raise ValueError("当前候选已更新，请重新选择。")
    candidates = state["result"]["candidates"]
    if not 0 <= req.index < len(candidates):
        raise ValueError("候选不存在。")
    state["selected_text"] = candidates[req.index]["full_text"]
    state["history"] = (state["history"] + [{"text": state["selected_text"],
                                            "round": state["round"]}])[-10:]
    memory.save_session(session, state)
    return state


@router.post("/api/materials")
def add_material(req: MaterialIn):
    kind, body, tags = req.kind, req.body.strip(), req.tags
    if kind not in {"作品", "灵感", "态度", "偏好", "引用"} or not body:
        raise ValueError("请填写素材并选择类型。")
    return {"id": memory.add_material(kind, body, tags)}


@router.post("/api/materials/delete")
def remove_material(req: MaterialDelete):
    memory.delete_material(req.id)
    return {"ok": True}
