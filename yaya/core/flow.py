"""从文本估算四拍一小节的发音密度和分句，供试唱参考。"""
import re

from yaya.core.rhyme import HAN, tail, tail_text

BREAKS = re.compile(r"[|｜，、；：。！？,;:.!?]+")


def flow_preview(text, size, bpm):
    phrases = [part.strip() for part in BREAKS.split(text) if part.strip()]
    syllables = len(HAN.findall(text))
    return {
        "phrases": phrases,
        "rhyme_stress": tail_text(tail(text, size)),
        "mandarin_syllables": syllables,
        "syllables_per_beat": syllables / 4,
        "bar_seconds": round(240 / bpm, 2) if bpm else None,
    }
