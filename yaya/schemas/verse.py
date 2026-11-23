"""段落创作输入。"""
from pydantic import BaseModel, Field, field_validator

from yaya.core.config_files import RhymeMode, RhymeSize, Scheme, parameters

MAX_LINE = parameters.limits.line_text


class VerseRequest(BaseModel):
    text: str = Field(max_length=4 * (MAX_LINE + 1))
    scheme: Scheme = parameters.verse.scheme
    size: RhymeSize = parameters.verse.size
    mode: RhymeMode = parameters.verse.mode
    intent: str = Field(default="", max_length=parameters.limits.intent)
    bpm: int | None = Field(default=None, ge=parameters.verse.min_bpm, le=parameters.verse.max_bpm)

    @field_validator("text")
    @classmethod
    def four_lines(cls, text):
        lines = text.strip().splitlines()
        if len(lines) != 4 or any(not line.strip() or len(line.strip()) > MAX_LINE for line in lines):
            raise ValueError(f"请填写四行歌词，每行一至 {MAX_LINE} 字。")
        return "\n".join(line.strip() for line in lines)
