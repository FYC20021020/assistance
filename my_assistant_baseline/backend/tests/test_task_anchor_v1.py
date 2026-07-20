from backend.app.core.session_state import SessionState
from backend.app.models.router import ModelRouter
from backend.app.runtime.turn_runner import TurnRunner
from backend.app.core.router import RoutingDecision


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


def test_short_task_followup_resumes_from_task_anchor_simple_explain():
    router = ModelRouter()
    state = SessionState(session_id='s1', workspace_id='default', active_persona_id='companion_main')
    state.set_dialogue_context(
        response_mode='analysis',
        task_contract=['当前架构', '关键模块', '当前问题'],
        should_be_structured=True,
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        carryover_mode='task_only',
    )
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['当前架构', '关键模块', '当前问题'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='当前架构',
        user_goal='解释当前架构',
        next_expected_step='关键模块',
        anchor_strength=3,
    )

    decision = router.route(
        user_text='简单讲一下',
        persona_id='companion_main',
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.selected_alias == 'main_assistant'
    assert decision.triggered_by in {'session_state', 'correction_mode'}
    assert decision.response_mode in {'analysis', 'reply_clarification'}


def test_short_topic_reference_resumes_task_anchor_instead_of_companion_default():
    router = ModelRouter()
    state = SessionState(session_id='s2', workspace_id='default', active_persona_id='companion_main')
    state.set_dialogue_context(
        response_mode='task',
        task_contract=['项目', '预期目标', '下一步'],
        should_be_structured=True,
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        carryover_mode='task_only',
    )
    state.set_task_anchor(
        response_mode='task',
        task_contract=['项目', '预期目标', '下一步'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='项目',
        user_goal='继续聊项目',
        next_expected_step='预期目标',
        anchor_strength=3,
    )

    decision = router.route(
        user_text='项目',
        persona_id='companion_main',
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.selected_alias == 'main_assistant'
    assert decision.triggered_by in {'session_state', 'correction_mode'}
    assert decision.response_mode in {'task', 'reply_clarification'}


def test_phatic_reply_does_not_clear_existing_task_anchor():
    runner = TurnRunner(
        assistant_router=_DummyRouter(),
        orchestrator=_DummyOrchestrator(),
        transcripts=_DummyTranscriptStore(),
        load_session_state=lambda *args, **kwargs: SessionState(session_id='dummy'),
        read_session_runtime=_read_runtime,
        persist_session_state=_noop,
        rollback_session_state=_noop,
        mark_session_dialogue_progress=_noop,
    )
    state = SessionState(session_id='s3', workspace_id='default', active_persona_id='companion_main')
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['当前架构', '关键模块'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='当前架构',
        anchor_strength=3,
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
        session_id='s3',
        workspace_id='default',
        user_text='嗯',
        reply_text='好的',
        routing_decision=decision,
        persona_display_name='陪伴角色',
    )

    assert state.task_anchor.get('current_topic') == '当前架构'
    assert state.social_residue == {}
