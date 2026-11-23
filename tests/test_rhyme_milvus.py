from dataclasses import replace
from urllib.error import URLError

from yaya.core.tools import builtin, milvus


def test_milvus_semantic_search_and_degrade(monkeypatch):
    settings = replace(
        builtin.settings, milvus_url="http://milvus.test",
        embedding_url="http://embedding.test/v1/embeddings", embedding_model="test",
    )
    monkeypatch.setattr(builtin, "settings", settings)
    monkeypatch.setattr(milvus, "settings", settings)
    calls = []
    unavailable = set()

    def request(url, body, **kwargs):
        calls.append((url, body))
        if url in unavailable:
            raise URLError("unavailable")
        if url == settings.embedding_url:
            return {"data": [{"index": 0, "embedding": [0.1, 0.2]}]}
        return {"code": 0, "data": [{"text": "冰霜"}, {"text": "月光"}]}

    monkeypatch.setattr(milvus, "request_json", request)
    query_url = f"{settings.milvus_url}/v2/vectordb/entities/query"
    result = builtin.rhyme_search("星光", context="冬夜")
    assert result["ranking"] == "semantic"
    assert result["source"] == "milvus"
    assert [row["text"] for row in result["matches"]] == ["冰霜"]
    assert calls[-1][0].endswith("/entities/search")
    assert calls[-1][1]["filter"] == 'strict_2 == "ing|uang" and tail_2 != "星光"'
    assert calls[-1][1]["data"] == [[0.1, 0.2]]

    builtin.rhyme_search("星光")
    assert calls[-1][0] == query_url

    unavailable.add(settings.embedding_url)
    result = builtin.rhyme_search("星光", context="冬夜")
    assert result["source"] == "milvus"
    assert result["ranking"] == "exact"
    assert result["note"]
    assert calls[-1][0] == query_url

    unavailable.add(query_url)
    result = builtin.rhyme_search("星光", context="冬夜")
    assert result["source"] == "milvus"
    assert not result["available"]
    assert result["matches"] == []


def test_milvus_single_uses_stored_polyphonic_reading():
    result = builtin.rhyme_search("唱", size=1, limit=10)
    reading = next(row for row in result["matches"] if row["text"] == "行")
    assert reading["kind"] == "character"
    assert reading["sounds"][0]["候选"] == "行 hang2"


def test_milvus_triple_rhyme_uses_word_collection():
    result = builtin.rhyme_search("伴星光", size=3)
    assert result["collections"] == [builtin.settings.milvus_collection]
    assert {row["text"] for row in result["matches"]} == {"看冰霜"}
