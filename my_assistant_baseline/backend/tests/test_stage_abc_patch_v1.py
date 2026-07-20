from backend.app.control.context_binding import bind_user_text_to_anchor, looks_weak_action_progression_request
from backend.app.core.session_state import SessionState
from backend.app.models.router import ModelRouter
from backend.app.runtime.turn_runner import TurnRunner
from backend.app.core.router import RoutingDecision


class _DummyTranscriptStore:
    def append_turn(self, **kwargs):
        class _T:
            transcript_id = 'tx-stageabc'
        return _T()


def _noop(*args, **kwargs):
    return None


def _read_runtime(*args, **kwargs):
    return None, False, False, None


def _runner() -> TurnRunner:
    return TurnRunner(
        assistant_router=None,
        orchestrator=None,
        transcripts=_DummyTranscriptStore(),
        load_session_state=lambda *args, **kwargs: SessionState(session_id='dummy'),
        read_session_runtime=_read_runtime,
        persist_session_state=_noop,
        rollback_session_state=_noop,
        mark_session_dialogue_progress=_noop,
    )


def test_referent_binding_prefers_recent_offer_over_old_anchor_topic():
    bound = bind_user_text_to_anchor(
        '来一个',
        {'current_topic': '面试准备', 'updated_turn': 8},
        current_turn=10,
        referent_state={
            'recent': [
                {'label': '没那么冷的笑话', 'kind': 'offer', 'turn': 9, 'priority': 0.98},
                {'label': '面试准备', 'kind': 'topic', 'turn': 8, 'priority': 0.6},
            ],
            'pending_offer': {'label': '没那么冷的笑话', 'kind': 'offer', 'turn': 9, 'priority': 0.98},
        },
    )
    assert bound['bound_to_anchor'] is True
    assert bound['reason'] == 'recent_referent_bound'
    assert bound['bound_text'] == '来一个没那么冷的笑话'


def test_router_turns_ack_into_recent_offer_acceptance():
    router = ModelRouter()
    state = SessionState(session_id='s-offer', workspace_id='default', active_persona_id='companion_main')
    state.turn_count = 6
    state.set_recent_referent(label='没那么冷的笑话', kind='offer', pending=True, priority=0.98)

    decision = router.route(
        user_text='可以的',
        persona_id='companion_main',
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.triggered_by == 'recent_offer_acceptance'
    assert decision.carryover_mode == 'task_only'
    assert '没那么冷的笑话' in ''.join(decision.task_contract)


def test_action_progression_understands_explicit_step_index():
    runner = _runner()
    state = SessionState(session_id='s-step', workspace_id='default', active_persona_id='companion_main')
    state.set_action_plan(steps=['先定位问题', '再做最小改动', '最后测试验证'], kind='plan', cursor=0)
    decision = RoutingDecision(
        resolved_persona_id='companion_main',
        resolved_persona_display_name='陪伴角色',
        selected_model_alias='main_assistant',
        selected_model_name='qwen3:8b',
        selected_model_tier='strong',
        route_reason='test',
        triggered_by='test',
        response_mode='task',
        task_contract=['先定位问题', '再做最小改动', '最后测试验证'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        carryover_mode='task_only',
    )
    runner._update_action_progression(state=state, user_text='第二步呢', routing_decision=decision)
    assert state.current_action_step() == '再做最小改动'


def test_infer_current_topic_can_fall_back_to_recent_referent():
    state = SessionState(session_id='s-topic', workspace_id='default', active_persona_id='companion_main')
    state.turn_count = 4
    state.set_recent_referent(label='没那么冷的笑话', kind='offer', pending=True, priority=0.98)
    inferred = TurnRunner._infer_current_topic('来一个', [], 'task_continuation', session_state=state)
    assert inferred == '没那么冷的笑话'


def test_weak_action_progression_helper_exists_and_matches():
    assert looks_weak_action_progression_request('再往后呢') is True
