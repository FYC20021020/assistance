from __future__ import annotations

from typing import Any, Mapping

from pydantic import BaseModel, Field

from backend.app.control.context_binding import extract_topic_from_text


class TurnStateSchema(BaseModel):
    response_mode: str = 'chat'
    user_intent: str = 'unknown'
    direct_question: bool = False
    affective_signal: str = 'neutral'
    requested_assistant_act: str | None = None
    user_target: str | None = None
    interaction_directive: dict[str, Any] = Field(default_factory=dict)
    continuation_mode: str | None = None
    evidence: list[str] = Field(default_factory=list)
    parser_metadata: dict[str, Any] = Field(default_factory=dict)
    task_anchor: dict[str, str] = Field(default_factory=dict)
    action_progression: str | None = None
    reply_pattern: str | None = None
    inferred_topic: str | None = None
    topic_continuity: str = 'new_topic'
    active_thread: str | None = None
    target_relation: str | None = None
    reply_contract: str | None = None
    subthread: str | None = None
    step_cursor: int = 0


_NEGATIVE_AFFECT_MARKERS = (
    '不开心', '难受', '焦虑', '烦', '烦死', '压力大', '崩溃', '委屈', '低落', 'emo', '心累', '难过',
)

_SOCIAL_ASSISTANT_ACT_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        'humor_relief',
        ('讲笑话', '说笑话', '来个笑话', '给我个笑话', '给我讲个笑话', '逗我开心', '逗逗我', '逗我一下', '逗一下我', '让我开心点', '来点搞笑的', '讲个段子', '整点乐子'),
    ),
    (
        'gentle_comfort',
        ('安慰我', '哄我', '抱抱我', '抱抱', '陪陪我', '陪我一下', '安抚我', '让我缓缓', '让我冷静一下'),
    ),
    (
        'encouragement',
        ('鼓励我', '夸夸我', '夸我', '给我打打气', '给我点动力', '给我点信心', '给我一点信心'),
    ),
    (
        'reassurance',
        ('让我安心一点', '稳住我', '让我安心', '告诉我会好的', '别凶我', '不要凶我'),
    ),
)

_SHORT_ACKS = {'好', '好的', '嗯', '嗯嗯', '行', '知道了', '收到', '好哦', '对的', '对', '是的'}

_SUPPORT_REQUEST_HUMOR_PATTERNS = ('逗我开心', '逗逗我开心', '逗我一下', '逗一下我', '让我开心点')
_ASSISTANT_DIRECTED_MARKERS = ('你', '给我', '陪我', '安慰我', '哄我', '抱抱我', '鼓励我', '夸夸我', '夸我', '让我安心', '逗我开心', '逗我一下', '逗一下我', '让我开心点')
_OUTBOUND_SUPPORT_PATTERNS = ('我想去安慰', '我去安慰', '我要去安慰', '怎么安慰她', '怎么安慰他', '怎么哄她', '怎么哄他', '安慰她一下', '安慰他一下', '安慰别人', '哄她一下', '哄他一下')


def _contains_any(text: str, patterns: tuple[str, ...]) -> bool:
    return any(p in text for p in patterns)


def _infer_affective_signal(normalized: str) -> str:
    if _contains_any(normalized, _NEGATIVE_AFFECT_MARKERS):
        return 'negative'
    if any(token in normalized for token in ('开心', '高兴', '兴奋', '激动')):
        return 'positive'
    return 'neutral'


def _detect_requested_assistant_act(normalized: str) -> str | None:
    for act, patterns in _SOCIAL_ASSISTANT_ACT_PATTERNS:
        if _contains_any(normalized, patterns):
            return act
    return None


def _infer_user_intent(normalized: str, *, requested_assistant_act: str | None = None, affective_signal: str = 'neutral') -> str:
    if any(token in normalized for token in ('分析', '方案', '为什么', '总结', '区别', '原理')):
        return 'analysis_request'
    if any(token in normalized for token in ('怎么做', '怎么改', '给出步骤', '实现', '规划')):
        return 'task'
    if requested_assistant_act == 'humor_relief':
        return 'mixed_support' if affective_signal == 'negative' else 'chat'
    if affective_signal == 'negative':
        return 'emotional_disclosure'
    if requested_assistant_act in {'gentle_comfort', 'reassurance'}:
        return 'comfort_request'
    if normalized.endswith(('?', '？', '吗', '呢')):
        return 'reply_clarification'
    if normalized in _SHORT_ACKS:
        return 'social_ack'
    if len(normalized) <= 12:
        return 'social_ack'
    return 'chat'


