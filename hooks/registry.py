"""生命周期钩子：注册与运行。"""
from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class Hook:
    name: str
    phase: str
    fn: Callable[..., Any]


class HookPipeline:
    def __init__(self):
        self._hooks = []

    def register(self, name: str, phase: str, fn: Callable[..., Any]):
        self._hooks.append(Hook(name, phase, fn))

    def run(self, phase: str, **context):
        """依次运行某阶段的钩子，返回非 None 结果列表。"""
        results = []
        for hook in self._hooks:
            if hook.phase == phase:
                result = hook.fn(**context)
                if result is not None:
                    results.append(result)
        return results


default_pipeline = HookPipeline()
