"""极简 JSON HTTP 客户端（供模型与搜索服务调用）。"""
import json
from urllib.request import Request, urlopen


def request_json(url, data=None, headers=None, timeout=20):
    request = Request(
        url,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)
