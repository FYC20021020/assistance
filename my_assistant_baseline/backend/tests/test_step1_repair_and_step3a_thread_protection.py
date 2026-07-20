from backend.app.control.turn_classifier import TurnClassifier
from backend.app.core.router import RoutingDecision
from backend.app.core.session_state import SessionState
from backend.app.models.router import ModelRouter
from backend.app.runtime.turn_runner import TurnRunner


class _DummyTranscriptStore:
    def append_turn(self, **kwargs):
        class _T:
            transcript_id = 'tx-1'
        return _T()


class _DummyRouter:
    pass


class _DummyOrchestrator:
    pass


def _noop(*args, **kwargs):
    return None


def _read_runtime(*args, **kwargs):
    return None, False, False, None


def _make_runner() -> TurnRunner:
    return TurnRunner(
        assistant_router=_DummyRouter(),
        orchestrator=_DummyOrchestrator(),
        transcripts=_DummyTranscriptStore(),
        load_session_state=lambda *args, **kwargs: SessionState(session_id='dummy'),
        read_session_runtime=_read_runtime,
        persist_session_state=_noop,
        rollback_session_state=_noop,
        mark_session_dialogue_progress=_noop,
    )


def test_turn_classifier_treats_project_followup_as_analysis_not_chat():
    classifier = TurnClassifier()
    assert classifier.infer_response_mode('展开 task anchor') == 'analysis'
    assert classifier.infer_response_mode('继续说 session compaction') == 'analysis'


def test_infer_current_topic_prefers_focus_phrase_over_generic_contract():
    topic = TurnRunner._infer_current_topic(
        '详细讲一下当前项目控制面为什么不稳',
        ['问题', '方案'],
        'analysis',
        session_state=None,
    )
    assert topic == '控制面'

    topic2 = TurnRunner._infer_current_topic(
        '讲一下 short-term state 为什么优先',
        ['问题', '方案'],
        'analysis',
        session_state=None,
    )
    assert topic2 == 'short-term state'


def test_short_technical_followup_is_rescued_back_to_task_thread():
    router = ModelRouter()
    state = SessionState(session_id='s1', workspace_id='default', active_persona_id='companion_main')
    state.set_dialogue_context(
        response_mode='analysis',
        task_contract=['short-term state', 'task anchor'],
        should_be_structured=True,
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        carryover_mode='task_only',
    )
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['short-term state', 'task anchor'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='short-term state',
        user_goal='解释 short-term state 为什么优先',
        next_expected_step='task anchor',
        anchor_strength=3,
    )
    state.append_session_note(
        topic='short-term state',
        response_mode='analysis',
        user_goal='解释 short-term state 为什么优先',
        open_loop='继续讲 task anchor',
        note='当前主线是 short-term state 优先级',
        priority=3,
        ttl=6,
        updated_turn=0,
    )
    state.turn_count = 1

    decision = router.route(
        user_text='那 session note 呢',
        persona_id='companion_main',
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.selected_alias == 'main_assistant'
    assert decision.triggered_by in {'task_thread_rescue', 'continuation_carryover', 'session_state'}
    assert decision.response_mode in {'analysis', 'factual_explain', 'reply_clarification'}


def test_phatic_reply_in_structured_thread_keeps_anchor_and_high_signal_note_only():
    runner = _make_runner()
    state = SessionState(session_id='s2', workspace_id='default', active_persona_id='companion_main')
    state.set_dialogue_context(
        response_mode='analysis',
        task_contract=['short-term state', 'task anchor'],
        should_be_structured=True,
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        carryover_mode='task_only',
    )
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['short-term state', 'task anchor'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='short-term state',
        anchor_strength=3,
    )
    state.append_session_note(
        topic='short-term state',
        response_mode='analysis',
        user_goal='解释 short-term state 为什么优先',
        open_loop='继续讲 task anchor',
        note='主线仍然是 short-term state',
        priority=3,
        ttl=6,
        updated_turn=0,
    )

    decision = RoutingDecision(
        resolved_persona_id='companion_main',
        resolved_persona_display_name='陪伴角色',
        selected_model_alias='main_assistant',
        selected_model_name='qwen3:8b',
        selected_model_tier='strong',
        route_reason='test',
        triggered_by='social_rebalance',
        response_mode='phatic_short_reply',
        task_contract=['只做轻接话'],
        reasoning_tier='lite',
        grounding_required=False,
        persona_scope='social_light',
        carryover_mode='none',
    )

    runner.write_transcript_for_turn(
        state=state,
        session_id='s2',
        workspace_id='default',
        user_text='好的',
        reply_text='好的',
        routing_decision=decision,
        persona_display_name='陪伴角色',
    )

    assert state.task_anchor.get('current_topic') == 'short-term state'
    notes = state.recent_session_notes(limit=5)
    assert all(int(item.get('priority') or 0) > 0 for item in notes)
