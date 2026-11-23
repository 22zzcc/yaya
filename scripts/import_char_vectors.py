"""将 Yaya 字音和本地 BGE 向量写入独立 Milvus 集合。"""
import argparse
import ast
import hashlib
import json
import os
import struct
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic, sleep

from yaya.core.http import request_json

ROOT = Path(__file__).resolve().parents[1] / "yaya" / "outputs" / "char-chunks"
DEFAULT_COLLECTION = "yaya_char_readings_bge_small_zh_v1_5"
STRING_FIELDS = {
    "id": 64, "character": 8, "pinyin": 32, "initial": 16, "final": 32, "medial": 16,
    "nucleus": 16, "coda": 16, "strict_1": 32, "embedding_text": 256,
}
SCALAR_FIELDS = ["id", "character", "pinyin", "tone", "strict_1"]


class Milvus:
    def __init__(self, url, collection, token):
        self.url = url.rstrip("/")
        self.collection = collection
        self.headers = {"Request-Timeout": "30"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"

    def call(self, operation, **fields):
        request = {"collectionName": self.collection, **fields}
        response = request_json(f"{self.url}/v2/vectordb/{operation}", request, headers=self.headers, timeout=35)
        if response.get("code") != 0:
            raise RuntimeError(f"Milvus {operation}: {response.get('code')} {response.get('message', '')}")
        return response.get("data")

    def prepare(self, dimension, description):
        fields = [
            {"fieldName": name, "dataType": "VarChar", "elementTypeParams": {"max_length": str(width)},
             **({"isPrimary": True} if name == "id" else {})}
            for name, width in STRING_FIELDS.items()
        ]
        fields.extend([
            {"fieldName": "tone", "dataType": "Int8"},
            {"fieldName": "source_line", "dataType": "Int32"},
            {"fieldName": "embedding", "dataType": "FloatVector", "elementTypeParams": {"dim": str(dimension)}},
        ])
        indexes = [
            {"fieldName": "embedding", "indexName": "embedding_cosine", "metricType": "COSINE",
             "params": {"index_type": "FLAT"}},
            {"fieldName": "strict_1", "indexName": "strict_1_idx", "params": {"index_type": "INVERTED"}},
        ]
        return self.prepare_collection(fields, indexes, description)

    def prepare_collection(self, fields, indexes, description):
        if self.call("collections/has")["has"]:
            existing = self.call("collections/describe")
            if existing.get("description") != description:
                raise ValueError("同名集合的模型或数据版本不同，请使用新集合名。")
            return False
        self.call(
            "collections/create", schema={"autoID": False, "enableDynamicField": False, "fields": fields},
            description=description, indexParams=indexes, params={"consistencyLevel": "Strong", "shardsNum": 1},
        )
        if self.call("collections/describe").get("description") != description:
            self.call("collections/alter_properties", properties={"collection.description": description})
        if self.call("collections/describe").get("description") != description:
            raise RuntimeError("Milvus 未保存模型和向量校验信息。")
        return True

    def load(self):
        if self.call("collections/get_load_state")["loadState"] == "LoadStateLoaded":
            return
        self.call("collections/load")
        deadline = monotonic() + 90
        while monotonic() < deadline:
            if self.call("collections/get_load_state")["loadState"] == "LoadStateLoaded":
                return
            sleep(1)
        raise RuntimeError("Milvus 集合未能在 90 秒内加载完成。")


def sha256_file(path):
    sha = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def read_lines(path):
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def read_vectors(path, shape):
    # embed_char_chunks writes non-object little-endian float32 NPY v1.0.
    with path.open("rb") as file:
        if file.read(8) != b"\x93NUMPY\x01\x00":
            raise ValueError("向量文件不是受支持的 NPY v1.0。")
        header_length = struct.unpack("<H", file.read(2))[0]
        schema = ast.literal_eval(file.read(header_length).decode("ascii").strip())
        if schema != {"descr": "<f4", "fortran_order": False, "shape": shape}:
            raise ValueError("向量格式与 manifest 不一致。")
        data = file.read()
    unpack = struct.Struct(f"<{shape[1]}f")
    if len(data) != shape[0] * unpack.size:
        raise ValueError("向量文件的数据长度与形状不一致。")
    return lambda row: unpack.unpack_from(data, row * unpack.size)


def read_artifacts(root):
    chunk_path = root / "chunks.jsonl"
    run = root / "bge-small-zh-v1.5"
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    matrix_path = run / manifest["vector_file"]
    if sha256_file(chunk_path) != manifest["source_sha256"] or sha256_file(matrix_path) != manifest["vectors_sha256"]:
        raise ValueError("chunk 或向量文件与 manifest 的校验值不同。")
    chunks = read_lines(chunk_path)
    index = read_lines(run / manifest["index_file"])
    expected_shape = (manifest["rows"], manifest["dimension"])
    if len(chunks) != len(index) or len(chunks) != expected_shape[0]:
        raise ValueError("chunk、索引或向量的数量不一致。")
    if manifest["dtype"] != "float32":
        raise ValueError("Milvus 字音集合需要 float32 向量。")
    ids = {chunk["id"] for chunk in chunks}
    if len(ids) != len(chunks) or any(
        row != {"row": i, "id": chunk["id"]} for i, (row, chunk) in enumerate(zip(index, chunks))
    ):
        raise ValueError("字音 ID 重复或向量行号与索引不一致。")
    return manifest, chunks, read_vectors(matrix_path, expected_shape)


def verify(client, chunks, vectors):
    count = client.call("entities/query", filter="", outputFields=["count(*)"], consistencyLevel="Strong")
    expected = len(chunks)
    if count != [{"count(*)": expected}]:
        raise RuntimeError(f"Milvus 记录数应为 {expected}，实际返回 {count}。")
    rows = client.call("entities/query", filter="", outputFields=["id"], limit=expected, consistencyLevel="Strong")
    if {row["id"] for row in rows} != {chunk["id"] for chunk in chunks} or len(rows) != expected:
        raise RuntimeError("Milvus 主键与原始字音列表不一致。")

    readings = client.call("entities/query", filter='character == "行"', outputFields=SCALAR_FIELDS, limit=20)
    if {row["id"] for row in readings} != {chunk["id"] for chunk in chunks if chunk["text"] == "行"}:
        raise RuntimeError("多音字“行”的读音查询不完整。")
    sample_id = "U+884C:xing2"
    position = next(i for i, chunk in enumerate(chunks) if chunk["id"] == sample_id)
    rhyme = chunks[position]["metadata"]["strict_1"]
    hits = client.call(
        "entities/search", annsField="embedding", data=[vectors(position)],
        filter=f"strict_1 == {json.dumps(rhyme)}", limit=5, outputFields=SCALAR_FIELDS,
        searchParams={"metricType": "COSINE"},
    )
    if not hits or any(hit["strict_1"] != rhyme for hit in hits) or sample_id not in {hit["id"] for hit in hits}:
        raise RuntimeError("单押键过滤或向量搜索未通过验证。")
    return {"rows_verified": expected, "query_character": readings, "rhyme_filter": rhyme, "search_results": hits}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--url", default="http://127.0.0.1:19530")
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()

    start = monotonic()
    manifest, chunks, vectors = read_artifacts(args.root)
    client = Milvus(args.url, args.collection, os.environ.get("YAYA_MILVUS_TOKEN", ""))
    if not args.verify_only:
        created = client.prepare(manifest["dimension"], f"{manifest['model']} {manifest['vectors_sha256']}")
        operation, count_field = ("entities/insert", "insertCount") if created else ("entities/upsert", "upsertCount")
        for offset in range(0, len(chunks), 128):
            batch = [
                {"id": chunk["id"], "character": chunk["text"], "embedding_text": chunk["embedding_text"],
                 **chunk["metadata"], "embedding": vectors(i)}
                for i, chunk in enumerate(chunks[offset:offset + 128], offset)
            ]
            result = client.call(operation, data=batch)
            if result[count_field] != len(batch):
                raise RuntimeError(f"第 {offset + 1} 条起的写入条数不一致。")
            if (offset + len(batch)) % 1024 == 0:
                print(f"已写入 {offset + len(batch)} / {len(chunks)} 条", flush=True)
        client.call("collections/flush")
    client.load()
    receipt = {
        "endpoint": client.url, "collection": client.collection, "model": manifest["model"],
        "dimension": manifest["dimension"], "vectors_sha256": manifest["vectors_sha256"],
        **verify(client, chunks, vectors),
        "elapsed_seconds": round(monotonic() - start, 2),
        "verified_at": datetime.now(timezone.utc).isoformat(),
    }
    if not args.verify_only:
        path = args.root / "bge-small-zh-v1.5" / "milvus-import.json"
        path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == "__main__":
    main()
