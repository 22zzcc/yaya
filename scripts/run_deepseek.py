"""使用现有 DeepSeek 密钥启动本地 Yaya。"""
import argparse
import json
import os
import sys
from pathlib import Path

import uvicorn

from yaya.core.config_files import DEEPSEEK_URLS, get_model_profile

BASE_URL = "https://api.deepseek.com"


def deepseek_key():
    key = os.environ.get("DEEPSEEK_API_KEY")
    if key:
        return key
    path = Path.home() / ".claude" / "settings.json"
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
        env = config.get("env", {})
    except (OSError, ValueError, AttributeError):
        return None
    base_url = env.get("ANTHROPIC_BASE_URL") if isinstance(env, dict) else None
    if isinstance(base_url, str) and base_url.rstrip("/") == BASE_URL + "/anthropic":
        return env.get("ANTHROPIC_AUTH_TOKEN") or env.get("ANTHROPIC_API_KEY")
    return None


def main():
    profile = get_model_profile("deepseek")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--effort", choices=("none", "low", "high", "max"))
    args = parser.parse_args()
    if os.environ.get("YAYA_LLM_URL", profile.base_url).rstrip("/") not in DEEPSEEK_URLS:
        parser.error("DeepSeek 启动器只连接官方 DeepSeek API。")
    key = deepseek_key()
    if not isinstance(key, str) or not key.strip():
        parser.error("请设置 DEEPSEEK_API_KEY，或在 Claude Code 中配置 DeepSeek 密钥。")
    os.environ["YAYA_MODEL_PROFILE"] = "deepseek"
    os.environ["YAYA_LLM_KEY"] = key.strip()
    if args.effort:
        os.environ["YAYA_LLM_REASONING_EFFORT"] = args.effort
    if sys.platform == "darwin" and Path("/etc/ssl/cert.pem").is_file():
        os.environ.setdefault("SSL_CERT_FILE", "/etc/ssl/cert.pem")
    uvicorn.run("yaya.main:app", host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
