"""Read and validate project configuration shared by the API and launchers."""
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"
DEEPSEEK_URLS = {"https://api.deepseek.com", "https://api.deepseek.com/v1"}
RhymeSize = Literal[1, 2, 3]
RhymeMode = Literal["strict", "group"]
Policy = Literal["preserve", "related", "sound"]
Skill = Literal["basic", "meme", "reply"]
Scheme = Literal["ABAB", "AABB"]


class ModelProfile(BaseModel):
    base_url: str
    model: str
    reasoning_effort: Literal["", "none", "low", "high", "max"] = ""
    temperature: float = Field(ge=0, le=2)
    timeout_seconds: float = Field(gt=0)
    json_output: bool = False


class EmbeddingProfile(BaseModel):
    url: str = ""
    model: str = ""
    cache_dir: str = ".model-cache/fastembed"


class MilvusProfile(BaseModel):
    url: str
    word_collection: str
    character_collection: str


class ModelProfiles(BaseModel):
    active_profile: str
    profiles: dict[str, ModelProfile]
    embedding: EmbeddingProfile = Field(default_factory=EmbeddingProfile)


class SingleDefaults(BaseModel):
    size: RhymeSize
    mode: RhymeMode
    policy: Policy
    skill: Skill
    generation_attempts: int = Field(ge=1, le=5)
    target_candidates: int = Field(ge=1, le=10)
    display_limit: int = Field(ge=1, le=10)


class VerseDefaults(BaseModel):
    scheme: Scheme
    size: RhymeSize
    mode: RhymeMode
    min_bpm: int = Field(gt=0)
    max_bpm: int = Field(gt=0)
    rewrite_rounds: int = Field(ge=0, le=5)
    words_per_group: int = Field(ge=1)


class RetrievalDefaults(BaseModel):
    size: RhymeSize
    mode: RhymeMode
    default_limit: int = Field(ge=1)
    max_limit: int = Field(ge=1, le=100)


class InputLimits(BaseModel):
    text: int = Field(ge=1)
    line_text: int = Field(ge=1)
    target: int = Field(ge=1)
    intent: int = Field(ge=1)
    context: int = Field(ge=1)
    reply: int = Field(ge=1)
    search_query: int = Field(ge=1)
    avoid: int = Field(ge=1)


class WorkspaceParameters(BaseModel):
    single: SingleDefaults
    verse: VerseDefaults
    retrieval: RetrievalDefaults
    limits: InputLimits

    @model_validator(mode="after")
    def validate_ranges(self):
        if self.verse.min_bpm > self.verse.max_bpm:
            raise ValueError("min_bpm 不能大于 max_bpm。")
        if max(self.verse.words_per_group, self.retrieval.default_limit) > self.retrieval.max_limit:
            raise ValueError("检索候选数不能大于 max_limit。")
        return self


@lru_cache(maxsize=1)
def _profiles():
    source = CONFIG_DIR / "model" / "profiles.json"
    return ModelProfiles.model_validate_json(source.read_text(encoding="utf-8"))


def get_model_profile(name=None):
    config = _profiles()
    name = name or config.active_profile
    if name not in config.profiles:
        raise ValueError(f"未找到模型配置：{name}")
    return config.profiles[name]


def get_embedding_profile():
    return _profiles().embedding


def get_milvus_profile():
    return MilvusProfile.model_validate_json(
        (CONFIG_DIR / "milvus" / "retrieval.json").read_text(encoding="utf-8")
    )


parameters = WorkspaceParameters.model_validate_json(
    (CONFIG_DIR / "parameters" / "workspace.json").read_text(encoding="utf-8")
)
