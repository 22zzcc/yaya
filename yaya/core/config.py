"""合并项目配置和进程环境变量。"""
import os
from dataclasses import dataclass, field
from pathlib import Path

from yaya.core.config_files import CONFIG_DIR, DEEPSEEK_URLS, get_embedding_profile, get_milvus_profile, get_model_profile

profile = get_model_profile(os.environ.get("YAYA_MODEL_PROFILE"))
embedding = get_embedding_profile()
retrieval = get_milvus_profile()

# 语义政策：候选改写时可保留 / 调整 / 跳脱原意。
POLICIES = {
    "preserve": "严格保留原意",
    "related": "内容相关，可微调",
    "sound": "音韵优先，允许跳意",
}


@dataclass(frozen=True)
class Settings:
    llm_url: str = os.environ.get("YAYA_LLM_URL", profile.base_url)
    llm_model: str = os.environ.get("YAYA_LLM_MODEL", profile.model)
    llm_key: str = field(default=os.environ.get("YAYA_LLM_KEY", ""), repr=False)
    llm_reasoning_effort: str = os.environ.get("YAYA_LLM_REASONING_EFFORT", profile.reasoning_effort)
    llm_temperature: float = profile.temperature
    llm_timeout: float = profile.timeout_seconds
    llm_json_output: bool = profile.json_output
    search_url: str = os.environ.get("YAYA_SEARCH_URL", "")
    redis_url: str = os.environ.get("YAYA_REDIS_URL", "")
    milvus_url: str = os.environ.get("YAYA_MILVUS_URL", retrieval.url)
    milvus_token: str = os.environ.get("YAYA_MILVUS_TOKEN", "")
    milvus_collection: str = os.environ.get("YAYA_MILVUS_COLLECTION", retrieval.word_collection)
    milvus_character_collection: str = os.environ.get("YAYA_MILVUS_CHARACTER_COLLECTION", retrieval.character_collection)
    embedding_url: str = os.environ.get("YAYA_EMBEDDING_URL", embedding.url)
    embedding_model: str = os.environ.get("YAYA_EMBEDDING_MODEL", embedding.model)
    embedding_cache_dir: str = str(CONFIG_DIR.parent / Path(os.environ.get("YAYA_EMBEDDING_CACHE_DIR", embedding.cache_dir)))
    embedding_key: str = os.environ.get("YAYA_EMBEDDING_KEY", "")
    db_path: str = os.environ.get("YAYA_DB", "yaya.sqlite3")
    trace_path: str = os.environ.get("YAYA_TRACE_PATH", str(CONFIG_DIR.parent / "yaya" / "outputs" / "trace.jsonl"))

    @property
    def model_configured(self) -> bool:
        if self.llm_url.rstrip("/") in DEEPSEEK_URLS and not self.llm_key:
            return False
        return bool(self.llm_url and self.llm_model)

    @property
    def db_url(self) -> str:
        return f"sqlite:///{self.db_path}"


settings = Settings()
