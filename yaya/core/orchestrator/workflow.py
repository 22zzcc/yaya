"""编排引擎：押韵生成的编排流程，以状态事件流产出（供 SSE 使用）。"""
from time import monotonic

from yaya.core.config import settings
from yaya.core.config_files import parameters
from yaya.core.memory.manager import memory
from yaya.core.orchestrator.llm import call_model
from yaya.core.prompts.assemble import build_payload
from yaya.core.prompts.templates import GENERATE_SYSTEM, REVIEW_SYSTEM
from yaya.core.rhyme import check, tail
from yaya.core.tools.registry import registry
from yaya.core.tracing import elapsed_ms, traced_rhyme_search
from hooks.registry import default_pipeline


def prepare(task):
    """校验并解析任务，返回准备后的上下文；失败抛 ValueError。"""
    target = task.target or task.text.split("\n")[-1]
    if not tail(target, task.size):
        raise ValueError("目标韵脚的句尾需要有足够的中文音节。")
    lines = task.text.split("\n")
    line = task.line - 1 if task.line else len(lines) - 1
    if not 0 <= line < len(lines) or not lines[line].strip():
        raise ValueError("指定的修改行不存在或为空。")
    return {"target": target, "lines": lines, "line": line}


def blocked(text, terms):
    """治理钩子：文本包含任一禁用词时返回 True。"""
    return bool(default_pipeline.run("forbidden_terms", text=text, terms=terms))


