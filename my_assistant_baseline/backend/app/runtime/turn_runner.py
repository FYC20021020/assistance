from __future__ import annotations

import re

from typing import Any, Callable

from backend.app.control.context_binding import extract_entities, extract_focus_topic, extract_topic_from_text, is_acknowledgement_only, looks_action_planning_followup, looks_generic_followup, looks_short_referential_followup, looks_weak_action_progression_request, parse_requested_step_index
from backend.app.control.turn_state_parser import TurnStateParser
from backend.app.core.router import AssistantRouter, RoutingDecision
from backend.app.core.session_state import SessionState
from backend.app.memory.session_notes import distill_session_note

_SUPPORT_BASE_STRENGTH = {
    "emotional_support": 1.0,
    "gentle_comfort": 0.96,
    "reassurance": 0.9,
    "encouragement": 0.88,
    "mixed_support": 0.84,
    "humor_relief": 0.74,
    "practical_support": 0.68,
}
_TASKISH_RESPONSE_MODES = {
    "analysis",
    "task",
    "debug_explain",
    "system_explain",
    "task_continuation",
    "continuation_carryover",
    "directive_carryover",
    "structured_answer",
    "factual_explain",
    "social_rebalance",
}


_REFERENT_OFFER_PATTERNS = [
    r'(?:来个|来一个|整一个|给你一个|给你来个|来一版)(?P<label>[^。！？!?]{1,28}(?:笑话|例子|方案|版本|补丁|测试|脚本|计划|思路))',
    r'要不要(?:我)?(?:帮你|给你)?(?P<label>[^。！？!?]{1,28}(?:理理思路|拆一下|讲一下|讲讲|过一遍|来个[^。！？!?]{0,10}(?:笑话|例子|方案|版本|补丁)))',
    r'可以(?:先|直接)?给你(?P<label>[^。！？!?]{1,28}(?:版本|补丁|方案|测试例子|脚本|思路))',
]
_REFERENT_TOPIC_PATTERNS = [
    r'(?:围绕|关于|就是|聊到)(?P<label>[^，。！？!?]{2,24})',
]


def _clean_referent_label(label: str | None) -> str | None:
    text = re.sub(r'\s+', '', str(label or '')).strip('，。！？,.!?;；:： ')
    if not text:
        return None
    text = re.sub(r'^(帮你|给你|帮我|给我|来个|来一个|整一个|直接|就按|围绕)', '', text)
    text = re.sub(r'(吧|呢|呀|啊|吗)$', '', text)
    text = text.strip()
    return text[:40] or None


def _extract_referent_candidates(text: str | None, *, source: str, turn: int) -> list[dict[str, Any]]:
    normalized = str(text or '').strip()
    if not normalized:
        return []
    items: list[dict[str, Any]] = []
    for pattern in _REFERENT_OFFER_PATTERNS:
        for m in re.finditer(pattern, normalized):
            label = _clean_referent_label(m.group('label'))
            if not label:
                continue
            items.append({'label': label, 'kind': 'offer', 'source': source, 'priority': 0.98 if source == 'assistant' else 0.82, 'turn': turn, 'pending': source == 'assistant'})
    for pattern in _REFERENT_TOPIC_PATTERNS:
        for m in re.finditer(pattern, normalized):
            label = _clean_referent_label(m.group('label'))
            if not label or len(label) < 2:
                continue
            items.append({'label': label, 'kind': 'topic', 'source': source, 'priority': 0.72, 'turn': turn, 'pending': False})
    focus = extract_focus_topic(normalized) or extract_topic_from_text(normalized)
    if focus:
        items.append({'label': focus, 'kind': 'topic', 'source': source, 'priority': 0.66, 'turn': turn, 'pending': False})
    nouns = re.findall(r'[\u4e00-\u9fffA-Za-z0-9]{2,16}(?:笑话|例子|方案|版本|补丁|测试|脚本|计划|思路)', normalized)
    for noun in nouns[:3]:
        label = _clean_referent_label(noun)
        if label:
            items.append({'label': label, 'kind': 'object', 'source': source, 'priority': 0.6, 'turn': turn, 'pending': False})
    deduped: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for item in items:
        key = (str(item.get('label') or ''), str(item.get('kind') or ''))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped[:6]


