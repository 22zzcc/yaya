"""构建常用字拼音标注表 yaya/data/chars.tsv（离线，基于 pypinyin 内置数据）。

约定：
- 单字读音取原调（普通话连读变调不单列，仅一/不受此影响）。
- 例词归并到该字的词典读音；一/不的例词标注实际声调，如「一个(2)」。
- 词组读音偶有错误（如「饱和点」的和标成 huó），用 OVERRIDES 订正。

用法：python scripts/build_chars.py
输出：yaya/data/chars.tsv 与 yaya/data/finals.tsv
"""
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from pypinyin import phrases_dict
import pypinyin.pinyin_dict as pyd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "yaya" / "data" / "chars.tsv"
FINALS_OUT = ROOT / "yaya" / "data" / "finals.tsv"
TOP_N = 3500
MAX_EXAMPLES = 4

HAN = re.compile(r"[一-鿿]")

# 普通话连读变调：字 -> (原调无调拼音, 原调声调)。
# 只删「同拼音基底、声调不同」的变调读音；不、一等字的其它真多音（如 不 fǒu/fōu/fū）保留。
SANDHI = {"一": ("yi", "1"), "不": ("bu", "4")}

# 词组读音订正：(词, 字) -> (无调拼音, 原调声调)
OVERRIDES = {
    ("饱和点", "和"): ("he", "2"),  # 「和」在饱和点读 hé，非 huó
}

INITIALS = ("zh", "ch", "sh", "b", "p", "m", "f", "d", "t", "n", "l",
            "g", "k", "h", "j", "q", "x", "r", "z", "c", "s")

_TONE = {0x0304: "1", 0x0301: "2", 0x030C: "3", 0x0300: "4"}


def strip_tone(s):
    nfd = unicodedata.normalize("NFD", s)
    tone, base = "5", nfd
    for cp, t in _TONE.items():
        ch = chr(cp)
        if ch in nfd:
            tone, base = t, nfd.replace(ch, "", 1)
            break
    return unicodedata.normalize("NFC", base).replace("ü", "v"), tone


def get_initial(base):
    for ini in INITIALS:
        if base.startswith(ini):
            return ini
    return ""


def _abbrev(rest):
    return {"iu": "iou", "ui": "uei", "un": "uen"}.get(rest, rest)


def get_final(initial, rest):
    if initial in ("j", "q", "x") and rest.startswith("u"):
        rest = "v" + rest[1:]
    if initial == "":
        if rest.startswith("y"):
            if rest == "yi":
                return "i"
            if rest == "yin":
                return "in"
            if rest == "ying":
                return "ing"
            if rest.startswith("yu"):
                return "v" + rest[2:]
            return "i" + rest[1:]
        if rest.startswith("w"):
            if rest == "wu":
                return "u"
            return "u" + rest[1:]
        return _abbrev(rest)
    return _abbrev(rest)


DECOMPOSE = {
    "a": ("", "a", ""), "o": ("", "o", ""), "e": ("", "e", ""), "ê": ("", "ê", ""),
    "i": ("", "i", ""), "u": ("", "u", ""), "v": ("", "v", ""), "er": ("", "er", ""),
    "ai": ("", "a", "i"), "ei": ("", "e", "i"), "ao": ("", "a", "u"), "ou": ("", "o", "u"),
    "ia": ("i", "a", ""), "ie": ("i", "ê", ""), "ua": ("u", "a", ""), "uo": ("u", "o", ""),
    "ve": ("v", "ê", ""), "iao": ("i", "a", "u"), "iou": ("i", "o", "u"),
    "uai": ("u", "a", "i"), "uei": ("u", "e", "i"),
    "an": ("", "a", "n"), "en": ("", "e", "n"), "in": ("", "i", "n"), "vn": ("", "v", "n"),
    "ang": ("", "a", "ng"), "eng": ("", "e", "ng"), "ing": ("", "i", "ng"), "ong": ("", "o", "ng"),
    "ian": ("i", "a", "n"), "uan": ("u", "a", "n"), "van": ("v", "a", "n"), "uen": ("u", "e", "n"),
    "iang": ("i", "a", "ng"), "uang": ("u", "a", "ng"), "ueng": ("u", "e", "ng"), "iong": ("i", "o", "ng"),
}

