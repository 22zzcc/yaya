"""从字音标注表生成向量入库用的 JSONL。"""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "yaya/data/chars.tsv"
DEFAULT_OUTPUT = ROOT / "yaya/outputs/char-chunks/chunks.jsonl"


def build(source, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp")
    with source.open(encoding="utf-8", newline="") as table, temporary.open("w", encoding="utf-8", newline="\n") as stream:
        seen = set()
        for line, row in enumerate(csv.DictReader(table, delimiter="\t"), 2):
            character = row["字"]
            pinyin = row["拼音"].replace("ü", "v")
            tone = int(row["声调"])
            initial = row["声母"].removeprefix("-")
            final = row["韵母"].replace("v", "ü")
            medial, nucleus, coda = row["韵头-韵腹-韵尾"].replace("v", "ü").split("-")
            key = f"U+{ord(character):04X}:{pinyin}{tone}"
            if key in seen:
                raise ValueError(f"重复字音 {key}")
            seen.add(key)
            reading = f"{pinyin.replace('v', 'ü')}{tone}"
            chunk = {"id": key, "text": character, "embedding_text": f"汉字：{character}。读音：{reading}。",
                     "metadata": {"pinyin": pinyin, "tone": tone, "initial": initial, "final": final, "medial": medial,
                                  "nucleus": nucleus, "coda": coda, "strict_1": "apical" if nucleus in ("ɿ", "ʅ") else final,
                                  "source_line": line}}
            print(json.dumps(chunk, ensure_ascii=False, separators=(",", ":")), file=stream)
    temporary.replace(output)
    return len(seen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    print(f"已生成 {build(args.source, args.out)} 条字音，输出到 {args.out}")


if __name__ == "__main__":
    main()
