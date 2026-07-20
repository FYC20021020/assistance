from __future__ import annotations

import time
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any, Mapping, Sequence

from backend.app.audio.stt_adapter import STTResult


@dataclass(frozen=True)
class ConfirmationDecision:
    confirmation_mode: str
    needs_confirmation: bool
    repeat_consensus_hit: bool = False
    repeat_consensus_count: int = 0
    soft_confirmation_hint: str | None = None


def _normalize_text(text: str | None) -> str:
    return " ".join((text or "").split()).strip()


def _compact_text(text: str | None) -> str:
    return _normalize_text(text).replace(" ", "")


def confidence_band_for_result(
    result: STTResult,
    *,
    low_threshold: float = 0.55,
    medium_threshold: float = 0.75,
) -> str:
    band = str((result.metadata or {}).get("confidence_band") or "").strip()
    if band:
        return band
    conf = result.confidence
    if conf is None:
        return "unknown"
    if conf < low_threshold:
        return "low"
    if conf < medium_threshold:
        return "medium"
    return "high"


def text_anomaly_score(text: str | None) -> int:
    normalized = _normalize_text(text)
    if not normalized:
        return 3
    score = 0
    if "请不吝点赞" in normalized or ("订阅" in normalized and "转发" in normalized):
        score += 3
    if normalized.count("转发") >= 2:
        score += 2
    if any(token in normalized for token in ["一巴不说了", "提醒此人", "怎么就出来了"]):
        score += 3
    if len(normalized) <= 4:
        score += 1
    return score


def is_low_risk_social_text(text: str | None) -> bool:
    compact = _compact_text(text)
    low_risk = {
        '你真的很棒', '你真棒', '真棒', '很棒', '好棒', '真厉害', '厉害', '不错', '挺好', '真好',
        '可以可以', '可以', '看起来不错', '听起来不错', '还不错', '真赞', '很赞', '棒',
        '嗯', '嗯嗯', '哦', '好', '好的', '行', '行吧', '在', '收到', '知道了', '知道啦', '好哦',
        '没什么事不用在意', '没什么事儿不用在意', '不用在意', '没事没事', '没事', '没什么事',
        '好好知道啦', '好好知道了', '好好好知道了', '真的很棒',
    }
    if compact in {item.replace(' ', '') for item in low_risk}:
        return True
    if len(compact) <= 12 and any(token in compact for token in ['真棒', '很棒', '不错', '真赞', '厉害', '真好', '知道', '不用在意', '没事']):
        return True
    if compact.startswith('好好') and ('知道' in compact or '很棒' in compact):
        return True
    return False


