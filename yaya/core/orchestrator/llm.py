"""模型客户端。"""
import json
import re

from yaya.core.config import settings
from yaya.core.config_files import DEEPSEEK_URLS
from yaya.core.http import request_json


def call_model(system, payload):
    base = settings.llm_url.rstrip("/")
    key = settings.llm_key
    model = settings.llm_model
    body = {
        "model": model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        "temperature": settings.llm_temperature,
    }
    if settings.llm_json_output or base in DEEPSEEK_URLS:
        body["response_format"] = {"type": "json_object"}
    if settings.llm_reasoning_effort:
        body["reasoning_effort"] = settings.llm_reasoning_effort
    response = request_json(
        base + "/chat/completions",
        body,
        {"Authorization": "Bearer " + key} if key else {},
        timeout=settings.llm_timeout,
    )
    content = response["choices"][0]["message"]["content"].strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content)
    parsed = json.loads(content)
    if not isinstance(parsed, dict):
        raise ValueError("expected JSON object")
    return parsed
