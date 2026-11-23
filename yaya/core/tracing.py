"""本地 JSONL 运行轨迹。只记录步骤、计数和耗时。"""
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
from uuid import uuid4

from yaya.core.config import settings
from yaya.core.tools.registry import registry

logger = logging.getLogger(__name__)
TRACED_ROUTES = {
    "/api/rhyme/search": "rhyme_search",
    "/api/generate": "single_generate",
    "/api/verse": "verse",
}
MAX_SCAN_BYTES = 2 * 1024 * 1024


def elapsed_ms(start):
    return round((monotonic() - start) * 1000, 1)


class RuntimeTrace:
    def __init__(self, operation):
        self.id = uuid4().hex
        self.operation = operation
        self.started = monotonic()

    def event(self, name, **details):
        record = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "trace_id": self.id,
            "operation": self.operation,
            "event": name,
            "elapsed_ms": elapsed_ms(self.started),
            **details,
        }
        path = Path(settings.trace_path)
        data = (json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            try:
                os.write(fd, data)
            finally:
                os.close(fd)
        except OSError:
            logger.warning("运行轨迹写入失败", exc_info=True)


def recent_events(limit, trace_id=None):
    try:
        with Path(settings.trace_path).open("rb") as file:
            size = file.seek(0, os.SEEK_END)
            offset = max(0, size - MAX_SCAN_BYTES)
            file.seek(max(0, offset - 1))
            if offset and file.read(1) != b"\n":
                file.readline()
            lines = file.read(MAX_SCAN_BYTES).splitlines()
    except FileNotFoundError:
        return []
    events = []
    for line in reversed(lines):
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if isinstance(event, dict) and (not trace_id or event.get("trace_id") == trace_id):
            events.append(event)
            if len(events) >= limit:
                break
    return events[::-1]


class TraceMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        operation = TRACED_ROUTES.get(scope.get("path")) if scope.get("method") == "POST" else None
        if scope["type"] != "http" or operation is None:
            await self.app(scope, receive, send)
            return
        trace = RuntimeTrace(operation)
        scope.setdefault("state", {})["run_trace"] = trace
        trace.event("request.started")
        status = None
        finished = False

        async def report(message):
            nonlocal status, finished
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [*message.get("headers", []), (b"x-trace-id", trace.id.encode())]
            elif message["type"] == "http.response.body" and not message.get("more_body", False):
                trace.event("request.finished", http_status=status)
                finished = True
            await send(message)

        try:
            await self.app(scope, receive, report)
        except Exception as exc:
            trace.event("request.error", error_type=type(exc).__name__)
            raise
        finally:
            if not finished:
                trace.event("request.incomplete", http_status=status)


def traced_rhyme_search(trace, *, group=None, **query):
    start = monotonic()
    result = registry.run("rhyme_search", **query)
    if trace is not None:
        scores = [row["score"] for row in result["matches"] if "score" in row]
        trace.event(
            "rhyme.retrieved", duration_ms=elapsed_ms(start), group=group, size=query["size"], mode=query["mode"],
            rhyme_key=result["rhyme_key"], source=result["source"], ranking=result["ranking"],
            available=result["available"], collections=result["collections"], matches=len(result["matches"]),
            scores=scores[:50], note=result["note"],
        )
    return result
