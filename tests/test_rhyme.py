from yaya.core.rhyme import check, tail
from yaya.core.tools import registry


def test_tail_extracts_final_syllables():
    sounds = tail("海港", 2)
    assert len(sounds) == 2
    assert [s.char for s in sounds] == ["海", "港"]


def test_check_strict_double_rhyme():
    assert check("海港", "开场", 2, "strict") is not None


def test_check_rejects_identical_tail():
    assert check("开场", "开场", 2, "group") is None


def test_check_rejects_short_target():
    assert check("操场", "开场", 3, "strict") is None


def test_search_returns_matching_words():
    result = registry.run("rhyme_search", target="开场", size=2, mode="group", context="舞台 表演")
    assert result["source"] == "milvus"
    words = [row["text"] for row in result["matches"]]
    assert "海港" in words
    assert "开场" not in words
