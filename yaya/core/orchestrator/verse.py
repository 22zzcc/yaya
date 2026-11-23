"""四行押韵编排、试唱分析与定点回改。"""
import re
from time import monotonic

from yaya.core.config import settings
from yaya.core.config_files import parameters
from yaya.core.orchestrator.llm import call_model
from yaya.core.prompts.templates import VERSE_REVIEW_SYSTEM, VERSE_REWRITE_SYSTEM
from yaya.core.rhyme import rhyme_key, tail, tail_text
from yaya.core.tools import registry
from yaya.core.tracing import elapsed_ms, traced_rhyme_search

MODEL_ERRORS = (OSError, ValueError, KeyError, IndexError, AttributeError, TypeError)
MAX_REWRITES = parameters.verse.rewrite_rounds


def plan_verse(task):
    anchors = {}
    for number, (group, text) in enumerate(zip(task.scheme, task.text.splitlines()), 1):
        if group in anchors:
            continue
        sounds = tail(text, task.size)
        if not sounds:
            raise ValueError(f"第 {number} 行是 {group} 组的韵脚参照，句尾需要至少 {task.size} 个可识别的中文音节。")
        anchors[group] = {
            "group": group, "line": number, "text": text, "ending": tail_text(sounds),
            "rhyme_key": rhyme_key(sounds, task.mode),
        }
    if len({anchor["rhyme_key"] for anchor in anchors.values()}) != len(anchors):
        raise ValueError("A 和 B 的参照句落在同一个韵组，请换一个句尾或押韵规则。")
    return anchors


def _internal_rhymes(text, size, mode):
    phrases = [part.strip() for part in re.split(r"[|｜]", text) if part.strip()]
    examples, matches = {}, []
    for number, phrase in enumerate(phrases, 1):
        sounds = tail(phrase, size)
        if not sounds:
            continue
        key, ending = rhyme_key(sounds, mode), tail_text(sounds)
        earlier = examples.setdefault(key, {})
        for previous_ending, (previous, target) in earlier.items():
            if previous_ending != ending:
                evidence = registry.run("rhyme_check", text=phrase, target=target, size=size, mode=mode)
                matches.append({"from_phrase": previous, "to_phrase": number, "sounds": evidence})
                break
        if len(earlier) < 2:
            earlier.setdefault(ending, (number, phrase))
    return matches


def _inspect(lines, task, anchors):
    rows, issues = [], {}
    for number, (group, text) in enumerate(zip(task.scheme, lines), 1):
        anchor = anchors[group]
        fixed = number == anchor["line"]
        sounds = tail(text, task.size)
        evidence = None if fixed else registry.run(
            "rhyme_check", text=text, target=anchor["text"], size=task.size, mode=task.mode,
        )
        if not fixed and not evidence:
            if not sounds:
                issue = f"句尾不足 {task.size} 个可识别的中文音节。"
            elif tail_text(sounds) == anchor["ending"]:
                issue = f"句尾与参照「{anchor['ending']}」用字相同，请换个同韵词。"
            else:
                issue = f"句尾韵键为 {rhyme_key(sounds, task.mode)}，应匹配 {anchor['rhyme_key']}。"
            issues[number] = issue
        rows.append({
            "line": number, "group": group, "text": text, "anchor_line": anchor["line"],
            "status": "anchor" if fixed else ("matched" if evidence else "mismatch"),
            "ending": tail_text(sounds), "rhyme_key": rhyme_key(sounds, task.mode), "sounds": evidence or [],
            "flow": registry.run("flow_preview", text=text, size=task.size, bpm=task.bpm),
            "internal_rhymes": _internal_rhymes(text, task.size, task.mode),
        })
    return rows, issues


def _review(payload, editable):
    issues = call_model(VERSE_REVIEW_SYSTEM, payload)["issues"]
    if not isinstance(issues, list):
        raise ValueError("评审结果应为列表。")
    addressed = {}
    for issue in issues:
        number = issue["line"]
        if type(number) is int and number in editable and isinstance(issue["reason"], str):
            reason = issue["reason"].strip()[:300]
            if reason:
                addressed[number] = reason
    return addressed


