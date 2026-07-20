from backend.app.core.router import RoutingDecision
from backend.app.core.session_state import SessionState
from backend.app.models.router import ModelRouter
from backend.app.runtime.turn_runner import TurnRunner


class _DummyTranscriptStore:
    def append_turn(self, **kwargs):
        class _T:
            transcript_id = 'tx-step-chain'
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
        task_contract=['referent state', '最小改动', '测试验证'],
        reasoning_tier='strong_local',
        grounding_required=False,
        persona_scope='task_wrap_only',
        carryover_mode='task_only',
    )


def test_turn_runner_implicit_referent_reuses_previous_topic():
    state = SessionState(session_id='sr1', workspace_id='default', active_persona_id='companion_main')
    state.set_task_anchor(response_mode='task', current_topic='referent state', next_expected_step='最小改动')
    state.set_referent_state(active_actor='user', active_target='最小改动', active_subject_type='step', topic='referent state', bound_step='最小改动', confidence=0.9)

    topic = TurnRunner._infer_current_topic('那这个怎么改', ['referent state', '最小改动'], 'task', session_state=state)

    assert topic == 'referent state'


def test_turn_runner_step_chain_uses_pending_step_for_next_followup_and_focus_step_for_drilldown():
    state = SessionState(session_id='sr2', workspace_id='default', active_persona_id='companion_main')
    state.set_task_anchor(response_mode='task', current_topic='referent state', next_expected_step='最小改动')
    state.set_action_plan(steps=['明确当前主问题', '最小改动', '测试验证'], kind='plan', cursor=0)

    next_step = TurnRunner._infer_next_step(['referent state', '最小改动', '测试验证'], session_state=state, user_text='那下一步呢')
    assert next_step == '最小改动'

    state.advance_action_plan()
    drill_step = TurnRunner._infer_next_step(['referent state', '最小改动', '测试验证'], session_state=state, user_text='为什么')
    assert drill_step == '最小改动'


def test_write_transcript_updates_referent_and_action_focus_after_followup():
    runner = _make_runner()
    state = SessionState(session_id='sr3', workspace_id='default', active_persona_id='companion_main')
    state.set_task_anchor(
        response_mode='task',
        task_contract=['referent state', '最小改动', '测试验证'],
        current_topic='referent state',
        next_expected_step='最小改动',
        user_goal='给出补丁计划',
        unresolved_question='给出补丁计划',
        anchor_strength=3,
    )
    state.set_action_plan(steps=['明确当前主问题', '最小改动', '测试验证'], kind='plan', cursor=0)

    runner.write_transcript_for_turn(
        state=state,
        session_id='sr3',
        workspace_id='default',
        user_text='那下一步呢',
        reply_text='下一步先做 referent state，再补 procedural step chain。',
        routing_decision=_task_decision('task'),
        persona_display_name='陪伴角色',
    )

    action_state = state.action_plan_state
    referent_state = state.referent_state
    assert action_state.get('focus_step') == '最小改动'
    assert action_state.get('pending_step') == '测试验证'
    assert referent_state.get('active_target') == '最小改动'
    assert referent_state.get('topic') == 'referent state'


def test_router_subjectless_step_followup_stays_in_task_thread():
    router = ModelRouter()
    state = SessionState(session_id='sr4', workspace_id='default', active_persona_id='companion_main')
    state.turn_count = 8
    state.set_dialogue_context(
        response_mode='analysis',
        task_contract=['referent state', '最小改动', '测试验证'],
        should_be_structured=True,
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        carryover_mode='task_only',
    )
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['referent state', '最小改动', '测试验证'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='referent state',
        next_expected_step='最小改动',
        anchor_strength=3,
        updated_turn=8,
    )
    state.set_action_plan(steps=['明确当前主问题', '最小改动', '测试验证'], kind='plan', cursor=1)
    state.set_referent_state(active_actor='user', active_target='最小改动', active_subject_type='step', topic='referent state', bound_step='最小改动', confidence=0.92, updated_turn=8)

    decision = router.route(
        user_text='那这个怎么改',
        persona_id='companion_main',
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.selected_alias == 'main_assistant'
    assert decision.triggered_by in {'session_state', 'task_thread_rescue'}
    assert decision.carryover_mode == 'task_only'