def _sync_referent_state_after_turn(*, state: Any, user_text: str, reply_text: str, response_mode: str) -> None:
    if state is None or not hasattr(state, 'set_recent_referent'):
        return
    turn = int(getattr(state, 'turn_count', 0) or 0)
    for item in _extract_referent_candidates(user_text, source='user', turn=turn):
        state.set_recent_referent(**item)
    for item in _extract_referent_candidates(reply_text, source='assistant', turn=turn):
        state.set_recent_referent(**item)
    if hasattr(state, 'set_last_assistant_reply'):
        state.set_last_assistant_reply(reply_text=reply_text, response_mode=response_mode)
    if is_acknowledgement_only(user_text) and hasattr(state, 'clear_pending_referent'):
        recent = getattr(state, 'recent_referent', lambda **_: None)(max_turn_gap=2, kinds=['offer'])
        if recent is not None:
            state.clear_pending_referent()


def _maybe_retarget_action_plan(*, state: Any, user_text: str) -> str | None:
    if state is None or not hasattr(state, 'action_plan_state'):
        return None
    plan = getattr(state, 'action_plan_state', {}) or {}
    steps = [str(item).strip() for item in list(plan.get('steps') or []) if str(item).strip()]
    if not steps:
        return None
    requested_idx = parse_requested_step_index(user_text)
    if requested_idx is not None and 0 <= requested_idx < len(steps):
        state.set_action_plan(steps=steps, kind=plan.get('kind'), cursor=requested_idx)
        return steps[requested_idx]
    if looks_weak_action_progression_request(user_text):
        current = state.advance_action_plan() if hasattr(state, 'advance_action_plan') else None
        return current
    return None


def _seed_action_plan_from_contract(*, state: Any, task_contract: list[str] | None, response_mode: str) -> None:
    if state is None or not hasattr(state, 'set_action_plan'):
        return
    plan = getattr(state, 'action_plan_state', {}) or {}
    if list(plan.get('steps') or []):
        return
    if response_mode not in {'analysis', 'task', 'debug_explain', 'system_explain', 'factual_explain', 'task_continuation', 'continuation_carryover', 'directive_carryover'}:
        return
    steps = [str(item).strip() for item in list(task_contract or []) if str(item).strip()]
    if len(steps) >= 2:
        state.set_action_plan(steps=steps, kind='contract', cursor=0)


def _resolve_recent_referent_label(*, state: Any, user_text: str) -> str | None:
    if state is None or not hasattr(state, 'recent_referent'):
        return None
    if not looks_short_referential_followup(user_text) and not (is_acknowledgement_only(user_text) and '可以' in re.sub(r'\s+', '', user_text or '')):
        return None
    recent = state.recent_referent(max_turn_gap=2)
    if recent is None:
        return None
    label = str(recent.get('label') or '').strip()
    return label or None


def _support_bridge_hint_from_turn_state(turn_state: dict[str, Any] | None) -> str | None:
    state = turn_state or {}
    requested_act = str(state.get("requested_assistant_act") or "").strip()
    intent = str(state.get("user_intent") or "").strip()
    if requested_act == "humor_relief":
        return "comfort_then_lighten"
    if requested_act == "practical_support" or intent == "mixed_support":
        return "comfort_then_practical"
    if requested_act in {"emotional_support", "gentle_comfort", "reassurance", "encouragement"} or intent == "support_request":
        return "comfort_first"
    return None


def _support_strength_from_turn_state(turn_state: dict[str, Any] | None) -> float:
    state = turn_state or {}
    requested_act = str(state.get("requested_assistant_act") or "").strip()
    intent = str(state.get("user_intent") or "").strip()
    if requested_act in _SUPPORT_BASE_STRENGTH:
        return _SUPPORT_BASE_STRENGTH[requested_act]
    if intent == "support_request":
        return 0.92
    if intent == "mixed_support":
        return 0.82
    return 0.62


