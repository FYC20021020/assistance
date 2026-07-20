from backend.app.control.response_renderer import ResponseRenderer
from backend.app.core.session_state import SessionState
from backend.app.models.router import ModelRouter
from backend.app.runtime.turn_runner import TurnRunner
from backend.app.core.router import RoutingDecision


class _DummyTranscriptStore:
    def append_turn(self, **kwargs):
        class _T:
            transcript_id = 'tx-3e'
        return _T()


def _noop(*args, **kwargs):
    return None


def _read_runtime(*args, **kwargs):
    return None, False, False, None


def test_affective_ack_resumes_social_thread_instead_of_rebalancing():
    router = ModelRouter()
    state = SessionState(session_id='s-aff', workspace_id='default', active_persona_id='companion_main')
    state.turn_count = 4
    state.set_social_residue(response_mode='social_ack', summary='坏蛋，我真的要生气了', thread_mode='affective', bid_active=True, affective_need='soft_conflict', last_assistant_act='soft_conflict', updated_turn=4)

    decision = router.route(
        user_text='嗯',
        persona_id='companion_main',
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.triggered_by == 'affective_ack_resume'
    assert decision.response_mode == 'affective_ack'


def test_action_progression_advances_for_repeated_next_step_followups():
    runner = TurnRunner(
        assistant_router=None,
        orchestrator=None,
        transcripts=_DummyTranscriptStore(),
        load_session_state=lambda *args, **kwargs: SessionState(session_id='dummy'),
        read_session_runtime=_read_runtime,
        persist_session_state=_noop,
        rollback_session_state=_noop,
        mark_session_dialogue_progress=_noop,
    )
    state = SessionState(session_id='s-plan', workspace_id='default', active_persona_id='companion_main')
    state.set_action_plan(steps=['明确当前主问题', '最小改动', '测试验证'], kind='plan', cursor=0)
    decision = RoutingDecision(
        resolved_persona_id='companion_main',
        resolved_persona_display_name='陪伴角色',
        selected_model_alias='main_assistant',
        selected_model_name='qwen3:8b',
        selected_model_tier='strong',
        route_reason='test',
        triggered_by='fresh_question_override',
        response_mode='task',
        task_contract=['明确当前主问题', '最小改动', '测试验证'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        carryover_mode='task_only',
    )
    runner._update_action_progression(state=state, user_text='那下一步呢', routing_decision=decision)
    assert state.current_action_step() == '最小改动'
    runner._update_action_progression(state=state, user_text='再然后呢', routing_decision=decision)
    assert state.current_action_step() == '测试验证'


def test_renderer_normalizes_action_surface_and_glued_terms():
    renderer = ResponseRenderer()
    rendered = renderer.render(
        persona_id='companion_main',
        base_answer='怎么突然这么简短啊？当前目标：确认short-termstate为什么优先。下一步建议：先做sessioncompaction。最小改动：补taskanchor。测试验证：看sessionnote。',
        task_mode='task',
        persona_scope='task_wrap_only',
        reasoning_tier='strong_local',
        input_mode='text',
        prefer_low_latency=True,
        context={},
        style_decision={'style_mode': 'strict', 'allow_playful_sentence': False},
    )
    assert '怎么突然这么简短' not in rendered
    assert '当前目标' not in rendered
    assert 'short-term state' in rendered
    assert 'session compaction' in rendered
    assert 'task anchor' in rendered
    assert 'session note' in rendered
