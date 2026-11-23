"""API 请求/响应模式。"""
from pydantic import BaseModel, Field

from yaya.core.config_files import RhymeMode, RhymeSize, parameters
from yaya.schemas.task import TaskIn


class GenerateRequest(TaskIn):
    session: str = ""


class RhymeSearchRequest(BaseModel):
    target: str = Field(min_length=1, max_length=parameters.limits.target)
    size: RhymeSize = parameters.retrieval.size
    mode: RhymeMode = parameters.retrieval.mode
    context: str = Field(default="", max_length=parameters.limits.context)
    limit: int = Field(default=parameters.retrieval.default_limit, ge=1, le=parameters.retrieval.max_limit)


class SelectRequest(BaseModel):
    session: str
    round: str
    index: int


class MaterialIn(BaseModel):
    kind: str
    body: str
    tags: str = ""


class MaterialDelete(BaseModel):
    id: int