def _update_social_residue_after_turn(*, state: Any, turn_state: dict[str, Any] | None, user_text: str, reply_text: str, routing_decision: Any) -> str:
    summary = f"mode={routing_decision.response_mode}; user={user_text[:60]}; reply={reply_text[:90]}"
    response_mode = str(routing_decision.response_mode or "")
    response_social = response_mode in {"social_ack", "phatic_short_reply", "affective_ack"}
    carryover_mode = str(getattr(routing_decision, "carryover_mode", "") or "")
    current_state = turn_state or {}
    existing = dict(getattr(state, "social_residue", {}) or {})
    existing_active = bool(existing.get("active")) and float(existing.get("carryover_strength") or 0.0) > 0.0

    if response_social:
        affective = current_state if isinstance(current_state, dict) and current_state else {}
        bid_active = bool(affective.get("affective_bid", {}).get("active")) or response_mode == "affective_ack"
        if bid_active:
            state.set_social_residue(
                response_mode=response_mode,
                summary=summary,
                thread_mode=str(affective.get("thread_mode") or "affective"),
                bid_active=True,
                affective_need=(affective.get("affective_bid") or {}).get("need") or "attention",
                last_assistant_act=(affective.get("affective_bid") or {}).get("expected_response") or response_mode,
                updated_turn=state.turn_count,
                carryover_strength=_support_strength_from_turn_state(affective),
                turns_since_peak=0,
                requested_assistant_act=affective.get("requested_assistant_act"),
                bridge_hint=_support_bridge_hint_from_turn_state(affective),
            )
        else:
            state.clear_social_residue()
        return summary

    if response_mode == "ack_continuation":
        state.clear_social_residue()
        return summary

    if response_mode == "social_boundary_feedback":
        state.set_social_residue(response_mode=response_mode, summary=summary)
        return summary

    should_decay = existing_active and (
        response_mode in _TASKISH_RESPONSE_MODES
        or carryover_mode == "task_only"
        or bool(current_state.get("task_anchor", {}).get("bound"))
        or str(current_state.get("user_intent") or "") in {"direct_task_followup", "topic_continue", "topic_clarify"}
    )
    if should_decay:
        state.decay_social_residue(
            bridge_hint=_support_bridge_hint_from_turn_state(current_state) or existing.get("bridge_hint"),
        )
    else:
        state.clear_social_residue()
    return summary


