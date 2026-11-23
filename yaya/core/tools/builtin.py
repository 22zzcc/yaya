"""内置工具实现：押韵校验、词库检索、网络搜索。"""
import json
import math
from urllib.parse import urlencode, urlsplit

from yaya.core.config import settings
from yaya.core.config_files import parameters
from yaya.core.flow import flow_preview
from yaya.core.http import request_json
from yaya.core.rhyme import GROUP, check, rhyme_key, tail, tail_text
from yaya.core.tools.milvus import MilvusError, embed, search_milvus
from yaya.core.tools.registry import Tool, registry


def rhyme_check(text, target, size, mode):
    return check(text, target, size, mode)


def _match(row, ranking, **fields):
    score = row.get("distance")
    if ranking == "semantic" and type(score) in (int, float) and math.isfinite(score):
        fields["score"] = score
    return fields


def _word_matches(target, size, mode, context, limit, key, ending, vector):
    condition = (
        f"{mode}_{size} == {json.dumps(key, ensure_ascii=False)}"
        f" and tail_{size} != {json.dumps(ending, ensure_ascii=False)}"
    )
    rows, ranking = search_milvus(
        settings.milvus_collection, condition, ["text", "tags"], vector, limit,
    )
    if ranking == "exact" and context:
        rows = sorted(rows, key=lambda row: -sum(tag in context for tag in row.get("tags", "").split()))
    matches = {}
    for row in rows:
        word = row["text"]
        if word in matches:
            continue
        if (evidence := check(word, target, size, mode)):
            matches[word] = _match(row, ranking, text=word, sounds=evidence, kind="word")
    return list(matches.values()), ranking


def _char_matches(sound, mode, limit, vector):
    allowed = {sound.final}
    if mode == "group":
        allowed.update(final for final, group in GROUP.items() if group == sound.group)
    allowed = sorted(final.replace("v", "ü") for final in allowed)
    condition = (
        f"strict_1 in {json.dumps(allowed, ensure_ascii=False)}"
        f" and character != {json.dumps(sound.char, ensure_ascii=False)}"
    )
    rows, ranking = search_milvus(
        settings.milvus_character_collection, condition,
        ["character", "pinyin", "tone", "strict_1"], vector, limit,
    )
    matches = {}
    for row in rows:
        char = row["character"]
        if char == sound.char or row["strict_1"] not in allowed:
            continue
        evidence = [{
            "候选": f"{char} {row['pinyin']}{row['tone']}",
            "目标": f"{sound.char} {sound.pinyin}{sound.tone}",
            "同韵母": row["strict_1"] == sound.final.replace("v", "ü"),
        }]
        matches.setdefault(char, _match(row, ranking, text=char, sounds=evidence, kind="character"))
    return list(matches.values()), ranking


def rhyme_search(target, size=parameters.retrieval.size, mode=parameters.retrieval.mode,
                 context="", limit=parameters.retrieval.default_limit):
    if size not in (1, 2, 3) or mode not in {"strict", "group"} or not 1 <= limit <= parameters.retrieval.max_limit:
        raise ValueError("请检查押数、押韵规则或候选数量。")
    sounds = tail(target, size)
    if not sounds:
        raise ValueError("目标韵脚的句尾需要有足够的中文音节。")
    key = rhyme_key(sounds, mode)
    collection_names = [settings.milvus_collection]
    if size == 1:
        collection_names.append(settings.milvus_character_collection)
    result = {"rhyme_key": key, "source": "milvus", "collections": collection_names}
    vector = None
    note = ""
    context = context.strip()
    if context and settings.embedding_model:
        try:
            vector = embed([context])[0]
        except (ImportError, OSError, RuntimeError, ValueError, KeyError, TypeError, IndexError):
            note = "语义排序暂不可用，已在 Milvus 按韵键检索。"
    try:
        words, ranking = _word_matches(target, size, mode, context, limit, key, tail_text(sounds), vector)
        matches = words
        if size == 1:
            chars, char_ranking = _char_matches(sounds[0], mode, min(limit * 2, 100), vector)
            split = limit // 2
            merged = words[:split] + chars + words[split:]
            unique = {}
            for row in merged:
                unique.setdefault(row["text"], row)
            matches = list(unique.values())
            if char_ranking != ranking:
                ranking = "mixed"
        if vector is not None and ranking != "semantic":
            note = "部分向量排序暂不可用，相关结果已在 Milvus 按韵键检索。"
    except (MilvusError, ValueError, KeyError, TypeError):
        return {**result, "ranking": "", "available": False, "matches": [],
                "note": "Milvus 检索暂不可用，请检查服务和集合状态。"}
    return {**result, "ranking": ranking, "available": True, "matches": matches[:limit], "note": note}


def web_search(query):
    if not settings.search_url:
        return [], "未配置搜索服务。可以直接填写参考上下文。"
    try:
        data = request_json(
            settings.search_url.rstrip("/") + "/search?" + urlencode({"q": query, "format": "json"}),
            timeout=8,
        )
        return [{"id": i, "title": str(row.get("title", ""))[:150], "url": row["url"],
                 "snippet": str(row.get("content", ""))[:450]}
                for i, row in enumerate(data.get("results", [])[:8], 1)
                if isinstance(row, dict) and isinstance(row.get("url"), str)
                and urlsplit(row["url"]).scheme in {"http", "https"}][:4], ""
    except (ValueError, OSError, AttributeError):
        return [], "搜索服务暂时不可用。可以直接填写参考上下文。"


def register_builtin_tools():
    registry.register(Tool("rhyme_check", "校验文本尾韵是否匹配目标韵脚。", rhyme_check))
    registry.register(Tool("rhyme_search", "按韵脚与上下文检索词库候选词。", rhyme_search))
    registry.register(Tool("flow_preview", "按四拍一小节估算中文音节密度并展示分句。", flow_preview))
    registry.register(Tool("web_search", "通过 SearXNG 检索梗/典故摘要与来源。", web_search))
    return registry
