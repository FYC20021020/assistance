from backend.app.core.session_state import SessionState
from backend.app.models.router import ModelRouter


def test_explicit_new_topic_blocks_stale_task_anchor_resume():
    router = ModelRouter()
    state = SessionState(session_id='tg-1', workspace_id='default', active_persona_id='companion_main')
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['当前架构', '关键模块'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='当前架构',
        anchor_strength=3,
    )
    state.set_active_topic(topic='当前架构', topic_class='technical', source='test')

    decision = router.route(
        user_text='养猫怎么养',
        persona_id='companion_main',
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.triggered_by != 'session_state'
    assert decision.topic_hygiene_action == 'switch'
    assert decision.topic_hygiene_topic == '养猫'


def test_social_feedback_is_style_only_and_does_not_resume_anchor():
    router = ModelRouter()
    state = SessionState(session_id='tg-2', workspace_id='default', active_persona_id='companion_main')
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['当前架构', '关键模块'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='当前架构',
        anchor_strength=3,
    )
    state.set_active_topic(topic='当前架构', topic_class='technical', source='test')

    decision = router.route(
        user_text='你真的很棒',
        persona_id='companion_main',
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.topic_hygiene_action == 'style_only'
    assert decision.triggered_by == 'social_rebalance'


def test_session_reset_signal_clears_topic_and_anchor_context():
    router = ModelRouter()
    state = SessionState(session_id='tg-3', workspace_id='default', active_persona_id='companion_main')
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['当前架构', '关键模块'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='当前架构',
        anchor_strength=3,
    )
    state.set_active_topic(topic='当前架构', topic_class='technical', source='test')
    state.set_social_residue(response_mode='social_ack', summary='夸奖')

    decision = router.route(
        user_text='换个话题',
        persona_id='companion_main',
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.topic_hygiene_action == 'reset'
    assert state.task_anchor == {}
    assert state.social_residue == {}
    assert state.topic_registry.get('active') == {}
