from __future__ import annotations

import re
from typing import Any


def _normalize(text: str | None) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _normalize_topic_key(value: str | None) -> str:
    s = _normalize(value).lower()
    s = re.sub(r"[^\w\u4e00-\u9fff ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _topic_tokens(value: str | None) -> set[str]:
    s = _normalize_topic_key(value)
    if not s:
        return set()
    ascii_tokens = {tok for tok in s.split() if len(tok) >= 2}
    han_tokens = set(re.findall(r"[\u4e00-\u9fff]{2,6}", s))
    return ascii_tokens | han_tokens


def _topic_overlap(lhs: str | None, rhs: str | None) -> float:
    left = _topic_tokens(lhs)
    right = _topic_tokens(rhs)
    if not left or not right:
        return 0.0
    inter = len(left & right)
    denom = max(1, min(len(left), len(right)))
    return inter / denom


def _mode_scope(response_mode: str | None) -> str:
    mode = _normalize(response_mode).lower()
    if mode in {
        'social_ack',
        'phatic_short_reply',
        'affective_ack',
        'ack_continuation',
        'support',
        'affective',
        'playful',
        'humor',
        'companion_small_talk',
        'social_bridge',
        'social_boundary_feedback',
    }:
        return 'social'
    if mode in {
        'analysis',
        'task',
        'debug_explain',
        'system_explain',
        'factual_explain',
        'reply_clarification',
        'user_correction',
    }:
        return 'task'
    return 'neutral'


def _note_scope(note: dict[str, Any]) -> str:
    explicit = _normalize(note.get('scope') or note.get('source_scope')).lower()
    if explicit in {'task', 'social', 'neutral'}:
        return explicit
    topic_class = _normalize(note.get('topic_class')).lower()
    if topic_class in {'technical', 'task'}:
        return 'task'
    if topic_class in {'social'}:
        return 'social'
    return _mode_scope(note.get('response_mode'))


def _strip_reply_filler(text: str) -> str:
    cleaned = _normalize(text)
    cleaned = re.sub(r"^(嗯+|好+|好的|行|那就|那|就是|其实)[，,：: ]*", "", cleaned)
    return cleaned.strip()


def _summarize_reply(reply_text: str) -> str | None:
    cleaned = _strip_reply_filler(reply_text)
    if not cleaned:
        return None
    parts = [part.strip() for part in re.split(r"[。！？!?]", cleaned) if part.strip()]
    if parts:
        return parts[0][:100]
    return cleaned[:100]


def _infer_open_loop(*, user_text: str, reply_text: str, response_mode: str, task_anchor: dict[str, Any] | None) -> str | None:
    anchor = dict(task_anchor or {})
    user_text = _normalize(user_text)
    reply_text = _normalize(reply_text)
    if response_mode in {'social_ack', 'phatic_short_reply', 'affective_ack', 'ack_continuation'}:
        return None
    if any(token in user_text for token in ['然后', '继续', '这个呢', '那个呢', '没讲完', '详细点', '具体点', '说清楚']):
        return user_text[:80]
    if anchor.get('pending_step'):
        return _normalize(str(anchor.get('pending_step')))[:80]
    if anchor.get('open_loop'):
        return _normalize(str(anchor.get('open_loop')))[:80]
    if reply_text and len(reply_text) >= 18 and response_mode in {'analysis', 'task', 'debug_explain', 'system_explain', 'factual_explain'}:
        return _summarize_reply(reply_text)
    return None


def _priority_for_mode(response_mode: str) -> float:
    if response_mode in {'analysis', 'task', 'debug_explain', 'system_explain'}:
        return 0.9
    if response_mode in {'factual_explain', 'reply_clarification', 'user_correction'}:
        return 0.8
    if response_mode == 'social_boundary_feedback':
        return 0.45
    return 0.3


def _ttl_for_mode(response_mode: str) -> int:
    if response_mode in {'analysis', 'task', 'debug_explain', 'system_explain'}:
        return 8
    if response_mode in {'factual_explain', 'reply_clarification', 'user_correction'}:
        return 6
    if response_mode == 'social_boundary_feedback':
        return 3
    return 2


def distill_session_note(
    *,
    user_text: str,
    reply_text: str,
    response_mode: str,
    topic: str | None,
    entities: list[str] | None = None,
    turn_index: int = 0,
    task_anchor: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if response_mode in {'social_ack', 'phatic_short_reply', 'affective_ack', 'ack_continuation'}:
        return {}
    anchor = dict(task_anchor or {})
    user_text = _normalize(user_text)
    topic = _normalize(topic) or _normalize(anchor.get('current_topic')) or None
    user_goal = _normalize(anchor.get('last_user_goal')) or user_text[:120] or _normalize(anchor.get('user_goal')) or None
    note = _summarize_reply(reply_text)
    open_loop = _infer_open_loop(user_text=user_text, reply_text=reply_text, response_mode=response_mode, task_anchor=anchor)
    pending_step = _normalize(anchor.get('pending_step') or anchor.get('next_expected_step')) or None
    resolved_items: list[str] = []
    if note and response_mode in {'analysis', 'task', 'debug_explain', 'system_explain', 'factual_explain'}:
        resolved_items.append(note[:48])
    scope = _mode_scope(response_mode)
    return {
        'topic': topic,
        'topic_key': _normalize_topic_key(topic),
        'topic_class': 'technical' if response_mode in {'analysis', 'task', 'debug_explain', 'system_explain'} else 'general',
        'scope': scope,
        'response_mode': response_mode,
        'user_goal': user_goal,
        'open_loop': open_loop,
        'pending_step': pending_step,
        'entities': [str(x) for x in (entities or []) if str(x).strip()][:6],
        'note': note,
        'resolved_items': resolved_items[:6],
        'priority': _priority_for_mode(response_mode),
        'ttl': _ttl_for_mode(response_mode),
        'updated_turn': int(turn_index),
    }


def _score_note(
    note: dict[str, Any],
    *,
    recency_index: int,
    total_count: int,
    response_mode: str | None,
    focus_values: list[str],
) -> tuple[float, bool]:
    priority = float(note.get('priority') or 0.0)
    note_scope = _note_scope(note)
    target_scope = _mode_scope(response_mode)
    note_topic = _normalize(note.get('topic_key') or note.get('topic'))
    topic_bonus = 0.0
    if focus_values and note_topic:
        topic_bonus = max(_topic_overlap(note_topic, focus) for focus in focus_values)
    topical = topic_bonus >= 0.5

    penalty = 0.0
    if target_scope == 'task' and note_scope == 'social' and not topical:
        penalty = 4.0
    elif target_scope == 'social' and note_scope == 'task' and not topical:
        penalty = 4.0
    elif target_scope != 'neutral' and note_scope == 'neutral':
        penalty = 0.5

    recency_bonus = max(0.0, (recency_index + 1) / max(1, total_count))
    score = priority * 3.0 + topic_bonus * 4.0 + recency_bonus - penalty
    return score, penalty >= 4.0


def render_session_notes_block(
    notes: list[dict[str, Any]] | None,
    *,
    limit: int = 3,
    max_chars: int = 420,
    current_turn: int | None = None,
    response_mode: str | None = None,
    current_topic: str | None = None,
    active_topic: dict[str, Any] | None = None,
) -> tuple[str, int]:
    rows: list[str] = []
    total = 0
    count = 0
    filtered: list[dict[str, Any]] = []
    for item in list(notes or []):
        if not isinstance(item, dict):
            continue
        try:
            updated_turn = int(item.get('updated_turn') or 0)
            ttl = int(item.get('ttl') or 0)
        except (TypeError, ValueError):
            updated_turn = 0
            ttl = 0
        if current_turn is not None and ttl > 0 and (current_turn - updated_turn) > ttl:
            continue
        filtered.append(item)

    focus_values = [
        value
        for value in [
            _normalize(current_topic),
            _normalize((active_topic or {}).get('label')),
        ]
        if value
    ]

    ranked: list[tuple[float, int, dict[str, Any]]] = []
    fallback: list[tuple[float, int, dict[str, Any]]] = []
    total_count = len(filtered)
    for idx, item in enumerate(filtered):
        score, suppressed = _score_note(
            item,
            recency_index=idx,
            total_count=total_count,
            response_mode=response_mode,
            focus_values=focus_values,
        )
        scored = (score, idx, item)
        fallback.append(scored)
        if suppressed:
            continue
        ranked.append(scored)

    ranked.sort(key=lambda row: (row[0], row[1]), reverse=True)
    chosen = [item for _, _, item in ranked[: max(1, limit)]]
    if not chosen:
        fallback.sort(key=lambda row: (row[0], row[1]), reverse=True)
        chosen = [item for _, _, item in fallback[: max(1, limit)]]

    for item in chosen:
        topic = _normalize(item.get('topic'))
        goal = _normalize(item.get('user_goal'))
        open_loop = _normalize(item.get('open_loop'))
        pending_step = _normalize(item.get('pending_step'))
        note = _normalize(item.get('note'))
        parts = []
        if topic:
            parts.append(f"topic={topic}")
        if goal:
            parts.append(f"goal={goal}")
        if pending_step:
            parts.append(f"pending={pending_step}")
        if open_loop:
            parts.append(f"open_loop={open_loop}")
        elif note:
            parts.append(f"note={note}")
        line = ' | '.join(parts).strip()
        if not line:
            continue
        block = f"- {line}"
        if total + len(block) > max_chars:
            break
        rows.append(block)
        total += len(block)
        count += 1
    return ('\n'.join(rows), count) if rows else ('', 0)
