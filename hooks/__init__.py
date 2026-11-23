"""生命周期钩子（治理与安全检查）。"""
from hooks.registry import Hook, HookPipeline, default_pipeline
from hooks import builtin  # noqa: F401  触发内置钩子注册

__all__ = ["Hook", "HookPipeline", "default_pipeline"]
