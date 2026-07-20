from backend.app.core.session_state import SessionState
from backend.app.models.router import ModelRouter


def test_social_turns_decay_anchor_and_block_resume():
    state = SessionState(session_id='s1', workspace_id='default', active_persona_id='companion_main')
    state.turn_count = 5
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['当前架构'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='当前架构',
        anchor_strength=3,
        updated_turn=5,
    )
    state.weaken_task_anchor(clear_after=2)
    assert state.task_anchor.get('current_topic') == '当前架构'
    state.weaken_task_anchor(clear_after=2)
    assert state.task_anchor == {}


def test_repeated_reply_pattern_activates_loop_guard():
    state = SessionState(session_id='s2')
    state.turn_count = 10
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['鲸鱼'],
        current_topic='鲸鱼',
        anchor_strength=3,
        updated_turn=10,
    )
    state.note_reply_pattern('同一段回复', response_mode='chat')
    state.note_reply_pattern('同一段回复', response_mode='chat')
    assert state.should_block_anchor_resume() is True
    assert state.task_anchor == {}


def test_router_does_not_resume_on_generic_short_praise_after_old_anchor():
    state = SessionState(session_id='s3', workspace_id='default', active_persona_id='companion_main')
    state.turn_count = 8
    state.set_dialogue_context(
        response_mode='analysis',
        task_contract=['当前架构'],
        should_be_structured=True,
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        carryover_mode='task_only',
    )
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['当前架构'],
        current_topic='当前架构',
        anchor_strength=3,
        updated_turn=8,
    )
    state.weaken_task_anchor(clear_after=2)
    router = ModelRouter()
    decision = router.route(user_text='你很厉害', persona_id='companion_main', session_state=state, prefer_low_latency=True)
    assert decision.triggered_by != 'session_state'
