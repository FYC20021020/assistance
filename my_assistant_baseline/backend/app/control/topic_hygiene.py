from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from backend.app.control.context_binding import compact_text, extract_topic_from_text, looks_generic_followup, text_relates_to_terms, topic_terms_from_anchor


_SESSION_RESET_PATTERNS = [
    '换个话题', '先不说这个', '刚才那个算了', '重新来', '重新开始', '别接着这个了', '不聊这个了',
]

_SOFT_CONTINUE_PATTERNS = [
    '你继续', '继续啊', '继续呀', '没讲完', '没讲完吧', '后面呢', '后面那个', '继续往下',
    '文件架构呢', '架构呢', '目录结构呢', '模块呢', '这个呢', '那个呢', '详细点', '具体点',
    '展开点', '说下去', '接着说', '接着讲', '然后呢', '然后',
]


@dataclass(frozen=True)
class TopicHygieneDecision:
    input_kind: str = 'other'
    topic_action: str = 'none'
    topic: str | None = None
    topic_class: str | None = None
    active_topic: str | None = None
    dormant_topics: list[str] = field(default_factory=list)
    reason: str = ''
    allows_task_carryover: bool = True
    allows_task_anchor_resume: bool = True


class TopicHygieneLayer:
    def inspect(self, *, text: str, response_mode: str, session_state: Any | None) -> TopicHygieneDecision:
        normalized = (text or '').strip()
        compact = compact_text(normalized)
        registry = self._topic_registry_from_state(session_state)
        active_slot = dict(registry.get('active') or {})
        dormant = [dict(item) for item in list(registry.get('dormant') or []) if isinstance(item, dict)]
        active_topic = str(active_slot.get('topic') or '').strip() or None
        dormant_topics = [str(item.get('topic') or '').strip() for item in dormant if str(item.get('topic') or '').strip()]
        topic_terms = topic_terms_from_anchor({'current_topic': active_topic, 'entities': list(active_slot.get('entities') or [])})
        explicit_topic = extract_topic_from_text(normalized)

        if any(pattern in compact for pattern in [compact_text(item) for item in _SESSION_RESET_PATTERNS]):
            return TopicHygieneDecision(
                input_kind='session_reset_signal',
                topic_action='reset',
                active_topic=active_topic,
                dormant_topics=dormant_topics,
                reason='explicit_session_reset_signal',
                allows_task_carryover=True,
                allows_task_anchor_resume=True,
            )

        if response_mode in {'social_ack', 'social_boundary_feedback'}:
            return TopicHygieneDecision(
                input_kind='social_feedback',
                topic_action='style_only',
                active_topic=active_topic,
                dormant_topics=dormant_topics,
                reason='social_turn_should_not_rebind_topic_but_must_not_clear_task_thread',
                allows_task_carryover=True,
                allows_task_anchor_resume=True,
            )

        if response_mode == 'phatic_short_reply':
            if self._has_structured_task_context(session_state):
                return TopicHygieneDecision(
                    input_kind='explicit_followup',
                    topic_action='continue',
                    active_topic=active_topic,
                    dormant_topics=dormant_topics,
                    reason='short_ack_in_structured_thread_prefers_continue',
                    allows_task_carryover=True,
                    allows_task_anchor_resume=True,
                )
            return TopicHygieneDecision(
                input_kind='social_feedback',
                topic_action='style_only',
                active_topic=active_topic,
                dormant_topics=dormant_topics,
                reason='phatic_without_task_context_is_style_only',
                allows_task_carryover=True,
                allows_task_anchor_resume=True,
            )

        if response_mode in {'reply_clarification', 'user_correction'}:
            return TopicHygieneDecision(
                input_kind='explicit_followup',
                topic_action='continue',
                active_topic=active_topic,
                dormant_topics=dormant_topics,
                reason='clarification_or_correction_prefers_current_task',
                allows_task_carryover=True,
                allows_task_anchor_resume=True,
            )

        if looks_generic_followup(normalized):
            return TopicHygieneDecision(
                input_kind='explicit_followup',
                topic_action='continue',
                active_topic=active_topic,
                dormant_topics=dormant_topics,
                reason='generic_followup_should_prefer_current_topic',
                allows_task_carryover=True,
                allows_task_anchor_resume=True,
            )

        if self._looks_soft_followup(compact):
            return TopicHygieneDecision(
                input_kind='uncertain_followup',
                topic_action='soft_continue',
                active_topic=active_topic,
                dormant_topics=dormant_topics,
                reason='ellipsis_like_followup_should_keep_task_thread_alive',
                allows_task_carryover=True,
                allows_task_anchor_resume=True,
            )

        if explicit_topic:
            topic_class = topic_class_for_mode(response_mode=response_mode, text=normalized)
            if active_topic:
                same_topic = compact_text(active_topic) == compact_text(explicit_topic)
                relates_to_active = text_relates_to_terms(normalized, topic_terms)
                if same_topic or relates_to_active:
                    return TopicHygieneDecision(
                        input_kind='topic_reference',
                        topic_action='continue',
                        topic=explicit_topic,
                        topic_class=topic_class,
                        active_topic=active_topic,
                        dormant_topics=dormant_topics,
                        reason='explicit_topic_matches_or_relates_to_active_topic',
                        allows_task_carryover=True,
                        allows_task_anchor_resume=True,
                    )
            return TopicHygieneDecision(
                input_kind='topic_shift_candidate',
                topic_action='switch',
                topic=explicit_topic,
                topic_class=topic_class,
                active_topic=active_topic,
                dormant_topics=dormant_topics,
                reason='explicit_topic_should_supersede_stale_topic',
                allows_task_carryover=True,
                allows_task_anchor_resume=True,
            )

        if active_topic and text_relates_to_terms(normalized, topic_terms) and len(compact) <= 28:
            return TopicHygieneDecision(
                input_kind='topic_reference',
                topic_action='continue',
                active_topic=active_topic,
                dormant_topics=dormant_topics,
                reason='short_turn_relates_to_active_topic_terms',
                allows_task_carryover=True,
                allows_task_anchor_resume=True,
            )

        if self._may_need_soft_resume(compact=compact, session_state=session_state):
            return TopicHygieneDecision(
                input_kind='uncertain_followup',
                topic_action='soft_continue',
                active_topic=active_topic,
                dormant_topics=dormant_topics,
                reason='recent_task_thread_should_survive_short_ambiguous_turn',
                allows_task_carryover=True,
                allows_task_anchor_resume=True,
            )

        return TopicHygieneDecision(
            input_kind='other',
            topic_action='none',
            active_topic=active_topic,
            dormant_topics=dormant_topics,
            reason='no_topic_override',
            allows_task_carryover=True,
            allows_task_anchor_resume=True,
        )

    @staticmethod
    def _topic_registry_from_state(session_state: Any | None) -> dict[str, Any]:
        if session_state is None:
            return {'active': {}, 'dormant': []}
        dialogue_state = getattr(session_state, 'dialogue_state', {}) or {}
        metadata = getattr(session_state, 'metadata', {}) or {}
        registry = dialogue_state.get('topic_registry') or metadata.get('topic_registry') or {'active': {}, 'dormant': []}
        if isinstance(registry, dict):
            return {'active': dict(registry.get('active') or {}), 'dormant': list(registry.get('dormant') or [])}
        return {'active': {}, 'dormant': []}

    @staticmethod
    def _has_structured_task_context(session_state: Any | None) -> bool:
        if session_state is None:
            return False
        dialogue_state = getattr(session_state, 'dialogue_state', {}) or {}
        metadata = getattr(session_state, 'metadata', {}) or {}
        dialogue_mode = str(dialogue_state.get('response_mode') or '')
        metadata_mode = str(metadata.get('response_mode') or '')
        dialogue_contract = list(dialogue_state.get('task_contract') or [])
        metadata_contract = list(metadata.get('task_contract') or [])
        dialogue_carryover = str(dialogue_state.get('carryover_mode') or '')
        metadata_carryover = str(metadata.get('carryover_mode') or '')

        use_metadata = (
            (dialogue_mode in {'', 'chat'} and metadata_mode not in {'', 'chat'})
            or (not dialogue_contract and metadata_contract)
            or (dialogue_carryover in {'', 'none'} and metadata_carryover == 'task_only')
        )
        response_mode = metadata_mode if use_metadata else (dialogue_mode or metadata_mode)
        task_contract = metadata_contract if use_metadata else (dialogue_contract or metadata_contract)
        carryover_mode = metadata_carryover if use_metadata else (dialogue_carryover or metadata_carryover)
        if carryover_mode == 'task_only' and response_mode not in {'', 'chat', 'social_ack', 'phatic_short_reply', 'social_boundary_feedback'}:
            return True
        return bool(task_contract) and response_mode not in {'', 'chat', 'social_ack', 'phatic_short_reply', 'social_boundary_feedback'}

    @staticmethod
    def _looks_soft_followup(compact: str) -> bool:
        if not compact:
            return False
        return any(pattern in compact for pattern in [compact_text(item) for item in _SOFT_CONTINUE_PATTERNS])

    @classmethod
    def _may_need_soft_resume(cls, *, compact: str, session_state: Any | None) -> bool:
        if session_state is None or not compact:
            return False
        if len(compact) > 14:
            return False
        if not cls._has_structured_task_context(session_state):
            return False
        if hasattr(session_state, 'has_recent_task_anchor'):
            try:
                if not bool(session_state.has_recent_task_anchor(max_turn_gap=3)):
                    return False
            except Exception:
                return False
        return cls._looks_soft_followup(compact)


def topic_class_for_mode(*, response_mode: str, text: str | None = None) -> str:
    normalized = compact_text(text)
    if response_mode in {'analysis', 'task', 'repair', 'debug_explain', 'system_explain'}:
        return 'technical'
    if response_mode in {'social_ack', 'phatic_short_reply', 'social_boundary_feedback'}:
        return 'social'
    if response_mode == 'factual_explain':
        if any(token in normalized for token in ['猫', '狗', '鲸', '鱼', '宠物', '鸟', '花', '旅行', '吃', '游戏']):
            return 'lifestyle'
        return 'topical'
    if response_mode in {'reply_clarification', 'user_correction'}:
        return 'task_followup'
    return 'general'
