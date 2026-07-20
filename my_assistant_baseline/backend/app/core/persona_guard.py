from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, asdict
from typing import Any

from backend.app.persona.baseline_registry import PersonaBaselineRegistry, PersonaBaseline


@dataclass
class PersonaGuardReport:
    persona_id: str
    baseline_version: str | None
    ok: bool
    severity: str
    score: int
    flags: list[str]
    intent: str
    action: str = "allow"

    def to_public_dict(self) -> dict[str, Any]:
        return asdict(self)


class PersonaGuard:
    USER_STATE_SPECULATION_PATTERNS = [
        r'你是不是.*累', r'你是不是.*不舒服', r'你是不是.*心情不好', r'你是不是.*在暗示',
    ]
    TASK_SELF_DOWNGRADE_PATTERNS = [
        r'我可没那么专业', r'我不太专业', r'我不懂这个', r'我不太懂',
    ]
    TASK_PREFACE_PATTERNS = [
        r'^啊[……\.，, ]*你说认真的', r'^哼[，, ]*', r'^不过[，, ]*你要是真的认真',
    ]

    def __init__(self, baseline_registry: PersonaBaselineRegistry) -> None:
        self.baseline_registry = baseline_registry

    def evaluate(
        self,
        *,
        persona_id: str,
        user_text: str,
        reply_text: str,
        response_mode: str = 'chat',
        persona_scope: str = 'full_social',
    ) -> PersonaGuardReport:
        baseline = self.baseline_registry.get_baseline(persona_id)
        intent = self._infer_turn_intent(user_text)
        normalized_reply = self._normalize(reply_text)
        flags: list[str] = []
        score = 0

        if not normalized_reply:
            flags.append('empty_reply')
            score += 5

        if self._looks_meta_reply(normalized_reply, baseline):
            flags.append('meta_reply')
            score += 5

        if any(re.search(pattern, normalized_reply) for pattern in self.USER_STATE_SPECULATION_PATTERNS):
            flags.append('unsupported_user_state_inference')
            score += 4

        if persona_scope == 'task_wrap_only' or response_mode in {'analysis', 'task', 'repair', 'debug_explain', 'system_explain', 'reply_clarification', 'user_correction'}:
            if any(re.search(pattern, normalized_reply) for pattern in self.TASK_SELF_DOWNGRADE_PATTERNS):
                flags.append('task_self_downgrade')
                score += 4
            if any(re.search(pattern, normalized_reply) for pattern in self.TASK_PREFACE_PATTERNS):
                flags.append('persona_preface_in_task_mode')
                score += 3
            if normalized_reply.startswith('是不是在想我') or '想我啊' in normalized_reply:
                flags.append('relationship_bait_in_task_mode')
                score += 3

        if baseline is not None:
            if normalized_reply in {self._normalize(item) for item in baseline.generic_fallbacks} and intent not in {'greeting', 'empty'}:
                flags.append('generic_fallback')
                score += 4

            expected_tokens = baseline.intent_expectations.get(intent) or []
            if expected_tokens and not any(token in normalized_reply for token in map(self._normalize, expected_tokens)):
                if intent in {'status_check', 'meta_feedback', 'emotional'}:
                    flags.append('intent_mismatch')
                    score += 2

        compact_reply = re.sub(r'\s+', '', normalized_reply)
        if intent in {'status_check', 'meta_feedback', 'emotional', 'general'} and len(compact_reply) <= 4:
            flags.append('too_short_for_intent')
            score += 3

        severity = self._severity_from_score(score)
        action = 'replace' if severity in {'high', 'critical'} else 'allow'
        return PersonaGuardReport(
            persona_id=persona_id,
            baseline_version=baseline.baseline_version if baseline is not None else None,
            ok=severity in {'none', 'low', 'medium'},
            severity=severity,
            score=score,
            flags=flags,
            intent=intent,
            action=action,
        )

    @staticmethod
    def _normalize(text: str) -> str:
        return ' '.join(unicodedata.normalize('NFKC', text or '').strip().lower().split())

    def _looks_meta_reply(self, normalized_reply: str, baseline: PersonaBaseline | None) -> bool:
        patterns = [
            r'^首先[，,]',
            r'^用户说',
            r'^最近会话',
            r'根据角色设定',
            r'内部参考',
            r'提示词',
            r'思考过程',
        ]
        if baseline is not None:
            patterns.extend(baseline.avoid_patterns)
        return any(re.search(pattern, normalized_reply) for pattern in patterns)

    @staticmethod
    def _severity_from_score(score: int) -> str:
        if score >= 6:
            return 'critical'
        if score >= 4:
            return 'high'
        if score >= 2:
            return 'medium'
        if score >= 1:
            return 'low'
        return 'none'

    @staticmethod
    def _infer_turn_intent(text: str) -> str:
        normalized = unicodedata.normalize('NFKC', text or '').strip().lower()
        compact = re.sub(r'\s+', '', normalized)
        if not compact:
            return 'empty'
        if compact in {'你好', '你好啊', '你好呀', '在吗', '还在吗', '早', '晚上好'}:
            return 'greeting'
        if any(token in normalized for token in ['你怎么样了', '你还好吗', '你没事吧', '你还在吗', '你是不是出问题了']):
            return 'status_check'
        if any(token in normalized for token in ['刚才怎么', '怪怪的', '模板', '不对劲', '别扭', '出问题']):
            return 'meta_feedback'
        if any(token in normalized for token in ['烦', '难受', '累', '委屈', '焦虑', '想哭', '陪我聊', '聊聊', '说说']):
            return 'emotional'
        if len(compact) <= 10:
            return 'short'
        return 'general'
