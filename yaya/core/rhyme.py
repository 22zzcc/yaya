"""普通话尾韵规则与词组入库预处理。"""
import csv
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from pypinyin import Style, lazy_pinyin


HAN = re.compile(r"[㐀-鿿豈-﫿]")
GROUPS = (
    "a ia ua", "o e uo", "ie ve", "ai uai", "ei uei", "ao iao",
    "ou iou", "an ian uan van", "en in uen vn", "ang iang uang",
    "eng ing ueng ong iong", "i", "u", "v", "apical",
)
GROUP = {final: group.split()[0] for group in GROUPS for final in group.split()}
INITIALS = ("zh", "ch", "sh", "b", "p", "m", "f", "d", "t", "n", "l", "g", "k", "h", "j", "q", "x", "r", "z", "c", "s")
TAIL = re.compile(r"([㐀-鿿豈-﫿]+)[\s，。！？；：、,.!?;:…—”’」』）)\-]*$")
DATA = Path(__file__).parent.parent / "data"


@dataclass(frozen=True)
class Sound:
    char: str
    pinyin: str
    initial: str
    final: str
    tone: str

    @property
    def group(self):
        return GROUP.get(self.final, self.final)


@lru_cache(maxsize=1)
def annotated_readings():
    with (DATA / "chars.tsv").open(encoding="utf-8") as file:
        return {
            (row["字"], row["拼音"].replace("ü", "v"), row["声调"]): (
                row["声母"].removeprefix("-"), row["韵母"].replace("ü", "v")
            )
            for row in csv.DictReader(file, delimiter="\t")
        }


@lru_cache(maxsize=4096)
def tail(text, size):
    match = TAIL.search(text)
    if not match or len(match[1]) < size:
        return ()
    segment = match[1]
    readings = lazy_pinyin(segment, style=Style.TONE3, strict=True, neutral_tone_with_five=True)
    finals = lazy_pinyin(segment, style=Style.FINALS, strict=True)
    sounds = []
    for char, reading, final in zip(segment[-size:], readings[-size:], finals[-size:], strict=True):
        if not re.fullmatch(r"[a-züv]+[1-5]?", reading):
            return ()
        pinyin = reading.rstrip("12345")
        tone = reading[-1] if reading[-1].isdigit() else ""
        key = (char, pinyin.replace("ü", "v"), tone)
        if key in annotated_readings():
            initial, final = annotated_readings()[key]
        else:
            initial = next((i for i in INITIALS if pinyin.startswith(i)), "")
            final = final.replace("ü", "v")
        if re.fullmatch(r"(zh|ch|sh|r|z|c|s)i[1-5]?", reading):
            final = "apical"
        if not final:
            return ()
        sounds.append(Sound(char, pinyin, initial, final, tone))
    return tuple(sounds)


def signature(sounds, mode):
    return tuple(sound.final if mode == "strict" else sound.group for sound in sounds)


def rhyme_key(sounds, mode):
    return "|".join(part.replace("v", "ü") for part in signature(sounds, mode))


def tail_text(sounds):
    return "".join(sound.char for sound in sounds)


def check(text, target, size, mode):
    left, right = tail(text, size), tail(target, size)
    if not left or not right:
        return None
    if signature(left, mode) != signature(right, mode):
        return None
    if tail_text(left) == tail_text(right):
        return None
    return [{"候选": f"{a.char} {a.pinyin}{a.tone}", "目标": f"{b.char} {b.pinyin}{b.tone}",
             "同韵母": a.final == b.final} for a, b in zip(left, right)]


@lru_cache(maxsize=1)
def lexicon():
    with (DATA / "words.tsv").open(encoding="utf-8") as file:
        return tuple((row["word"], row["tags"]) for row in csv.DictReader(file, delimiter="\t"))


def word_chunks():
    for word, tags in lexicon():
        keys = {}
        for size in (1, 2, 3):
            sounds = tail(word, size)
            for mode in ("strict", "group"):
                keys[f"{mode}_{size}"] = rhyme_key(sounds, mode)
            keys[f"tail_{size}"] = tail_text(sounds)
        if keys["strict_1"]:
            yield {"text": word, "tags": tags, **keys}
