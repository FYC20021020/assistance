from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Sequence


def _canonical(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "")
    normalized = re.sub(r"[\s\u3000]+", "", normalized)
    normalized = re.sub(r"[，,。！？!?；;：:\-—~～…]{1,}$", "", normalized)
    return normalized.strip().lower()


def _split_sentences(text: str) -> list[str]:
    compact = " ".join((text or "").split()).strip()
    if not compact:
        return []
    parts = re.findall(r"[^。！？!?]+[。！？!?]?", compact)
    return [part.strip() for part in parts if part.strip()]


def _join_sentences(parts: Sequence[str]) -> str:
    return "".join(part.strip() for part in parts if part and part.strip()).strip()


def _dedupe_adjacent_sentences(parts: Sequence[str]) -> list[str]:
    result: list[str] = []
    for part in parts:
        current = part.strip()
        if not current:
            continue
        if result:
            prev = result[-1]
            prev_key = _canonical(prev)
            cur_key = _canonical(current)
            if prev_key == cur_key:
                continue
            if prev_key and cur_key and SequenceMatcher(None, prev_key, cur_key).ratio() >= 0.92:
                continue
        result.append(current)
    return result


def _sentence_bucket(text: str) -> str | None:
    normalized = _canonical(text)
    if not normalized:
        return None
    table: list[tuple[str, list[str]]] = [
        ("repair_invite", ["我改", "重新来", "重新回答", "好好接", "接着说", "继续说", "你往下说", "你继续", "说吧", "别管刚才", "我听着"]),
        ("care", ["在意你感受", "在意你", "放在心上", "不是在敷衍", "记着"]),
        ("presence", ["我在", "我没走", "我还在", "我听着呢", "我在这儿"]),
        ("support", ["慢慢说", "别急", "一句一句来", "最想说", "慢点说"]),
        ("greeting", ["你好啊", "你好呀", "你好", "在呢"]),
    ]
    for bucket, tokens in table:
        if any(token in normalized for token in tokens):
            return bucket
    return None


def _pick_first_unused(options: Sequence[str], recent_texts: Sequence[str]) -> str:
    recent_keys = {_canonical(text) for text in recent_texts if _canonical(text)}
    for option in options:
        if _canonical(option) not in recent_keys:
            return option
    return options[0] if options else ""


def _bucket_options(persona_id: str, bucket: str, *, user_text: str) -> list[str]:
    pid = (persona_id or "").strip().lower()
    if pid != "companion_main":
        fallback = {
            "repair_invite": ["你继续说，我重新接。", "刚才那句偏了，现在继续。"],
            "care": ["我会把你的感受放在心上。", "我不是在敷衍你。"],
            "presence": ["我在。", "我听着。"],
            "support": ["慢慢说。", "别急，你慢慢来。"],
            "greeting": ["你好。", "我在，你说。"],
        }
        return fallback.get(bucket, [])

    if bucket == "repair_invite":
        return [
            "你接着说，我这次不跑偏。",
            "行了，别管刚才那下，你往下说。",
            "你继续，我认真接着。",
            "说吧，我听着。",
        ]
    if bucket == "care":
        return [
            "我当然会在意。",
            "你的感受我会放在心上。",
            "我又不是在敷衍你。",
            "这种事我会记着。",
        ]
    if bucket == "presence":
        return [
            "我在。",
            "我没走。",
            "行，我在这儿。",
            "我听着呢。",
        ]
    if bucket == "support":
        return [
            "慢慢说。",
            "别急，一句一句来。",
            "你先说最想说的。",
            "不着急，你慢点说。",
        ]
    if bucket == "greeting":
        user_key = _canonical(user_text)
        if "在吗" in user_key:
            return ["在呢。", "我在，你说。", "嗯，我在这儿。"]
        return [
            "嗯，听到了。你好啊。",
            "在呢。你说。",
            "嗯，我在，怎么了？",
            "你好，我听着。",
        ]
    return []


def _looks_too_similar(current_text: str, recent_texts: Sequence[str]) -> bool:
    current_key = _canonical(current_text)
    if not current_key:
        return False
    for recent in recent_texts:
        recent_key = _canonical(recent)
        if not recent_key:
            continue
        if current_key == recent_key:
            return True
        if SequenceMatcher(None, current_key, recent_key).ratio() >= 0.84:
            return True
    return False


def diversify_reply_text(
    *,
    persona_id: str,
    user_text: str,
    reply_text: str,
    recent_assistant_texts: Sequence[str] | None = None,
) -> str:
    recent_texts = [text for text in (recent_assistant_texts or []) if (text or "").strip()]
    parts = _dedupe_adjacent_sentences(_split_sentences(reply_text))
    if not parts:
        return (reply_text or "").strip()

    varied_parts = list(parts)
    last_sentence = varied_parts[-1]
    last_bucket = _sentence_bucket(last_sentence)
    recent_last_sentences = []
    recent_buckets = []
    for text in recent_texts:
        recent_parts = _split_sentences(text)
        if not recent_parts:
            continue
        tail = recent_parts[-1]
        recent_last_sentences.append(tail)
        bucket = _sentence_bucket(tail)
        if bucket:
            recent_buckets.append(bucket)

    should_rotate_tail = bool(last_bucket and last_bucket in recent_buckets)
    if not should_rotate_tail and _looks_too_similar(_join_sentences(varied_parts), recent_texts):
        should_rotate_tail = bool(last_bucket)

    if should_rotate_tail and last_bucket:
        options = _bucket_options(persona_id, last_bucket, user_text=user_text)
        replacement = _pick_first_unused(options, recent_texts + recent_last_sentences)
        if replacement:
            varied_parts[-1] = replacement

    return _join_sentences(_dedupe_adjacent_sentences(varied_parts))
