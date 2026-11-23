"""内置技能定义。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Skill:
    name: str
    label: str
    description: str
    requires_reply: bool = False


SKILLS = {
    "basic": Skill("basic", "基础押韵", "基础押韵"),
    "meme": Skill("meme", "梗／典故", "梗或典故融合"),
    "reply": Skill("reply", "回应观点", "针对观点回应", requires_reply=True),
}


def load_skills():
    """返回全部内置技能（按注册顺序）。"""
    return dict(SKILLS)