class TurnRunner:
    def __init__(
        self,
        *,
        assistant_router: AssistantRouter,
        orchestrator: Any,
        transcripts: Any,
        load_session_state: Callable[..., SessionState],
        read_session_runtime: Callable[..., tuple[Any, bool, bool, SessionState | None]],
        persist_session_state: Callable[[SessionState], None],
        rollback_session_state: Callable[..., None],
        mark_session_dialogue_progress: Callable[..., None],
    ) -> None:
        self.assistant_router = assistant_router
        self.orchestrator = orchestrator
        self.transcripts = transcripts
        self.load_session_state = load_session_state
        self.read_session_runtime = read_session_runtime
        self.persist_session_state = persist_session_state
        self.rollback_session_state = rollback_session_state
        self.mark_session_dialogue_progress = mark_session_dialogue_progress
        self.turn_state_parser = TurnStateParser()

    def prepare_routed_turn(
        self,
        *,
        user_text: str,
        session_id: str,
        persona_id: str,
        workspace_id: str,
        requested_model: str | None,
        enable_transcript: bool,
        prefer_low_latency: bool,
        reset_session: bool,
        resume_session: bool,
        streaming_enabled: bool,
        input_mode: str = 'text',
        audio_input_ref: str | None = None,
    ) -> tuple[SessionState, RoutingDecision, SessionState | None, bool]:
        previous_state: SessionState | None = None
        remove_on_rollback = True
        if not reset_session:
            _, exists_in_memory, exists_in_snapshot, state_before = self.read_session_runtime(session_id)
            if exists_in_memory or exists_in_snapshot:
                previous_state = state_before.model_copy(deep=True) if state_before is not None else None
                remove_on_rollback = False

        state = self.load_session_state(
            session_id,
            workspace_id,
            persona_id,
            resume_session=resume_session,
            reset_session=reset_session,
        )
        state.bump_turn(user_text)
        state.transcript_enabled = enable_transcript
        state.streaming_enabled = streaming_enabled

        routing_decision = self.assistant_router.resolve(
            user_text=user_text,
            current_persona_id=state.active_persona_id or persona_id,
            requested_model=requested_model,
            session_state=state,
            prefer_low_latency=prefer_low_latency,
        )
        turn_state = self.turn_state_parser.parse(text=user_text, session_state=state, response_mode=routing_decision.response_mode)
        state.set_latest_turn_state(turn_state.model_dump(mode='json'))
        self.assistant_router.apply_to_state(routing_decision, state)
        _seed_action_plan_from_contract(state=state, task_contract=list(routing_decision.task_contract or []), response_mode=routing_decision.response_mode)
        _maybe_retarget_action_plan(state=state, user_text=user_text)
        referent_label = _resolve_recent_referent_label(state=state, user_text=user_text)
        if referent_label and hasattr(state, 'set_active_topic') and not extract_focus_topic(user_text):
            state.set_active_topic(topic=referent_label, topic_class='referent', entities=[referent_label], priority=0.9, source='recent_referent')
        if routing_decision.response_mode == 'user_correction':
            state.note_user_correction(user_text)
        state.record_input_observation(
            input_mode=input_mode,
            raw_text=user_text,
            normalized_text=user_text,
            reliable=True,
            needs_confirmation=False,
            audio_input_ref=audio_input_ref,
        )
        return state, routing_decision, previous_state, remove_on_rollback

    def write_transcript_for_turn(
        self,
        *,
        state: SessionState,
        session_id: str,
        workspace_id: str,
        user_text: str,
        reply_text: str,
        routing_decision: RoutingDecision,
        persona_display_name: str | None,
        audio_input_ref: str | None = None,
        audio_output_ref: str | None = None,
        transcript_metadata: dict | None = None,
    ) -> tuple[bool, str | None]:
        if not state.transcript_enabled:
            return False, None
        metadata = {
            'triggered_by': routing_decision.triggered_by,
            'response_mode': routing_decision.response_mode,
            'task_contract': list(routing_decision.task_contract or []),
            'reasoning_tier': routing_decision.reasoning_tier,
            'grounding_required': routing_decision.grounding_required,
            'persona_scope': routing_decision.persona_scope,
            'carryover_mode': routing_decision.carryover_mode,
            'topic_hygiene_action': routing_decision.topic_hygiene_action,
            'topic_hygiene_topic': routing_decision.topic_hygiene_topic,
            'topic_hygiene_reason': routing_decision.topic_hygiene_reason,
            'turn_state': dict(state.latest_turn_state or {}),
        }
        if transcript_metadata:
            metadata.update(transcript_metadata)
        transcript = self.transcripts.append_turn(
            session_id=session_id,
            turn_index=state.turn_count,
            workspace_id=workspace_id,
            persona_id=routing_decision.resolved_persona_id,
            persona_display_name=persona_display_name or routing_decision.resolved_persona_display_name,
            model_alias=routing_decision.selected_model_alias,
            model_name=routing_decision.selected_model_name,
            model_tier=routing_decision.selected_model_tier,
            route_reason=routing_decision.route_reason,
            user_text=user_text,
            assistant_text=reply_text,
            audio_input_ref=audio_input_ref,
            audio_output_ref=audio_output_ref,
            metadata=metadata,
        )
        state.bind_transcript(transcript.transcript_id)
        if audio_input_ref:
            state.bind_audio_input(audio_input_ref)
        if audio_output_ref:
            state.bind_audio_output(audio_output_ref)
        if routing_decision.topic_hygiene_action == 'reset' and hasattr(state, 'reset_thread_context'):
            state.reset_thread_context()
        elif routing_decision.topic_hygiene_action == 'switch' and routing_decision.topic_hygiene_topic and hasattr(state, 'set_active_topic'):
            state.set_active_topic(topic=routing_decision.topic_hygiene_topic)
        has_structured_thread = False
        if hasattr(state, 'has_recent_task_anchor'):
            try:
                has_structured_thread = bool(state.has_recent_task_anchor(max_turn_gap=3))
            except Exception:
                has_structured_thread = False
        latest_turn_state = state.latest_turn_state if hasattr(state, 'latest_turn_state') else {}
        summary = _update_social_residue_after_turn(
            state=state,
            turn_state=latest_turn_state,
            user_text=user_text,
            reply_text=reply_text,
            routing_decision=routing_decision,
        )
        if routing_decision.response_mode == 'social_boundary_feedback':
            if hasattr(state, 'weaken_task_anchor') and not has_structured_thread:
                state.weaken_task_anchor(clear_after=1)
        elif routing_decision.carryover_mode == 'task_only':
            state.set_task_anchor(
                response_mode=routing_decision.response_mode,
                task_contract=list(routing_decision.task_contract or []),
                reasoning_tier=routing_decision.reasoning_tier,
                grounding_required=routing_decision.grounding_required,
                persona_scope=routing_decision.persona_scope,
                summary=summary,
                current_topic=self._infer_current_topic(user_text, list(routing_decision.task_contract or []), routing_decision.response_mode, session_state=state),
                intent=('topic_explain' if routing_decision.response_mode == 'factual_explain' else routing_decision.response_mode),
                entities=extract_entities(user_text),
                open_loop=self._infer_unresolved_question(user_text, routing_decision.response_mode, session_state=state),
                user_goal=self._infer_user_goal(user_text, routing_decision.response_mode, session_state=state),
                last_answer_type=routing_decision.response_mode,
                next_expected_step=self._infer_next_step(list(routing_decision.task_contract or []), session_state=state, user_text=user_text),
                unresolved_question=self._infer_unresolved_question(user_text, routing_decision.response_mode, session_state=state),
                answer_depth=self._infer_answer_depth(user_text, routing_decision.response_mode, session_state=state),
                anchor_strength=3 if routing_decision.response_mode in {'analysis', 'task', 'debug_explain', 'system_explain'} else 2,
                updated_turn=state.turn_count,
            )
            if hasattr(state, 'set_active_topic'):
                state.set_active_topic(
                    topic=self._infer_current_topic(user_text, list(routing_decision.task_contract or []), routing_decision.response_mode, session_state=state),
                    topic_class='task',
                    entities=extract_entities(user_text),
                )
        else:
            if hasattr(state, 'weaken_task_anchor'):
                state.weaken_task_anchor(clear_after=2)
        if hasattr(state, 'note_reply_pattern'):
            state.note_reply_pattern(reply_text, response_mode=routing_decision.response_mode)
        _sync_referent_state_after_turn(state=state, user_text=user_text, reply_text=reply_text, response_mode=routing_decision.response_mode)
        self._update_action_progression(state=state, user_text=user_text, routing_decision=routing_decision)
        if routing_decision.response_mode not in {'social_ack', 'phatic_short_reply'}:
            state.set_last_turn_summary(summary)
        if routing_decision.response_mode in {'social_ack', 'phatic_short_reply', 'affective_ack', 'ack_continuation'}:
            note = {}
        elif hasattr(state, 'append_session_note'):
            note = distill_session_note(
                user_text=user_text,
                reply_text=reply_text,
                response_mode=routing_decision.response_mode,
                topic=(routing_decision.topic_hygiene_topic or self._infer_current_topic(user_text, list(routing_decision.task_contract or []), routing_decision.response_mode, session_state=state)),
                entities=extract_entities(user_text),
                turn_index=state.turn_count,
                task_anchor=state.task_anchor,
            )
            if note:
                state.append_session_note(**note)
        self.mark_session_dialogue_progress(state, input_mode='audio' if audio_input_ref else 'text')
        return True, transcript.transcript_id

    def augment_result_with_route(
        self,
        *,
        result: dict,
        routing_decision: RoutingDecision,
        state: SessionState,
        transcript_written: bool,
        transcript_id: str | None,
    ) -> dict:
        result.update(
            {
                'model_alias': routing_decision.selected_model_alias,
                'model_name': routing_decision.selected_model_name,
                'model_tier': routing_decision.selected_model_tier,
                'route_reason': routing_decision.route_reason,
                'triggered_by': routing_decision.triggered_by,
                'handoff_to_main': routing_decision.should_handoff_to_main,
                'response_mode': routing_decision.response_mode,
                'task_contract': list(routing_decision.task_contract or []),
                'reasoning_tier': routing_decision.reasoning_tier,
                'grounding_required': routing_decision.grounding_required,
                'persona_scope': routing_decision.persona_scope,
                'carryover_mode': routing_decision.carryover_mode,
            'topic_hygiene_action': routing_decision.topic_hygiene_action,
            'topic_hygiene_topic': routing_decision.topic_hygiene_topic,
            'topic_hygiene_reason': routing_decision.topic_hygiene_reason,
                'transcript_written': transcript_written,
                'transcript_id': transcript_id,
                'turn_index': state.turn_count,
            }
        )
        return result



    @staticmethod
    def _infer_affective_residue(*, reply_text: str, response_mode: str) -> dict[str, Any]:
        compact = re.sub(r'\s+', '', reply_text or '')
        if response_mode == 'affective_ack':
            return {'bid_active': True, 'affective_need': 'attention', 'last_assistant_act': 'affective_ack'}
        if any(token in compact for token in ['生气', '哄', '安慰', '委屈', '难过', '冷淡', '在意', '陪陪我', '坏蛋', '笨蛋']):
            need = 'comfort' if any(token in compact for token in ['哄', '安慰', '委屈', '难过']) else 'attention'
            if '生气' in compact:
                need = 'soft_conflict'
            return {'bid_active': True, 'affective_need': need, 'last_assistant_act': response_mode or 'social'}
        return {'bid_active': False, 'affective_need': 'none', 'last_assistant_act': response_mode or 'social'}

    def _update_action_progression(self, *, state: SessionState, user_text: str, routing_decision: RoutingDecision) -> None:
        text = (user_text or '').strip()
        compact = re.sub(r'\s+', '', text)
        if routing_decision.response_mode not in {'task', 'analysis', 'reply_clarification', 'user_correction', 'ack_continuation', 'factual_explain', 'task_continuation', 'continuation_carryover'}:
            return
        if not (looks_action_planning_followup(text) or looks_weak_action_progression_request(text)):
            return
        existing = state.action_plan_state if hasattr(state, 'action_plan_state') else {'steps': [], 'cursor': -1, 'kind': None}
        steps = list(existing.get('steps') or [])
        kind = str(existing.get('kind') or '')
        if any(token in compact for token in ['怎么测试', '那怎么测', '具体测什么', '先测哪个']):
            steps = ['测试目标', '具体测试项', '测试优先级']
            kind = 'test'
            cursor = 0
            if '具体测什么' in compact:
                cursor = 1
            elif '先测哪个' in compact:
                cursor = 2
            state.set_action_plan(steps=steps, kind=kind, cursor=cursor)
            return
        requested_idx = parse_requested_step_index(text)
        if requested_idx is not None and steps and 0 <= requested_idx < len(steps):
            state.set_action_plan(steps=steps, kind=kind or 'plan', cursor=requested_idx)
            focus = state.current_action_step() if hasattr(state, 'current_action_step') else None
            if focus and hasattr(state, 'set_referent_state'):
                state.set_referent_state(active_actor='user', active_target=focus, active_subject_type='step', topic=str((state.task_anchor or {}).get('current_topic') or ''), bound_step=focus, confidence=0.9)
            return
        if any(token in compact for token in ['那下一步呢', '接下来呢', '再然后呢', '然后先', '下一步先', '下一层呢', '再往后呢', '后一步呢']) and steps:
            state.advance_action_plan()
            focus = state.current_action_step() if hasattr(state, 'current_action_step') else None
            if focus and hasattr(state, 'set_referent_state'):
                state.set_referent_state(active_actor='user', active_target=focus, active_subject_type='step', topic=str((state.task_anchor or {}).get('current_topic') or ''), bound_step=focus, confidence=0.88)
            return
        steps = ['明确当前主问题', '最小改动', '测试验证']
        state.set_action_plan(steps=steps, kind='plan', cursor=0)

    @staticmethod
    def _clean_anchor_text(text: str | None) -> str:
        cleaned = re.sub(r'\s+', ' ', str(text or '')).strip()
        cleaned = re.sub(r'^(对的|好的|好哦|嗯嗯|嗯|啊|哦|是的|行|可以|没事|继续吧)[，,。.!！?？ ]*', '', cleaned)
        return cleaned.strip()

    @classmethod
    def _is_vague_task_followup(cls, user_text: str) -> bool:
        text = cls._clean_anchor_text(user_text)
        if not text:
            return False
        if looks_generic_followup(text):
            return True
        exact = {
            '然后呢', '那然后呢', '再然后呢', '下一步', '那下一步呢', '接下来呢', '继续', '继续说', '展开',
            '详细讲', '细讲', '具体说说', '具体讲讲', '这个呢', '那个呢', '这里呢', '这块呢', '怎么', '为什么',
            '为啥', '具体呢', '然后', '接着', '那怎么做', '怎么做',
        }
        if text in exact:
            return True
        if len(text) <= 10 and any(token in text for token in ['下一步', '接下来', '然后', '继续', '展开', '怎么', '为什么', '为啥']):
            return True
        return False

    @classmethod
    def _infer_answer_depth(cls, user_text: str, response_mode: str, session_state: SessionState | None = None) -> str:
        text = cls._clean_anchor_text(user_text)
        anchor = getattr(session_state, 'task_anchor', {}) if session_state is not None else {}
        prior_depth = str((anchor or {}).get('answer_depth') or '').strip()
        if any(token in text for token in ['简单', '简化', '说人话']):
            return 'simple'
        if any(token in text for token in ['详细', '展开', '具体', '深入']):
            return 'detailed'
        if cls._is_vague_task_followup(text) and prior_depth:
            return prior_depth
        if response_mode in {'analysis', 'task', 'debug_explain', 'system_explain', 'factual_explain'}:
            return 'structured'
        return prior_depth or 'default'

    @classmethod
    def _infer_current_topic(cls, user_text: str, task_contract: list[str], response_mode: str, session_state: SessionState | None = None) -> str | None:
        text = cls._clean_anchor_text(user_text)
        anchor = getattr(session_state, 'task_anchor', {}) if session_state is not None else {}
        prior_topic = str((anchor or {}).get('current_topic') or '').strip()
        social_like = response_mode in {
            'support',
            'affective',
            'social_ack',
            'affective_ack',
            'phatic_short_reply',
            'playful',
            'humor',
            'companion_small_talk',
            'social_bridge',
            'social_boundary_feedback',
        }
        recent_referent = None
        referent_state = getattr(session_state, 'referent_state', {}) if session_state is not None else {}
        if session_state is not None and hasattr(session_state, 'recent_referent'):
            recent_referent = session_state.recent_referent(max_turn_gap=2)
        if recent_referent and looks_short_referential_followup(text):
            return str(recent_referent.get('label') or '').strip() or prior_topic or None
        if (cls._is_vague_task_followup(text) or looks_short_referential_followup(text) or is_acknowledgement_only(text)) and isinstance(referent_state, dict):
            referent_topic = str(referent_state.get('topic') or '').strip()
            if referent_topic:
                return referent_topic
        if (cls._is_vague_task_followup(text) or looks_action_planning_followup(text) or is_acknowledgement_only(text)) and prior_topic:
            return None if social_like else prior_topic
        focused_topic = extract_focus_topic(text)
        if focused_topic:
            return focused_topic
        explicit_topic = extract_topic_from_text(text)
        if explicit_topic:
            return explicit_topic
        contract = [str(item) for item in (task_contract or []) if str(item).strip()]
        generic_contract_terms = {'问题', '方案', '步骤', '模块', '当前架构', '关键模块', '当前问题', '落地修改', '先概括当前主题', '再回答用户最关心的问题', '不确定的地方直接说明'}
        if contract:
            first = contract[0]
            m = first.replace('“', '"').replace('”', '"')
            import re
            hit = re.search(r'"([^"]+)"', m)
            if hit:
                return hit.group(1)
            if first not in generic_contract_terms:
                return first
        if prior_topic and len(text) <= 18:
            return prior_topic
        if not text:
            return None
        if len(text) <= 24:
            return text
        return text[:24]

    @classmethod
    def _infer_next_step(cls, task_contract: list[str], session_state: SessionState | None = None, user_text: str | None = None) -> str | None:
        contract = [str(item) for item in (task_contract or []) if str(item).strip()]
        anchor = getattr(session_state, 'task_anchor', {}) if session_state is not None else {}
        current_action = session_state.current_action_step() if session_state is not None and hasattr(session_state, 'current_action_step') else None
        next_action = session_state.next_action_step() if session_state is not None and hasattr(session_state, 'next_action_step') else None
        compact = re.sub(r'\s+', '', user_text or '')
        if looks_action_planning_followup(user_text or ''):
            if '具体测什么' in compact:
                return '具体测试项'
            if '先测哪个' in compact:
                return '测试优先级'
            if '测' in compact or '测试' in compact:
                return current_action or '测试目标'
            return next_action or current_action or '最小改动'
        if '为什么' in compact or '为啥' in compact:
            referent = getattr(session_state, 'referent_state', {}) if session_state is not None else {}
            bound_step = str((referent or {}).get('bound_step') or (referent or {}).get('active_target') or '').strip()
            return current_action or bound_step or '原因解释'
        if cls._is_vague_task_followup(user_text or '') and str((anchor or {}).get('pending_step') or '').strip():
            return str((anchor or {}).get('pending_step') or '').strip()
        if current_action:
            return current_action
        if len(contract) >= 2:
            return contract[1]
        if contract:
            return contract[0]
        prior = str((anchor or {}).get('pending_step') or (anchor or {}).get('next_expected_step') or '').strip()
        return prior or None

    @classmethod
    def _infer_unresolved_question(cls, user_text: str, response_mode: str, session_state: SessionState | None = None) -> str | None:
        anchor = getattr(session_state, 'task_anchor', {}) if session_state is not None else {}
        prior_question = cls._clean_anchor_text((anchor or {}).get('unresolved_question') or (anchor or {}).get('open_loop'))
        prior_goal = cls._clean_anchor_text((anchor or {}).get('last_user_goal') or (anchor or {}).get('user_goal'))
        text = cls._clean_anchor_text(user_text)
        if response_mode in {'reply_clarification', 'user_correction', 'analysis', 'task', 'debug_explain', 'system_explain'}:
            if not text:
                return prior_question or None
            if cls._is_vague_task_followup(text) and (prior_question or prior_goal):
                return prior_question or prior_goal
            return text[:120]
        if response_mode == 'ack_continuation':
            return prior_question or None
        return prior_question or None

    @classmethod
    def _infer_user_goal(cls, user_text: str, response_mode: str, session_state: SessionState | None = None) -> str | None:
        anchor = getattr(session_state, 'task_anchor', {}) if session_state is not None else {}
        prior_goal = cls._clean_anchor_text((anchor or {}).get('last_user_goal') or (anchor or {}).get('user_goal'))
        text = cls._clean_anchor_text(user_text)
        if not text:
            return prior_goal or None
        if response_mode in {'social_ack', 'phatic_short_reply', 'affective_ack', 'ack_continuation'}:
            return prior_goal or None
        if cls._is_vague_task_followup(text) and prior_goal:
            return prior_goal
        return text[:120]

    def execute_chat_turn(
        self,
        *,
        user_text: str,
        session_id: str,
        persona_id: str,
        workspace_id: str,
        requested_model: str | None,
        remember: bool,
        auto_candidate: bool,
        enable_transcript: bool,
        prefer_low_latency: bool,
        audio_input_ref: str | None = None,
        transcript_metadata: dict | None = None,
        reset_session: bool = False,
        resume_session: bool = True,
        llm_options: dict[str, Any] | None = None,
    ) -> dict:
        state: SessionState | None = None
        previous_state: SessionState | None = None
        remove_on_rollback = True
        try:
            state, routing_decision, previous_state, remove_on_rollback = self.prepare_routed_turn(
                user_text=user_text,
                session_id=session_id,
                persona_id=persona_id,
                workspace_id=workspace_id,
                requested_model=requested_model,
                enable_transcript=enable_transcript,
                prefer_low_latency=prefer_low_latency,
                reset_session=reset_session,
                resume_session=resume_session,
                streaming_enabled=False,
                input_mode='voice' if audio_input_ref else 'text',
                audio_input_ref=audio_input_ref,
            )
            result = self.orchestrator.handle_user_message(
                session_id=session_id,
                text=user_text,
                persona_id=routing_decision.resolved_persona_id,
                workspace_id=workspace_id,
                model=routing_decision.selected_model_name,
                remember=remember,
                auto_candidate=auto_candidate,
                session_state=state,
                prefer_low_latency=prefer_low_latency,
                input_mode='audio' if audio_input_ref else 'text',
                llm_options=llm_options,
            )
            transcript_written, transcript_id = self.write_transcript_for_turn(
                state=state,
                session_id=session_id,
                workspace_id=workspace_id,
                user_text=user_text,
                reply_text=result.get('reply', ''),
                routing_decision=routing_decision,
                persona_display_name=result.get('persona_display_name'),
                audio_input_ref=audio_input_ref,
                transcript_metadata=transcript_metadata,
            )
            self.persist_session_state(state)
            return self.augment_result_with_route(
                result=result,
                routing_decision=routing_decision,
                state=state,
                transcript_written=transcript_written,
                transcript_id=transcript_id,
            )
        except Exception:
            if state is not None:
                self.rollback_session_state(
                    session_id=session_id,
                    previous_state=previous_state,
                    remove_on_rollback=remove_on_rollback,
                )
            raise