def stream_generate(task, previous=None, *, trace=None):
    prepared = prepare(task)
    target, lines, line = prepared["target"], prepared["lines"], prepared["line"]
    original = task.text
    avoid = task.avoid.split()

    yield {"event": "status", "message": "检索词库候选…"}
    query = " ".join([original, task.intent, task.context, task.reply])
    lookup = traced_rhyme_search(trace, target=target, size=task.size, mode=task.mode, context=query)
    matches = [item for item in lookup["matches"] if not blocked(item["text"], avoid)]
    words = [item["text"] for item in matches]
    personal = memory.retrieve(query) if task.personal else []
    refs, note = registry.run("web_search", task.search_query) if task.search_query else ([], "")

    result = {
        "words": matches,
        "candidates": [], "references": refs, "note": " ".join(filter(None, (lookup["note"], note))),
        "edited_line": line + 1,
        "personal_ids": [row["id"] for row in personal],
        "trace": [{"stage": "词库检索", "detail": (
            f"Milvus 韵键 {lookup['rhyme_key']}，找到 {len(words)} 项可用候选。"
            if lookup["available"] else lookup["note"]
        )}],
    }

    if task.skill == "reply" and not task.reply:
        if trace:
            trace.event("generation.skipped", reason="reply_missing")
        result["note"] += " 请填写要回应的原话或观点。"
        yield {"event": "result", "result": result}
        return
    if not settings.model_configured:
        if trace:
            trace.event("generation.skipped", reason="model_unconfigured")
        result["note"] += " 当前为词库模式。配置模型后可生成整句候选并评价表达取舍。"
        yield {"event": "result", "result": result}
        return

    payload = build_payload(task, target, line, words, avoid, personal, refs, previous)
    yield {"event": "status", "message": "模型生成候选…"}
    accepted = {}
    failures = []
    for attempt in range(1, parameters.single.generation_attempts + 1):
        stage = f"生成第 {attempt} 轮"
        started = monotonic()
        try:
            response = call_model(GENERATE_SYSTEM, payload)
            items = response["candidates"]
            if not isinstance(items, list):
                raise ValueError("候选应为列表。")
            items = items[:10]
            before = len(accepted)
            for item in items:
                if not isinstance(item, dict) or not isinstance(item.get("text"), str):
                    continue
                candidate = item["text"].strip()
                if not candidate or len(candidate.splitlines()) != 1 or len(candidate) > parameters.limits.line_text:
                    continue
                sounds = check(candidate, target, task.size, task.mode)
                if not sounds or blocked(candidate, avoid) or candidate == lines[line].strip():
                    failures.append(candidate[:100])
                    continue
                valid_ids = [ref["id"] for ref in refs]
                source_ids = item.get("sources", [])
                updated = lines.copy()
                updated[line] = candidate
                accepted[candidate] = {
                    "text": candidate, "full_text": "\n".join(updated), "sounds": sounds,
                    "strategy": str(item.get("strategy", "押韵改写"))[:30],
                    "reason": str(item.get("reason", ""))[:300],
                    "sources": [i for i in valid_ids if isinstance(source_ids, list) and i in source_ids],
                }
            result["trace"].append({
                "stage": stage, "detail": f"模型返回 {len(items)} 条，新增 {len(accepted) - before} 条通过验韵与输入限制。",
            })
            if trace:
                trace.event("generation.round", attempt=attempt, received=len(items),
                            passed=len(accepted) - before, duration_ms=elapsed_ms(started))
            if len(accepted) >= parameters.single.target_candidates:
                break
            payload["已经通过的候选"] = list(accepted)
            payload["需重做的候选"] = failures[-6:]
        except (OSError, ValueError, KeyError, IndexError, AttributeError, TypeError) as exc:
            if trace:
                trace.event("generation.error", attempt=attempt, error_type=type(exc).__name__,
                            duration_ms=elapsed_ms(started))
            result["note"] += " 模型调用或返回格式有误，当前可参考词库结果。"
            result["trace"].append({"stage": stage, "detail": "模型请求失败或返回格式无效。"})
            break

    if accepted:
        yield {"event": "status", "message": "内容评审…"}
        started = monotonic()
        try:
            review = call_model(REVIEW_SYSTEM, {**payload, "待评审候选": list(accepted)})
            reviewed = []
            options = list(accepted.values())
            seen = set()
            rejected = {}
            for row in review["reviews"]:
                index = row["index"]
                if type(index) is not int or not 0 <= index < len(options) or index in seen:
                    continue
                if row["fit"] is False:
                    rejected[index] = str(row.get("reason") or "内容评审未通过。")[:300]
                    seen.add(index)
                    continue
                if row["fit"] is not True:
                    continue
                score = [row.get(key) for key in ("relevance", "naturalness")]
                if any(type(v) is not int or not 0 <= v <= 4 for v in score):
                    continue
                seen.add(index)
                item = options[index]
                item["reason"] = str(row.get("reason") or item["reason"])[:300]
                reviewed.append((sum(score), item))
            reviewed.sort(key=lambda pair: -pair[0])
            result["candidates"] = [item for _, item in reviewed[:parameters.single.display_limit]]
            detail = f"{len(accepted)} 条送评，{len(reviewed)} 条通过，展示 {len(result['candidates'])} 条。"
            if not reviewed:
                result["candidates"] = [
                    {**item, "strategy": "待确认", "reason": rejected.get(index, item["reason"])}
                    for index, item in enumerate(options[:parameters.single.display_limit])
                ]
                count = len(result["candidates"])
                detail = f"{len(accepted)} 条送评，0 条通过，保留 {count} 条验韵通过的句子供确认。"
                result["note"] += " 内容评审没有通过稿，以下备选已通过验韵，请确认是否符合你的表达。"
            result["trace"].append({
                "stage": "内容评审", "detail": detail,
            })
            if trace:
                trace.event("review.finished", submitted=len(accepted), passed=len(reviewed),
                            displayed=len(result["candidates"]), duration_ms=elapsed_ms(started))
        except (OSError, ValueError, KeyError, IndexError, AttributeError, TypeError) as exc:
            if trace:
                trace.event("review.error", error_type=type(exc).__name__, duration_ms=elapsed_ms(started))
            result["note"] += " 内容评审未完成，保留已通过音韵检查的候选供人工确认。"
            result["candidates"] = list(accepted.values())[:parameters.single.display_limit]
            result["trace"].append({"stage": "内容评审", "detail": "评审未完成，已保留验韵通过的候选。"})

    if not result["candidates"]:
        result["note"] += " 当前约束下未找到可展示的整句，试试修改韵脚或参考下方词库。"
    if trace:
        trace.event("generation.result", candidates=len(result["candidates"]))
    yield {"event": "result", "result": result}