def _text_similarity(left: str | None, right: str | None) -> float:
    a = _compact_text(left)
    b = _compact_text(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def _recent_text(sample: Mapping[str, Any]) -> str:
    return str(sample.get('normalized_text') or sample.get('raw_text') or '').strip()


def repeat_consensus_summary(
    text: str | None,
    recent_samples: Sequence[Mapping[str, Any]] | None,
    *,
    within_seconds: float = 10.0,
    now_ts: float | None = None,
) -> tuple[bool, int, str | None]:
    if not recent_samples:
        return False, 0, None
    now_value = time.time() if now_ts is None else now_ts
    matches: list[str] = []
    for sample in recent_samples:
        timestamp = sample.get('timestamp')
        try:
            sample_ts = float(timestamp) if timestamp is not None else None
        except (TypeError, ValueError):
            sample_ts = None
        if sample_ts is not None and now_value - sample_ts > within_seconds:
            continue
        sample_text = _recent_text(sample)
        if not sample_text:
            continue
        similarity = _text_similarity(text, sample_text)
        if similarity >= 0.78:
            matches.append(sample_text)
    if not matches:
        return False, 0, None
    hint = matches[-1]
    return True, len(matches), hint


def looks_like_anchor_topic_mismatch(text: str, anchor_topic: str | None) -> bool:
    normalized = _normalize_text(text)
    anchor = _normalize_text(anchor_topic or '')
    if not normalized or not anchor:
        return False
    if anchor in normalized:
        return False
    if anchor == '鲸鱼' and any(token in normalized for token in ['鲜鱼', '模样', '宠物养', '当宠物养']):
        return True
    if any(token in normalized for token in ['怎么做', '方案', '怎么养', '可行']) and anchor not in normalized:
        return True
    return False


def determine_confirmation_decision(
    result: STTResult,
    *,
    low_threshold: float = 0.55,
    medium_threshold: float = 0.75,
    recent_samples: Sequence[Mapping[str, Any]] | None = None,
    now_ts: float | None = None,
    anchor_topic: str | None = None,
) -> ConfirmationDecision:
    band = confidence_band_for_result(result, low_threshold=low_threshold, medium_threshold=medium_threshold)
    conf = result.confidence
    anomaly = text_anomaly_score(result.text)
    low_risk_social = is_low_risk_social_text(result.text)
    repeat_hit, repeat_count, repeat_hint = repeat_consensus_summary(result.text, recent_samples, now_ts=now_ts)
    metadata = result.metadata or {}

    if band in {"low", "unknown"}:
        if low_risk_social and conf is not None and conf >= 0.50 and anomaly == 0:
            return ConfirmationDecision("pass", False, repeat_hit, repeat_count, repeat_hint)
        if repeat_hit and low_risk_social and repeat_count >= 2 and conf is not None and conf >= 0.45 and anomaly <= 1:
            return ConfirmationDecision("pass", False, True, repeat_count, repeat_hint)
        if repeat_hit and low_risk_social and conf is not None and conf >= 0.45 and anomaly <= 1:
            return ConfirmationDecision("soft_confirm", True, True, repeat_count, repeat_hint)
        return ConfirmationDecision("hard_confirm", True, repeat_hit, repeat_count, repeat_hint)

    if conf is not None and conf < 0.62:
        if low_risk_social and anomaly == 0:
            return ConfirmationDecision("pass", False, repeat_hit, repeat_count, repeat_hint)
        if repeat_hit and low_risk_social and conf >= 0.50 and anomaly <= 1:
            return ConfirmationDecision("soft_confirm", True, True, repeat_count, repeat_hint)
        return ConfirmationDecision("hard_confirm", True, repeat_hit, repeat_count, repeat_hint)

    if band == "medium" and anomaly >= 2:
        return ConfirmationDecision("hard_confirm", True, repeat_hit, repeat_count, repeat_hint)

    if band == 'medium' and looks_like_anchor_topic_mismatch(result.text, anchor_topic):
        if conf is not None and conf < 0.78:
            return ConfirmationDecision('soft_confirm', True, repeat_hit, repeat_count, repeat_hint)

    if metadata.get("needs_confirmation") is True:
        if low_risk_social and conf is not None and conf >= 0.50 and anomaly <= 1:
            return ConfirmationDecision("pass", False, repeat_hit, repeat_count, repeat_hint)
        if repeat_hit and conf is not None and conf >= 0.50 and anomaly <= 1:
            return ConfirmationDecision("soft_confirm", True, True, repeat_count, repeat_hint)
        return ConfirmationDecision("hard_confirm", True, repeat_hit, repeat_count, repeat_hint)

    return ConfirmationDecision("pass", False, repeat_hit, repeat_count, repeat_hint)


def needs_confirmation_for_result(
    result: STTResult,
    *,
    low_threshold: float = 0.55,
    medium_threshold: float = 0.75,
) -> bool:
    decision = determine_confirmation_decision(
        result,
        low_threshold=low_threshold,
        medium_threshold=medium_threshold,
    )
    return decision.needs_confirmation


def confirmation_reply_for(text: str, *, confidence_band: str, confirmation_mode: str = "hard_confirm") -> str:
    normalized = (text or "").strip()
    if confirmation_mode == "soft_confirm":
        if normalized:
            return f"我大概听成“{normalized}”。要是我听偏了你纠正我一下；要是差不多对，你就接着说。"
        return "我大概听到一点意思了。要是我听偏了你纠正我一下；要是差不多对，你就接着说。"
    if normalized:
        return f"我这句没听太稳，听起来像“{normalized}”。你再说一遍，或者打字确认一下。"
    return "我这句没听太稳，你再说一遍，或者直接打字告诉我。"


def looks_like_confirmation_resolution(text: str) -> str | None:
    normalized = _normalize_text(text).lower()
    if not normalized:
        return None
    if any(token in normalized for token in ["普通话", "中文口语", "口语转写", "按中文", "按普通话", "转写"]):
        return "transcription_control"
    if normalized in {"重说", "再说一遍", "重新说", "我重说", "再来一遍"}:
        return "retry"
    if normalized in {"算了", "取消", "不用了", "先别管"}:
        return "cancel"
    if normalized in {"是", "对", "没错", "就是这个", "就这句", "对的"}:
        return "confirm"
    if normalized in {"不是", "不对", "不是这句", "听错了"}:
        return "retry"
    return None


def confirmation_reply_from_action(action: str) -> str:
    mapping = {
        "transcription_control": "好，后面我会尽量按普通话中文口语给你转写。你继续说。",
        "retry": "好，你再说一遍，我这次按更稳的方式听。",
        "cancel": "好，这句我先不算。你直接说下一句就行。",
        "confirm": "好，我按这句来继续。",
    }
    return mapping.get(action, "好，你继续说。")
