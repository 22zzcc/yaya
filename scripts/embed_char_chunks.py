"""使用 BGE Small 中文模型，将字音 chunk 批量编码为本地向量。"""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir
from time import monotonic

import numpy as np
from fastembed import TextEmbedding

try:
    import resource
except ImportError:
    resource = None

MODEL = "BAAI/bge-small-zh-v1.5"
DIMENSION = 512
ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "yaya" / "outputs" / "char-chunks" / "chunks.jsonl"
OUTPUT = SOURCE.parent / "bge-small-zh-v1.5"


def peak_rss_mib():
    if resource is None:
        return None
    unit = 1024**2 if sys.platform == "darwin" else 1024
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / unit, 1)


def check_memory(limit):
    peak = peak_rss_mib()
    if peak is not None and peak > limit:
        raise RuntimeError(f"内存峰值 {peak} MiB 已超过 {limit} MiB，停止写出。")


def load_inputs(source):
    content = source.read_bytes()
    ids, texts = [], []
    for line in content.splitlines():
        row = json.loads(line)
        ids.append(row["id"])
        texts.append(row["embedding_text"])
    if not ids or len(set(ids)) != len(ids) or any(
        not isinstance(text, str) or not text.strip() for text in texts
    ):
        raise ValueError("chunk 必须有唯一 ID 和非空的 embedding_text。")
    return ids, texts, hashlib.sha256(content).hexdigest()


def encode(args):
    start = monotonic()
    ids, texts, source_hash = load_inputs(args.source)
    if args.out.exists():
        raise FileExistsError(f"输出目录已存在：{args.out}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    print(f"加载 {MODEL}，将处理 {len(ids)} 条字音。", flush=True)
    model = TextEmbedding(model_name=MODEL, cache_dir=str(args.cache_dir), threads=2)
    check_memory(args.memory_limit_mib)

    with TemporaryDirectory(prefix=".bge-", dir=args.out.parent) as staging:
        ready = Path(staging) / "ready"
        ready.mkdir()
        vectors = np.lib.format.open_memmap(
            ready / "vectors.npy", mode="w+", dtype=np.float32, shape=(len(ids), DIMENSION),
        )
        max_norm_error = 0.0
        for offset in range(0, len(texts), args.batch_size):
            batch = texts[offset:offset + args.batch_size]
            matrix = np.asarray(list(model.embed(batch, batch_size=args.batch_size)), dtype=np.float32)
            if matrix.shape != (len(batch), DIMENSION) or not np.isfinite(matrix).all():
                raise RuntimeError(f"第 {offset + 1} 条开始的批次返回了无效向量。")
            error = float(np.max(np.abs(np.linalg.norm(matrix, axis=1) - 1)))
            if error > 0.001:
                raise RuntimeError(f"第 {offset + 1} 条开始的批次存在未归一化的向量。")
            max_norm_error = max(max_norm_error, error)
            vectors[offset:offset + len(batch)] = matrix
            check_memory(args.memory_limit_mib)
            if offset == 0 or (offset + len(batch)) % 1024 == 0:
                print(f"已编码 {offset + len(batch)} / {len(ids)} 条", flush=True)
        vectors.flush()
        del vectors

        with (ready / "index.jsonl").open("w", encoding="utf-8") as file:
            for row, key in enumerate(ids):
                print(json.dumps({"row": row, "id": key}, ensure_ascii=False), file=file)

        vector_file = ready / "vectors.npy"
        with vector_file.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256") if hasattr(hashlib, "file_digest") else hashlib.sha256(file.read())
        manifest = {
            "model": MODEL, "runtime": f"fastembed {version('fastembed')}",
            "dimension": DIMENSION, "dtype": "float32", "rows": len(ids),
            "l2_normalized": True, "max_l2_norm_error": max_norm_error,
            "input_field": "embedding_text", "source_filename": args.source.name,
            "source_sha256": source_hash, "vector_file": vector_file.name, "index_file": "index.jsonl",
            "vectors_sha256": digest.hexdigest(), "vector_bytes": vector_file.stat().st_size,
            "batch_size": args.batch_size, "peak_rss_mib": peak_rss_mib(),
            "duration_seconds": round(monotonic() - start, 2),
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
        (ready / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        ready.rename(args.out)
    print(json.dumps(manifest), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument("--cache-dir", type=Path, default=Path(gettempdir()) / "yaya-fastembed")
    parser.add_argument("--batch-size", type=int, choices=(8, 16, 32, 64), default=32)
    parser.add_argument("--memory-limit-mib", type=int, default=768)
    args = parser.parse_args()
    try:
        encode(args)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
