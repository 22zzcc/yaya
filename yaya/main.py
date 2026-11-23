"""FastAPI 应用入口。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from yaya.api.router import WEB_DIR, router
from yaya.core.tracing import TraceMiddleware
from yaya.models import init_db


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


app = FastAPI(title="鸭鸭 V1.0", lifespan=lifespan)
app.include_router(router)
app.mount("/assets", StaticFiles(directory=WEB_DIR / "assets", check_dir=False), name="assets")
app.add_middleware(TraceMiddleware)


def _humanize(exc: RequestValidationError):
    for error in exc.errors():
        message = error.get("msg", "")
        if message.startswith("Value error, "):
            return message[len("Value error, "):]
        location = ".".join(str(part) for part in error.get("loc", []))
        return f"{location}: {message}" if location else message
    return "请求格式有误。"


@app.exception_handler(RequestValidationError)
async def on_validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=400, content={"error": _humanize(exc)})


@app.exception_handler(ValueError)
async def on_value_error(request: Request, exc: ValueError):
    return JSONResponse(status_code=400, content={"error": str(exc)})
