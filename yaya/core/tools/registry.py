"""工具注册与调度。"""
from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    fn: Callable[..., Any]


class ToolRegistry:
    def __init__(self):
        self._tools = {}

    def register(self, tool: Tool) -> Tool:
        self._tools[tool.name] = tool
        return tool

    def get(self, name: str) -> Tool:
        return self._tools[name]

    def run(self, name: str, **kwargs) -> Any:
        return self._tools[name].fn(**kwargs)

    def describe(self) -> dict:
        return {name: tool.description for name, tool in self._tools.items()}


registry = ToolRegistry()
