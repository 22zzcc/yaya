"""提示词与请求载荷组装。"""
from yaya.core.config import POLICIES
from yaya.core.rhyme import GROUP, tail
from yaya.core.skills.definitions import SKILLS


def _rhyme_requirements(task, target):
    requirements = []
    for sound in tail(target, task.size):
        allowed = {sound.final}
        if task.mode == "group":
            allowed.update(final for final, group in GROUP.items() if group == sound.group)
        requirements.append({
            "参照字": sound.char,
            "参照读音": f"{sound.pinyin}{sound.tone}".replace("v", "ü"),
            "可用韵母": [final.replace("v", "ü") for final in sorted(allowed)],
        })
    return requirements


def build_payload(task, target, line, words, avoid, personal, refs, previous):
    """组装发给模型的 user 载荷。"""
    return {
        "原文": task.text,
        "仅编辑第几行": line + 1,
        "目标韵脚": target,
        "末尾音节数": task.size,
        "押韵规则": task.mode,
        "句尾韵母要求（从前到后）": _rhyme_requirements(task, target),
        "语义要求": POLICIES[task.policy],
        "表达手法": SKILLS[task.skill].description,
        "用户要求": task.intent,
        "用户材料": task.context,
        "回应原话": task.reply,
        "禁用词": avoid,
        "韵脚候选": words,
        "个人相关材料": personal,
        "搜索摘要": refs,
        "上轮选择": (previous or {}).get("selected_text", ""),
    }
