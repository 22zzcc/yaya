"""任务输入校验。"""
from pydantic import BaseModel, field_validator, model_validator

from yaya.core.config import POLICIES
from yaya.core.config_files import parameters
from yaya.core.skills.definitions import SKILLS

LIMITS = parameters.limits.model_dump(exclude={"line_text"})


class TaskIn(BaseModel):
    text: str = ""
    target: str = ""
    intent: str = ""
    context: str = ""
    reply: str = ""
    search_query: str = ""
    mode: str = parameters.single.mode
    policy: str = parameters.single.policy
    skill: str = parameters.single.skill
    avoid: str = ""
    size: int = parameters.single.size
    line: int = 0
    personal: bool = False

    @field_validator("size", "line", mode="before")
    @classmethod
    def _coerce_int(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value.isdigit():
                raise ValueError("必须是数字。")
            return int(value)
        return value

    @field_validator("personal", mode="before")
    @classmethod
    def _coerce_bool(cls, value):
        if isinstance(value, str):
            return value.strip().lower() in {"true", "1", "on", "yes"}
        return value

    @model_validator(mode="after")
    def _validate(self):
        self.text = self.text.strip()
        if not self.text:
            raise ValueError("请填写原文。")
        if self.size not in (1, 2, 3):
            raise ValueError("请检查押韵音节数。")
        if self.line < 0:
            raise ValueError("修改行不能为负。")
        if self.mode not in {"strict", "group"}:
            raise ValueError("请检查押韵规则。")
        if self.policy not in POLICIES:
            raise ValueError("请检查内容取舍。")
        if self.skill not in SKILLS:
            raise ValueError("请检查场景。")
        for key, limit in LIMITS.items():
            value = getattr(self, key)
            if isinstance(value, str) and len(value) > limit:
                raise ValueError(f"{key} 必须是长度不超过 {limit} 的文本。")
        return self
