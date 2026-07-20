from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import re
import unicodedata

import yaml


@dataclass
class VoiceIngressConfig:
    auto_vad_enabled: bool = True
    speech_start_threshold: float = 0.035
    speech_end_silence_ms: int = 850
    min_speech_ms: int = 320
    wake_word_enabled: bool = True
    wake_words: tuple[str, ...] = ()
    wake_aliases: dict[str, tuple[str, ...]] = field(default_factory=dict)
    owner_phrase_enabled: bool = False
    owner_phrases: tuple[str, ...] = ()
    speaker_verification_enabled: bool = False
    note: str | None = None


@dataclass
class VoiceGateDecision:
    should_auto_respond: bool
    normalized_text: str
    gate_reason: str = "allow"
    matched_wake_word: str | None = None
    matched_owner_phrase: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def as_payload(self) -> dict[str, Any]:
        return {
            "should_auto_respond": self.should_auto_respond,
            "gate_reason": self.gate_reason,
            "matched_wake_word": self.matched_wake_word,
            "matched_owner_phrase": self.matched_owner_phrase,
            "normalized_text": self.normalized_text,
            **(self.metadata or {}),
        }


class VoiceIngressPolicy:
    """
    3.9.1-pre1：通用唤醒词机制基线。

    这一版保留现有的近似匹配和活跃会话软放行，
    但把“某个固定唤醒词的近音表”从代码里拿掉，改成配置驱动：
    - 请求里仍然可以传单个 wake_word 作为当前主唤醒词；
    - runtime/configs/voice_ingress.yaml 里的 wake_aliases 提供该词的近音/误识别候选；
    - 以后更换唤醒词时，只改配置，不改代码。
    """

    def __init__(self, config: VoiceIngressConfig | None = None) -> None:
        self.config = config or VoiceIngressConfig()

    @classmethod
    def from_yaml(cls, path: str | Path) -> "VoiceIngressPolicy":
        cfg_path = Path(path)
        if not cfg_path.exists():
            return cls()
        raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        vi_cfg = raw.get("voice_ingress") or raw
        wake_words = tuple(str(x).strip() for x in (vi_cfg.get("wake_words") or []) if str(x).strip())
        raw_aliases = vi_cfg.get("wake_aliases") or {}
        wake_aliases: dict[str, tuple[str, ...]] = {}
        if isinstance(raw_aliases, dict):
            for canonical, aliases in raw_aliases.items():
                key = str(canonical).strip()
                if not key:
                    continue
                if isinstance(aliases, (list, tuple)):
                    vals = tuple(str(x).strip() for x in aliases if str(x).strip())
                else:
                    vals = tuple()
                wake_aliases[key] = vals
        owner_phrases = tuple(str(x).strip() for x in (vi_cfg.get("owner_phrases") or []) if str(x).strip())
        return cls(
            VoiceIngressConfig(
                auto_vad_enabled=bool(vi_cfg.get("auto_vad_enabled", True)),
                speech_start_threshold=float(vi_cfg.get("speech_start_threshold", 0.035)),
                speech_end_silence_ms=int(vi_cfg.get("speech_end_silence_ms", 850)),
                min_speech_ms=int(vi_cfg.get("min_speech_ms", 320)),
                wake_word_enabled=bool(vi_cfg.get("wake_word_enabled", True)),
                wake_words=wake_words,
                wake_aliases=wake_aliases,
                owner_phrase_enabled=bool(vi_cfg.get("owner_phrase_enabled", False)),
                owner_phrases=owner_phrases,
                speaker_verification_enabled=bool(vi_cfg.get("speaker_verification_enabled", False)),
                note=vi_cfg.get("note"),
            )
        )

    def runtime_status(self) -> dict[str, Any]:
        return {
            "auto_vad_enabled": self.config.auto_vad_enabled,
            "speech_start_threshold": self.config.speech_start_threshold,
            "speech_end_silence_ms": self.config.speech_end_silence_ms,
            "min_speech_ms": self.config.min_speech_ms,
            "wake_word_enabled": self.config.wake_word_enabled,
            "wake_words": list(self.config.wake_words),
            "wake_aliases": {k: list(v) for k, v in self.config.wake_aliases.items()},
            "owner_phrase_enabled": self.config.owner_phrase_enabled,
            "owner_phrases": list(self.config.owner_phrases),
            "speaker_verification_enabled": self.config.speaker_verification_enabled,
            "note": self.config.note,
        }

    def evaluate_text(
        self,
        text: str,
        *,
        requested_auto_respond: bool,
        wake_word_override: str | None = None,
        owner_phrase_override: str | None = None,
        require_owner_phrase: bool = False,
        session_is_active: bool = False,
        stt_confidence: float | None = None,
        interaction_mode: str = "ambient",
    ) -> VoiceGateDecision:
        raw = (text or "").strip()
        if not raw:
            return VoiceGateDecision(False, "", gate_reason="empty_text")

        normalized = raw
        matched_wake_word = None
        matched_owner_phrase = None

        wake_words = self._resolve_wake_words(wake_word_override)
        owner_phrases = tuple([owner_phrase_override.strip()] if owner_phrase_override and owner_phrase_override.strip() else [])

        if self.config.wake_word_enabled and wake_words:
            matched_wake_word = self._first_match(normalized, wake_words)
            if matched_wake_word:
                normalized = self._trim_trigger(normalized, matched_wake_word)

        if (self.config.owner_phrase_enabled or require_owner_phrase) and owner_phrases:
            matched_owner_phrase = self._first_match(normalized, owner_phrases, fuzzy=False)
            if matched_owner_phrase:
                normalized = self._trim_trigger(normalized, matched_owner_phrase)

        if not requested_auto_respond:
            return VoiceGateDecision(
                False,
                normalized,
                gate_reason="manual_commit_only",
                matched_wake_word=matched_wake_word,
                matched_owner_phrase=matched_owner_phrase,
            )

        if interaction_mode == "manual_commit" and requested_auto_respond and self._looks_like_real_utterance(normalized, stt_confidence=stt_confidence):
            if require_owner_phrase and owner_phrases and matched_owner_phrase is None:
                return VoiceGateDecision(
                    False,
                    normalized,
                    gate_reason="missing_owner_phrase",
                    matched_wake_word=matched_wake_word,
                    matched_owner_phrase=None,
                    metadata={"speaker_verification_pending": self.config.speaker_verification_enabled},
                )
            return VoiceGateDecision(
                True,
                normalized,
                gate_reason="manual_commit_direct",
                matched_wake_word=matched_wake_word,
                matched_owner_phrase=matched_owner_phrase,
                metadata={
                    "speaker_verification_pending": self.config.speaker_verification_enabled,
                    "soft_allow": True,
                    "soft_allow_reason": "manual_commit_direct",
                },
            )

        if self.config.wake_word_enabled and wake_words and matched_wake_word is None:
            if session_is_active and self._looks_like_real_utterance(normalized, stt_confidence=stt_confidence):
                return VoiceGateDecision(
                    True,
                    normalized,
                    gate_reason="active_session_soft_allow",
                    matched_wake_word=None,
                    matched_owner_phrase=matched_owner_phrase,
                    metadata={
                        "speaker_verification_pending": self.config.speaker_verification_enabled,
                        "soft_allow": True,
                        "soft_allow_reason": "active_session_missing_wake_word",
                    },
                )
            return VoiceGateDecision(
                False,
                normalized,
                gate_reason="missing_wake_word",
                matched_wake_word=None,
                matched_owner_phrase=matched_owner_phrase,
                metadata={"speaker_verification_pending": self.config.speaker_verification_enabled},
            )

        if require_owner_phrase and owner_phrases and matched_owner_phrase is None:
            return VoiceGateDecision(
                False,
                normalized,
                gate_reason="missing_owner_phrase",
                matched_wake_word=matched_wake_word,
                matched_owner_phrase=None,
                metadata={"speaker_verification_pending": self.config.speaker_verification_enabled},
            )

        return VoiceGateDecision(
            True,
            normalized,
            gate_reason="allow",
            matched_wake_word=matched_wake_word,
            matched_owner_phrase=matched_owner_phrase,
            metadata={"speaker_verification_pending": self.config.speaker_verification_enabled},
        )

    def _resolve_wake_words(self, wake_word_override: str | None) -> tuple[str, ...]:
        if wake_word_override and wake_word_override.strip():
            return (wake_word_override.strip(),)
        return self.config.wake_words

    def _aliases_for(self, canonical: str) -> tuple[str, ...]:
        return tuple(self.config.wake_aliases.get(canonical, ()))

    def _expand_choices(self, choices: tuple[str, ...]) -> list[tuple[str, str]]:
        expanded: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for choice in choices:
            canonical = (choice or "").strip()
            if not canonical:
                continue
            variants = (canonical,) + self._aliases_for(canonical)
            for variant in variants:
                key = (canonical, variant)
                if key in seen:
                    continue
                seen.add(key)
                expanded.append(key)
        return expanded

    def _first_match(self, text: str, choices: tuple[str, ...], *, fuzzy: bool = True) -> str | None:
        compact = self._compact(text)
        for canonical, variant in self._expand_choices(choices):
            candidate = self._compact(variant)
            if not candidate:
                continue
            if compact.startswith(candidate):
                return canonical
            if candidate in compact[: max(len(candidate) + 3, 6)]:
                return canonical
            if fuzzy and self._fuzzy_prefix_match(compact, candidate):
                return canonical
        return None

    @staticmethod
    def _trim_trigger(text: str, trigger: str) -> str:
        compact = text.strip()
        if compact.startswith(trigger):
            compact = compact[len(trigger):].lstrip(" ，,。.!！？?:：")
        else:
            trigger_compact = VoiceIngressPolicy._compact(trigger)
            normalized = unicodedata.normalize("NFKC", compact)
            normalized_compact = VoiceIngressPolicy._compact(normalized)
            if normalized_compact.startswith(trigger_compact):
                for idx, ch in enumerate(normalized):
                    if VoiceIngressPolicy._compact(normalized[: idx + 1]) == trigger_compact:
                        compact = normalized[idx + 1 :].lstrip(" ，,。.!！？?:：")
                        break
        return compact.strip() or text.strip()

    @staticmethod
    def _compact(text: str) -> str:
        normalized = unicodedata.normalize("NFKC", text or "")
        return re.sub(r"[\s\u3000，,。.!！？?:：;；\-—_]+", "", normalized)

    @classmethod
    def _fuzzy_prefix_match(cls, compact_text: str, candidate: str) -> bool:
        if not compact_text or not candidate:
            return False
        window = compact_text[: max(len(candidate) + 2, 5)]
        min_len = max(1, len(candidate) - 1)
        max_len = min(len(window), len(candidate) + 1)
        threshold = 1 if len(candidate) <= 3 else 2
        for length in range(min_len, max_len + 1):
            segment = window[:length]
            if cls._levenshtein(segment, candidate) <= threshold:
                return True
        return False

    @staticmethod
    def _levenshtein(a: str, b: str) -> int:
        if a == b:
            return 0
        if not a:
            return len(b)
        if not b:
            return len(a)
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, start=1):
            curr = [i]
            for j, cb in enumerate(b, start=1):
                cost = 0 if ca == cb else 1
                curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost))
            prev = curr
        return prev[-1]

    @classmethod
    def _looks_like_real_utterance(cls, text: str, *, stt_confidence: float | None) -> bool:
        compact = cls._compact(text)
        if len(compact) < 4:
            return False
        if stt_confidence is not None and stt_confidence < 0.45:
            return False
        return True
