from __future__ import annotations

from dataclasses import dataclass
from typing import Any


STRICT_MODES = {
    'analysis',
    'task',
    'repair',
    'debug_explain',
    'system_explain',
    'reply_clarification',
    'user_correction',
}
SOCIAL_MODES = {'social_ack', 'phatic_short_reply', 'social_boundary_feedback'}


@dataclass
class StyleDecision:
    style_mode: str = 'strict'
    intensity: float = 0.0
    allow_playful_sentence: bool = False
    allow_second_person_reflection: bool = False
    max_visible_playful_sentences: int = 0
    reason: str = 'default_strict'

    def to_dict(self) -> dict[str, Any]:
        return {
            'style_mode': self.style_mode,
            'intensity': round(max(0.0, min(1.0, self.intensity)), 2),
            'allow_playful_sentence': bool(self.allow_playful_sentence),
            'allow_second_person_reflection': bool(self.allow_second_person_reflection),
            'max_visible_playful_sentences': int(max(0, self.max_visible_playful_sentences)),
            'reason': self.reason,
        }


class StyleController:
    """Automatic style gating for persona flavor.

    The controller does not decide content correctness. It only decides how much
    persona flavor is allowed to surface on the current turn.
    """

    def decide(
        self,
        *,
        persona_profile: Any,
        response_mode: str,
        user_text: str,
        session_state: Any | None,
        input_mode: str = 'text',
        prefer_low_latency: bool = True,
    ) -> StyleDecision:
        behavior = getattr(persona_profile, 'style_behavior', None)
        defiance_base = float(getattr(behavior, 'defiance_base', 0.12) or 0.12)
        cooldown_turns = int(getattr(behavior, 'playful_cooldown_turns', 5) or 5)
        max_playful_visible = int(getattr(behavior, 'max_playful_visible_sentences', 1) or 1)
        allow_reflection = bool(getattr(behavior, 'allow_second_person_emotion_reflection', False))

        style_state = {}
        if session_state is not None:
            style_state = dict(getattr(session_state, 'style_state', {}) or {})
        last_playful_turn = int(style_state.get('last_playful_turn') or -999)
        recent_user_repair_count = int(style_state.get('recent_user_repair_count') or 0)
        recent_low_confidence_count = int(style_state.get('recent_low_confidence_count') or 0)
        turn_count = int(getattr(session_state, 'turn_count', 0) or 0)
        turns_since_playful = turn_count - last_playful_turn
        cooldown_open = turns_since_playful >= cooldown_turns
        text = (user_text or '').strip()
        compact = text.replace(' ', '')

        low_stability = False
        if session_state is not None:
            low_stability = bool(
                getattr(session_state, 'last_turn_needs_confirmation', False)
                or getattr(session_state, 'last_turn_was_low_confidence', False)
            )

        if response_mode in STRICT_MODES:
            return StyleDecision(
                style_mode='strict',
                intensity=min(0.08, defiance_base * 0.25),
                allow_playful_sentence=False,
                allow_second_person_reflection=False,
                max_visible_playful_sentences=0,
                reason='strict_mode_task_or_correction',
            )

        if low_stability or recent_low_confidence_count > 0:
            return StyleDecision(
                style_mode='strict',
                intensity=min(0.06, defiance_base * 0.2),
                allow_playful_sentence=False,
                allow_second_person_reflection=False,
                max_visible_playful_sentences=0,
                reason='strict_due_to_low_stability',
            )

        if recent_user_repair_count > 0:
            return StyleDecision(
                style_mode='strict',
                intensity=min(0.07, defiance_base * 0.22),
                allow_playful_sentence=False,
                allow_second_person_reflection=False,
                max_visible_playful_sentences=0,
                reason='strict_due_to_recent_user_repair',
            )

        if response_mode == 'social_boundary_feedback':
            return StyleDecision(
                style_mode='soft',
                intensity=min(0.16, defiance_base * 0.35),
                allow_playful_sentence=False,
                allow_second_person_reflection=False,
                max_visible_playful_sentences=0,
                reason='soft_boundary_repair',
            )

        positive_social = response_mode == 'social_ack' or compact in {'谢谢', '谢了', '你真好', '你好乖'}
        teasing_safe = any(token in compact for token in ['哼', '还挺', '你真会', '你还挺会']) or positive_social
        voice_like = input_mode in {'voice', 'audio'}

        if response_mode in SOCIAL_MODES or response_mode == 'chat':
            if defiance_base >= 0.28 and cooldown_open and (positive_social or teasing_safe or not prefer_low_latency):
                return StyleDecision(
                    style_mode='playful',
                    intensity=min(0.42, max(0.22, defiance_base * 0.95)),
                    allow_playful_sentence=True,
                    allow_second_person_reflection=allow_reflection,
                    max_visible_playful_sentences=max_playful_visible,
                    reason='persona_playful_window_open',
                )
            return StyleDecision(
                style_mode='soft',
                intensity=min(0.24, max(0.08, defiance_base * (0.65 if voice_like else 0.55))),
                allow_playful_sentence=defiance_base >= 0.18 and cooldown_open and response_mode != 'phatic_short_reply',
                allow_second_person_reflection=False,
                max_visible_playful_sentences=1 if defiance_base >= 0.18 and cooldown_open and response_mode != 'phatic_short_reply' else 0,
                reason='soft_social_or_chat_mode',
            )

        return StyleDecision(
            style_mode='strict',
            intensity=min(0.08, defiance_base * 0.25),
            allow_playful_sentence=False,
            allow_second_person_reflection=False,
            max_visible_playful_sentences=0,
            reason='default_fallback_strict',
        )
