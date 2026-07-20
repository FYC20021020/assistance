from backend.app.core.session_state import SessionState
from backend.app.models.router import ModelRouter
from backend.app.runtime.turn_runner import TurnRunner
from backend.app.core.router import RoutingDecision


class _DummyTranscriptStore:
    def append_turn(self, **kwargs):
        class _T:
            transcript_id = 'tx-loop'
        return _T()


class _DummyRouter:
    pass


class _DummyOrchestrator:
    pass


def _noop(*args, **kwargs):
    return None


def _read_runtime(*args, **kwargs):
    return None, False, False, None


def test_social_ack_does_not_resume_old_task_anchor():
    router = ModelRouter()
    state = SessionState(session_id='loop1', workspace_id='default', active_persona_id='companion_main')
    state.turn_count = 5
    state.set_dialogue_context(
        response_mode='analysis',
        task_contract=['当前架构', '关键模块'],
        should_be_structured=True,
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        carryover_mode='task_only',
    )
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['当前架构', '关键模块'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='当前架构',
        user_goal='解释当前架构',
        anchor_strength=3,
        updated_turn=5,
    )

    decision = router.route(
        user_text='你很厉害',
        persona_id='companion_main',
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.triggered_by != 'session_state'


def test_two_social_turns_decay_task_anchor_to_clear():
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
    state = SessionState(session_id='loop2', workspace_id='default', active_persona_id='companion_main')
    state.turn_count = 3
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['当前架构', '关键模块'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='当前架构',
        anchor_strength=2,
        updated_turn=3,
    )
    decision = RoutingDecision(
        resolved_persona_id='companion_main',
        resolved_persona_display_name='陪伴角色',
        selected_model_alias='fast_persona',
        selected_model_name='qwen2.5:4b-instruct',
        selected_model_tier='fast',
        route_reason='test',
        triggered_by='social_rebalance',
        response_mode='social_ack',
        task_contract=['先接住夸奖'],
        reasoning_tier='lite',
        grounding_required=False,
        persona_scope='full_social',
        carryover_mode='none',
    )
    runner.write_transcript_for_turn(state=state, session_id='loop2', workspace_id='default', user_text='很厉害', reply_text='谢谢', routing_decision=decision, persona_display_name='陪伴角色')
    assert state.task_anchor
    runner.write_transcript_for_turn(state=state, session_id='loop2', workspace_id='default', user_text='真不错', reply_text='谢谢', routing_decision=decision, persona_display_name='陪伴角色')
    assert state.task_anchor == {}


def test_renderer_does_not_duplicate_correction_prefix():
    from backend.app.control.response_renderer import ResponseRenderer

    renderer = ResponseRenderer()
    out = renderer.render(
        persona_id='companion_main',
        base_answer='我直接改正。这里是新的说法。',
        task_mode='user_correction',
        persona_scope='task_wrap_only',
        reasoning_tier='strong_local',
        style_decision={'style_mode': 'strict'},
    )
    assert out.count('我直接改正。') == 1
