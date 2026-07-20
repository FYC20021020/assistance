from backend.app.core.router import RoutingDecision
from backend.app.core.session_state import SessionState
from backend.app.runtime.turn_runner import TurnRunner


class _DummyTranscriptStore:
    def append_turn(self, **kwargs):
        class _T:
            transcript_id = 'tx-step-b'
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


def _task_decision(response_mode: str = 'task') -> RoutingDecision:
    return RoutingDecision(
        resolved_persona_id='companion_main',
        resolved_persona_display_name='陪伴角色',
        selected_model_alias='main_assistant',
        selected_model_name='qwen3:8b',
        selected_model_tier='strong',
        route_reason='test',
        triggered_by='session_state',
        response_mode=response_mode,
        task_contract=['short-term state', 'task anchor', 'action stack'],
        reasoning_tier='strong_local',
        grounding_required=False,
        persona_scope='task_wrap_only',
        carryover_mode='task_only',
    )


def test_expand_can_extract_explicit_topic_name():
    state = SessionState(session_id='sb1', workspace_id='default', active_persona_id='companion_main')
    state.set_task_anchor(response_mode='task', current_topic='short-term state')

    topic = TurnRunner._infer_current_topic(
        '展开 task anchor',
        ['short-term state', 'task anchor'],
        'task',
        session_state=state,
    )

    assert topic == 'task anchor'


def test_vague_followup_reuses_prior_goal_and_open_loop_when_writing_anchor():
    runner = _make_runner()
    state = SessionState(session_id='sb2', workspace_id='default', active_persona_id='companion_main')
    state.set_task_anchor(
        response_mode='task',
        task_contract=['short-term state', 'task anchor', 'action stack'],
        current_topic='short-term state',
        open_loop='如果下一步补代码先动哪块',
        unresolved_question='如果下一步补代码先动哪块',
        user_goal='如果下一步补代码先动哪块',
        next_expected_step='最小改动',
        answer_depth='structured',
        anchor_strength=3,
    )

    runner.write_transcript_for_turn(
        state=state,
        session_id='sb2',
        workspace_id='default',
        user_text='那下一步呢',
        reply_text='先动 short-term state，再补 task anchor。',
        routing_decision=_task_decision('task'),
        persona_display_name='陪伴角色',
    )

    assert state.task_anchor.get('current_topic') == 'short-term state'
    assert state.task_anchor.get('user_goal') == '如果下一步补代码先动哪块'
    assert state.task_anchor.get('last_user_goal') == '如果下一步补代码先动哪块'
    assert state.task_anchor.get('unresolved_question') == '如果下一步补代码先动哪块'
    assert state.task_anchor.get('open_loop') == '如果下一步补代码先动哪块'
    assert state.task_anchor.get('answer_depth') == 'structured'


def test_generic_task_followup_keeps_previous_answer_depth():
    state = SessionState(session_id='sb3', workspace_id='default', active_persona_id='companion_main')
    state.set_task_anchor(response_mode='task', answer_depth='detailed', current_topic='task anchor')

    depth = TurnRunner._infer_answer_depth('那下一步呢', 'task', session_state=state)

    assert depth == 'detailed'


def test_action_followup_uses_reason_explain_step_for_why_question():
    state = SessionState(session_id='sb4', workspace_id='default', active_persona_id='companion_main')
    state.set_task_anchor(response_mode='task', next_expected_step='最小改动', current_topic='short-term state')

    next_step = TurnRunner._infer_next_step(['short-term state', 'task anchor'], session_state=state, user_text='为什么')

    assert next_step == '原因解释'