def _rewrite(lines, issues, payload, task, anchors):
    edits = call_model(VERSE_REWRITE_SYSTEM, {**payload, "待修改": issues})["edits"]
    if not isinstance(edits, list):
        raise ValueError("改写结果应为列表。")
    changes, patched = [], lines.copy()
    seen = set()
    for edit in edits:
        if not isinstance(edit, dict):
            continue
        number = edit.get("line")
        text = edit.get("text")
        if type(number) is not int or number not in issues or number in seen or not isinstance(text, str):
            continue
        text = text.strip()
        if not text or len(text) > parameters.limits.line_text or len(text.splitlines()) != 1 or text == lines[number - 1]:
            continue
        anchor = anchors[task.scheme[number - 1]]
        evidence = registry.run(
            "rhyme_check", text=text, target=anchor["text"], size=task.size, mode=task.mode,
        )
        accepted = bool(evidence)
        changes.append({
            "line": number, "before": lines[number - 1], "after": text,
            "reason": str(edit.get("reason") or issues[number])[:300], "accepted": accepted,
        })
        if accepted:
            seen.add(number)
            patched[number - 1] = text
    return patched, changes


def stream_verse(task, anchors, *, trace=None):
    lines = task.text.splitlines()
    editable = set(range(1, len(lines) + 1)) - {anchor["line"] for anchor in anchors.values()}
    yield {"event": "status", "message": "按押韵方案检索词库…"}
    context = " ".join((task.intent, task.text))
    for anchor in anchors.values():
        lookup = traced_rhyme_search(trace, group=anchor["group"], target=anchor["text"], size=task.size,
                                     mode=task.mode, context=context, limit=parameters.verse.words_per_group)
        anchor.update(candidates=lookup["matches"], source=lookup["source"], note=lookup["note"])
    revisions, feedback = [], {}
    note = ""
    review = "not_run"
    for attempt in range(MAX_REWRITES + 1):
        rows, rhyme_issues = _inspect(lines, task, anchors)
        if not settings.model_configured:
            note = "已完成离线验韵和试唱分析。接入模型后可评审并定点回改。"
            break
        payload = {
            "原稿": task.text, "用户意图": task.intent, "押韵编排": task.scheme,
            "韵脚参照": anchors, "四行当前稿": lines, "逐行韵脚与节奏": rows,
            "可修改行": sorted(editable), "BPM": task.bpm, "已尝试的改写": revisions[-8:],
        }
        try:
            if rhyme_issues:
                feedback, review = {}, "pending_rhyme"
            else:
                yield {"event": "status", "message": "评审四行的衔接和试唱密度…"}
                started = monotonic()
                feedback = _review(payload, editable)
                review = "needs_revision" if feedback else "passed"
                if trace:
                    trace.event("verse.review", attempt=attempt, status=review, issues=len(feedback),
                                duration_ms=elapsed_ms(started))
            issues = rhyme_issues or feedback
            if not issues or attempt == MAX_REWRITES:
                break
            yield {"event": "status", "message": "只回改第 " + "、".join(map(str, sorted(issues))) + " 行…"}
            started = monotonic()
            lines, changes = _rewrite(lines, issues, payload, task, anchors)
            revisions.extend(changes)
            if trace:
                trace.event("verse.rewrite", attempt=attempt + 1, lines=sorted(issues),
                            received=len(changes), accepted=sum(item["accepted"] for item in changes),
                            duration_ms=elapsed_ms(started))
        except MODEL_ERRORS as exc:
            if trace:
                trace.event("verse.model_error", attempt=attempt, error_type=type(exc).__name__)
            note = "模型调用或返回格式有误，保留当前稿和程序验韵结果。"
            review = "unavailable"
            break

    if trace:
        trace.event("verse.result", scheme=task.scheme, rhyme_ok=not rhyme_issues,
                    review=review, revisions=len(revisions))
    yield {"event": "done", "scheme": task.scheme, "size": task.size, "bpm": task.bpm,
           "text": "\n".join(lines), "lines": rows, "anchors": list(anchors.values()),
           "rhyme_ok": not rhyme_issues, "rhyme_issues": rhyme_issues, "review": review,
           "feedback": feedback, "revisions": revisions, "note": note}