def _is_outbound_support_action(normalized: str) -> bool:
    return _contains_any(normalized, _OUTBOUND_SUPPORT_PATTERNS)


def _is_support_directed_request(normalized: str, requested_assistant_act: str | None) -> bool:
    if not requested_assistant_act:
        return False
    if normalized.startswith('我想去') or normalized.startswith('我去') or normalized.startswith('我要去') or _is_outbound_support_action(normalized):
        return False
    if requested_assistant_act == 'humor_relief':
        return _contains_any(normalized, _SUPPORT_REQUEST_HUMOR_PATTERNS)
    return _contains_any(normalized, _ASSISTANT_DIRECTED_MARKERS)


def _directive_action_for(requested_assistant_act: str | None) -> str | None:
    mapping = {
        'gentle_comfort': 'comfort',
        'encouragement': 'encourage',
        'reassurance': 'reassure',
        'humor_relief': 'uplift',
    }
    return mapping.get(requested_assistant_act)


def _build_interaction_directive(normalized: str, requested_assistant_act: str | None, source: str = 'explicit') -> dict[str, Any]:
    action = _directive_action_for(requested_assistant_act)
    if not action:
        return {}
    return {
        'requested': True,
        'raw_phrase': normalized,
        'action': action,
        'style_hint': 'warm',
        'target': 'user',
        'source': source,
        'persist': True,
    }


class TurnStateParser:
    def parse(
        self,
        text: str,
        previous_turn_state: TurnStateSchema | dict | None = None,
        *,
        response_mode: str = 'chat',
        session_state: object | None = None,
    ) -> TurnStateSchema:
        normalized = (text or '').strip().lower()
        if previous_turn_state is None and session_state is not None:
            previous_turn_state = getattr(session_state, 'latest_turn_state', None)
        if isinstance(previous_turn_state, TurnStateSchema):
            previous_state = previous_turn_state.model_dump()
        elif isinstance(previous_turn_state, dict):
            previous_state = previous_turn_state
        else:
            previous_state = {}

        previous_topic = previous_state.get('inferred_topic') or previous_state.get('task_anchor', {}).get('topic')
        inferred_topic = extract_topic_from_text(normalized)
        requested_assistant_act = _detect_requested_assistant_act(normalized)
        affective_signal = _infer_affective_signal(normalized)
        directive = _extract_session_directive(session_state)
        support_carryover = bool(
            normalized in _SHORT_ACKS
            and isinstance(directive, Mapping)
            and directive.get('requested')
            and str(directive.get('target') or '').lower() == 'user'
        )
        explicit_support_request = _is_support_directed_request(normalized, requested_assistant_act)
        if support_carryover or explicit_support_request:
            user_intent = 'support_request'
        else:
            user_intent = _infer_user_intent(
                normalized,
                requested_assistant_act=requested_assistant_act,
                affective_signal=affective_signal,
            )
        task_anchor: dict[str, str] = {}
        if inferred_topic:
            task_anchor['topic'] = inferred_topic
        if previous_topic and inferred_topic:
            topic_continuity = 'continue' if previous_topic == inferred_topic else 'shift'
        else:
            topic_continuity = 'new_topic' if inferred_topic else 'unknown'

        active_thread = None
        reply_contract = None
        target_relation = previous_state.get('target_relation')
        subthread = None
        step_cursor = 0
        user_target = None
        interaction_directive: dict[str, Any] = {}
        continuation_mode = None
        evidence: list[str] = []

        social_residue = getattr(session_state, 'social_residue', {}) if session_state is not None else {}
        action_plan = getattr(session_state, 'action_plan_state', {}) if session_state is not None else {}

        if user_intent == 'support_request':
            active_thread = 'affective'
            target_relation = 'assistant_supports_user'
            user_target = 'user'
            step_cursor = 0
            reply_contract = 'comfort_first'
            task_anchor.setdefault('task_mode', 'supportive_social')
            if support_carryover and isinstance(directive, Mapping):
                interaction_directive = dict(directive)
                interaction_directive['source'] = 'carryover'
                continuation_mode = 'directive_carryover'
                evidence.append('directive_carryover')
            elif explicit_support_request:
                interaction_directive = _build_interaction_directive(normalized, requested_assistant_act, source='explicit')
                continuation_mode = 'direct_request'
                evidence.append('explicit_support_request')
        elif user_intent in {'emotional_disclosure', 'mixed_support', 'comfort_request'}:
            active_thread = 'affective'
            target_relation = 'assistant_supports_user'
            step_cursor = 0
            reply_contract = 'comfort_then_lighten' if user_intent == 'mixed_support' else 'comfort_first'
        elif normalized in _SHORT_ACKS and isinstance(social_residue, dict) and social_residue.get('thread_mode') == 'affective':
            active_thread = 'affective'
            user_intent = 'affective_ack'
            target_relation = 'assistant_supports_user'
            reply_contract = 'comfort_first'
            step_cursor = 0
        elif isinstance(action_plan, dict) and action_plan.get('steps') and (user_intent == 'task' or '测' in normalized or '先' in normalized):
            active_thread = 'task'
            subthread = f"{action_plan.get('kind') or 'task'}_subthread"
            reply_contract = 'advance_existing_plan'
            try:
                step_cursor = int(action_plan.get('cursor') or 0)
            except (TypeError, ValueError):
                step_cursor = 0
        elif normalized in _SHORT_ACKS and previous_state.get('active_thread'):
            active_thread = previous_state.get('active_thread')
            reply_contract = previous_state.get('reply_contract') or 'continue_thread'
            target_relation = previous_state.get('target_relation')
            subthread = previous_state.get('subthread')
            try:
                step_cursor = int(previous_state.get('step_cursor') or 0) + 1
            except (TypeError, ValueError):
                step_cursor = 1
        elif previous_state.get('active_thread') and topic_continuity == 'continue':
            active_thread = previous_state.get('active_thread')
            reply_contract = previous_state.get('reply_contract') or 'continue_thread'
            target_relation = previous_state.get('target_relation')
            subthread = previous_state.get('subthread')
            try:
                step_cursor = int(previous_state.get('step_cursor') or 0) + 1
            except (TypeError, ValueError):
                step_cursor = 1
        else:
            reply_contract = 'direct_answer' if response_mode != 'chat' else None

        return TurnStateSchema(
            response_mode=response_mode,
            user_intent=user_intent,
            direct_question=('?' in normalized or '？' in normalized),
            affective_signal=affective_signal,
            requested_assistant_act=requested_assistant_act,
            task_anchor=task_anchor,
            inferred_topic=inferred_topic,
            topic_continuity=topic_continuity,
            active_thread=active_thread,
            target_relation=target_relation,
            reply_contract=reply_contract,
            subthread=subthread,
            step_cursor=step_cursor,
            user_target=user_target,
            interaction_directive=interaction_directive,
            continuation_mode=continuation_mode,
            evidence=evidence,
            parser_metadata={
                'parser': 'turn_state_parser_v2',
                'source': 'rule_based',
                'response_mode': response_mode,
                'strategy': 'rule_based_compat',
                'preferred_model_alias': 'main_assistant',
            },
        )


