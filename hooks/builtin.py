"""内置钩子：治理与安全检查。"""
from hooks.registry import default_pipeline


def block_forbidden_terms(text, terms):
    """文本包含任一禁用词时返回命中结果。"""
    hits = [term for term in terms if term in text]
    return {"blocked": True, "terms": hits} if hits else None


def register_builtin_hooks():
    default_pipeline.register("block_forbidden_terms", "forbidden_terms", block_forbidden_terms)


register_builtin_hooks()
