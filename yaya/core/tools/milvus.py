"""通过 Milvus 按韵键过滤，并按上下文向量排序。"""
import json
import math
from functools import lru_cache
from threading import Lock

from yaya.core.config import settings
from yaya.core.http import request_json

_model_lock = Lock()


class MilvusError(RuntimeError):
    pass


def _auth(token):
    return {"Authorization": f"Bearer {token}"} if token else {}


def milvus(operation, *, collection=None, **payload):
    if not settings.milvus_url:
        raise MilvusError("Milvus 地址还未配置。")
    try:
        response = request_json(
            f"{settings.milvus_url.rstrip('/')}/v2/vectordb/{operation}",
            {"collectionName": collection or settings.milvus_collection, **payload},
            headers=_auth(settings.milvus_token),
            timeout=12,
        )
    except (OSError, ValueError) as exc:
        raise MilvusError(f"Milvus 请求失败（{operation}）。") from exc
    if not isinstance(response, dict) or response.get("code") != 0:
        detail = response.get("message", "") if isinstance(response, dict) else ""
        raise MilvusError(f"Milvus 请求失败（{operation}）：{detail}")
    return response.get("data")


@lru_cache(maxsize=1)
def _local_model(model_name, cache_dir):
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=model_name, cache_dir=cache_dir, threads=2, local_files_only=True)


def embed(texts):
    if not texts:
        return []
    if settings.embedding_url:
        response = request_json(
            settings.embedding_url,
            {"model": settings.embedding_model, "input": texts},
            headers=_auth(settings.embedding_key),
            timeout=15,
        )
        rows = sorted(response["data"], key=lambda row: row["index"])
        if [row["index"] for row in rows] != list(range(len(texts))):
            raise ValueError("向量服务返回的记录数或索引不匹配。")
        vectors = [row["embedding"] for row in rows]
    else:
        with _model_lock:
            model = _local_model(settings.embedding_model, settings.embedding_cache_dir)
        vectors = [vector.tolist() for vector in model.embed(texts, batch_size=32)]
    if len(vectors) != len(texts):
        raise ValueError("向量服务返回的记录数不匹配。")
    dim = len(vectors[0])
    if not dim or any(
        len(vector) != dim
        or any(type(value) not in (float, int) or not math.isfinite(value) for value in vector)
        for vector in vectors
    ):
        raise ValueError("向量服务返回了无效的向量。")
    return vectors


def search_milvus(collection, condition, output_fields, vector, limit):
    args = {"collection": collection, "filter": condition, "outputFields": output_fields, "limit": limit}
    if vector is not None:
        try:
            rows = milvus(
                "entities/search", **args, data=[vector], annsField="embedding",
                searchParams={"metricType": "COSINE"},
            )
            if isinstance(rows, list):
                return rows, "semantic"
        except MilvusError:
            pass
    rows = milvus("entities/query", **args)
    if not isinstance(rows, list):
        raise MilvusError("Milvus 返回的查询结果格式无效。")
    return rows, "exact"
