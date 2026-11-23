"""数据校验模式（Pydantic）。"""
from yaya.schemas.api import GenerateRequest, MaterialDelete, MaterialIn, SelectRequest
from yaya.schemas.task import TaskIn

__all__ = ["GenerateRequest", "MaterialDelete", "MaterialIn", "SelectRequest", "TaskIn"]
