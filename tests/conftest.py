"""测试前置：在导入 app 之前指向临时数据库并关闭外部服务。"""
import json
import os
import tempfile

import pytest

_tmp = tempfile.TemporaryDirectory()
os.environ["YAYA_DB"] = os.path.join(_tmp.name, "test.sqlite3")
os.environ["YAYA_TRACE_PATH"] = os.path.join(_tmp.name, "trace.jsonl")
os.environ["YAYA_LLM_URL"] = ""
os.environ["YAYA_LLM_MODEL"] = ""
os.environ.pop("YAYA_SEARCH_URL", None)
os.environ.pop("YAYA_REDIS_URL", None)
os.environ["YAYA_MILVUS_URL"] = "http://milvus.test"
os.environ["YAYA_EMBEDDING_URL"] = ""
os.environ["YAYA_EMBEDDING_MODEL"] = ""

from yaya.models import engine, init_db  # noqa: E402
from yaya.core.rhyme import word_chunks  # noqa: E402
from yaya.core.tools import milvus  # noqa: E402
from sqlmodel import SQLModel  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_db():
    SQLModel.metadata.drop_all(engine)
    init_db()
    yield


@pytest.fixture(autouse=True)
def _milvus_fixture(monkeypatch):
    words = list(word_chunks())
    chars = [
        {"character": "行", "pinyin": "hang", "tone": 2, "strict_1": "ang"},
        {"character": "霜", "pinyin": "shuang", "tone": 1, "strict_1": "uang"},
        {"character": "霞", "pinyin": "xia", "tone": 2, "strict_1": "ia"},
    ]

    def matching(row, clause):
        field, operation, literal = clause.split(" ", 2)
        value = json.loads(literal)
        if operation == "in":
            return row[field] in value
        if operation == "!=":
            return row[field] != value
        assert operation == "=="
        return row[field] == value

    def request(url, payload, **kwargs):
        assert url == "http://milvus.test/v2/vectordb/entities/query"
        source = chars if payload["collectionName"] == milvus.settings.milvus_character_collection else words
        matches = (row for row in source if all(matching(row, clause) for clause in payload["filter"].split(" and ")))
        return {"code": 0, "data": list(matches)[:payload["limit"]]}

    monkeypatch.setattr(milvus, "request_json", request)
