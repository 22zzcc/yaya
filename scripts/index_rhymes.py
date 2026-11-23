"""把词库切成候选词条并写入配置好的 Milvus 集合。"""
from hashlib import sha256
from time import monotonic, sleep

from yaya.core.config import settings
from yaya.core.rhyme import word_chunks
from yaya.core.tools.milvus import embed, milvus


def string_field(name, max_length, **kwargs):
    return {
        "fieldName": name, "dataType": "VarChar",
        "elementTypeParams": {"max_length": str(max_length)}, **kwargs,
    }


def create_collection(dim):
    keys = [f"{mode}_{size}" for size in (1, 2, 3) for mode in ("strict", "group")]
    fields = [
        string_field("id", 64, isPrimary=True),
        string_field("text", 2048),
        string_field("tags", 1024),
        *(string_field(name, 64) for name in keys),
        *(string_field(f"tail_{size}", 32) for size in (1, 2, 3)),
        {"fieldName": "embedding", "dataType": "FloatVector", "elementTypeParams": {"dim": str(dim)}},
    ]
    indexes = [
        {"fieldName": "embedding", "indexName": "embedding_cosine", "metricType": "COSINE",
         "params": {"index_type": "FLAT"}},
        *({"fieldName": name, "indexName": f"{name}_idx", "params": {"index_type": "INVERTED"}}
          for name in keys),
    ]
    description = f"Yaya word rhymes; embedding={settings.embedding_model}"
    milvus("collections/create", schema={"autoID": False, "fields": fields}, indexParams=indexes,
           description=description)
    if milvus("collections/describe").get("description") != description:
        milvus("collections/alter_properties", properties={"collection.description": description})


def build_index():
    chunks = list({row["text"]: row for row in word_chunks()}.values())
    if not chunks:
        raise ValueError("词库没有可入库的词条。")
    already_exists = milvus("collections/has")["has"]
    if already_exists:
        description = milvus("collections/describe").get("description", "")
        if description != f"Yaya word rhymes; embedding={settings.embedding_model}":
            raise ValueError("同名词组集合的向量模型不同，请更换集合名。")
    operation, count = ("entities/upsert", "upsertCount") if already_exists else ("entities/insert", "insertCount")
    for offset in range(0, len(chunks), 32):
        batch = chunks[offset:offset + 32]
        vectors = embed([f'{row["text"]} {row["tags"]}'.strip() for row in batch])
        if offset == 0 and not already_exists:
            create_collection(len(vectors[0]))
        payload = [
            {"id": sha256(row["text"].encode("utf-8")).hexdigest(), **row, "embedding": vector}
            for row, vector in zip(batch, vectors)
        ]
        if milvus(operation, data=payload)[count] != len(payload):
            raise RuntimeError("Milvus 写入词条数量与批次不一致。")
    milvus("collections/flush")
    if milvus("collections/get_load_state")["loadState"] != "LoadStateLoaded":
        milvus("collections/load")
    deadline = monotonic() + 60
    while monotonic() < deadline:
        if milvus("collections/get_load_state")["loadState"] == "LoadStateLoaded":
            break
        sleep(1)
    else:
        raise RuntimeError("词组集合未能加载。")
    count_rows = milvus("entities/query", filter="", outputFields=["count(*)"], consistencyLevel="Strong")
    if count_rows != [{"count(*)": len(chunks)}]:
        raise RuntimeError(f"Milvus 词条数与源词库不同：{count_rows}。删除过源词条时应用新集合名。")
    return len(chunks)


if __name__ == "__main__":
    if not all((settings.milvus_url, settings.embedding_model)):
        raise SystemExit("请配置 Milvus 地址和向量模型。")
    try:
        count = build_index()
    except (ImportError, OSError, RuntimeError, ValueError, KeyError, TypeError, IndexError) as exc:
        raise SystemExit(f"入库失败：{exc}") from None
    print(f"已将 {count} 条词条写入 {settings.milvus_collection}，集合加载并核对通过。")