APICAL = {"z": "ɿ", "c": "ɿ", "s": "ɿ", "zh": "ʅ", "ch": "ʅ", "sh": "ʅ", "r": "ʅ"}


def decompose(initial, final):
    if final == "i" and initial in APICAL:
        m, n, t = "", APICAL[initial], ""
    else:
        m, n, t = DECOMPOSE.get(final, ("", final, ""))
    return f"{m}-{n}-{t}"


def surface_tone(ch, i, parsed):
    """一/不 在词中的实际声调（连读变调）。"""
    if i + 1 >= len(parsed):
        return SANDHI[ch][1]
    nxt = parsed[i + 1][1] if parsed[i + 1] else "5"
    return "2" if nxt in ("4", "5") else "4"


def select_chars():
    path = Path(__file__).resolve().parent / "level-1.txt"
    if path.exists():
        chars = []
        for line in path.read_text(encoding="utf-8").splitlines():
            c = line.strip()
            if len(c) == 1 and HAN.match(c) and c not in chars:
                chars.append(c)
        return chars
    freq = Counter()
    for phrase in phrases_dict.phrases_dict:
        freq.update(c for c in set(phrase) if HAN.match(c))
    return [c for c, _ in freq.most_common(TOP_N)]


def build():
    char_dict = pyd.pinyin_dict
    chars = select_chars()

    rows = []
    key_to_row = {}

    for ch in chars:
        readings = char_dict.get(ord(ch), "")
        for r in readings.split(","):
            r = r.strip()
            if not r:
                continue
            base, tone = strip_tone(r)
            if ch in SANDHI and base == SANDHI[ch][0] and tone != SANDHI[ch][1]:
                continue  # 去掉连读变调，只保留原调
            initial = get_initial(base)
            final = get_final(initial, base[len(initial):])
            decomp = decompose(initial, final)
            key = (ch, base, tone)
            key_to_row[key] = len(rows)
            rows.append([ch, base, tone, initial or "-", final, decomp, ""])

    examples = defaultdict(set)
    for phrase, pinyin_lists in phrases_dict.phrases_dict.items():
        parsed = []
        for i in range(len(phrase)):
            if i < len(pinyin_lists) and pinyin_lists[i]:
                parsed.append(strip_tone(pinyin_lists[i][0]))
            else:
                parsed.append(None)
        for i, ch in enumerate(phrase):
            if parsed[i] is None:
                continue
            base, tone = parsed[i]
            if (phrase, ch) in OVERRIDES:
                base, tone = OVERRIDES[(phrase, ch)]
            elif ch in SANDHI and base == SANDHI[ch][0]:
                tone = SANDHI[ch][1]  # 变调归到原调
            key = (ch, base, tone)
            if key not in key_to_row:
                continue
            label = phrase
            if ch in SANDHI and base == SANDHI[ch][0]:
                label = f"{phrase}({surface_tone(ch, i, parsed)})"
            examples[key].add(label)

    for key, idx in key_to_row.items():
        words = sorted(examples.get(key, ()), key=lambda w: (len(w.split("(")[0]), w))[:MAX_EXAMPLES]
        rows[idx][-1] = " ".join(words)

    with OUT.open("w", encoding="utf-8") as f:
        f.write("\t".join(["字", "拼音", "声调", "声母", "韵母", "韵头-韵腹-韵尾", "例词"]) + "\n")
        for row in rows:
            f.write("\t".join(row) + "\n")

    with FINALS_OUT.open("w", encoding="utf-8") as f:
        f.write("\t".join(["韵母", "韵头-韵腹-韵尾"]) + "\n")
        for final in sorted(DECOMPOSE, key=lambda x: (len(x), x)):
            m, n, t = DECOMPOSE[final]
            f.write(f"{final}\t{m}-{n}-{t}\n")

    return len(chars), len(rows)


if __name__ == "__main__":
    n_chars, n_rows = build()
    print(f"常用字 {n_chars} 个，共 {n_rows} 行（含多音），写入 {OUT}")
    print(f"韵母拆解表写入 {FINALS_OUT}")