def _extract_session_directive(session_state: Any | None) -> Mapping[str, Any] | None:
    if session_state is None:
        return None
    getter = getattr(session_state, 'get_interaction_directive', None)
    if callable(getter):
        directive = getter()
        if isinstance(directive, Mapping):
            return directive
    directive = getattr(session_state, 'interaction_directive', None)
    if isinstance(directive, Mapping):
        return directive
    return None


def _prime_support_carryover_from_directive(prior_state: dict[str, Any], directive: Mapping[str, Any] | None) -> None:
    if not directive or not directive.get('requested'):
        return
    action = str(directive.get('action') or '').strip().lower()
    support_actions = {'comfort', 'console', 'soothe', 'reassure', 'uplift', 'cheer_up', 'joke', 'humor'}
    if action not in support_actions:
        return
    prior_state.setdefault('active_thread', 'affective')
    prior_state.setdefault('target_relation', 'assistant_supports_user')
    prior_state.setdefault('reply_contract', 'comfort_first')
    prior_state.setdefault('subthread', 'support_followup')


def parse_turn_state(
    text: str,
    response_mode: str = 'chat',
    previous_topic: str | None = None,
    previous_turn_state: Mapping[str, Any] | None = None,
    session_state: Any | None = None,
) -> TurnStateSchema:
    parser = TurnStateParser()
    prior_state = dict(previous_turn_state or {})
    if not prior_state and session_state is not None:
        latest = getattr(session_state, 'latest_turn_state', None)
        if isinstance(latest, Mapping):
            prior_state.update(dict(latest))
        elif latest is not None and hasattr(latest, 'model_dump'):
            dumped = latest.model_dump()
            if isinstance(dumped, Mapping):
                prior_state.update(dict(dumped))
    _prime_support_carryover_from_directive(prior_state, _extract_session_directive(session_state))
    if previous_topic and not prior_state.get('inferred_topic'):
        prior_state['inferred_topic'] = previous_topic
    return parser.parse(text=text, previous_turn_state=prior_state or None, response_mode=response_mode, session_state=session_state)
