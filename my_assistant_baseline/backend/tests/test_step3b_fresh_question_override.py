from backend.app.control.turn_classifier import TurnClassifier
from backend.app.core.session_state import SessionState
from backend.app.models.router import ModelRouter
from backend.app.runtime.turn_runner import TurnRunner


def test_action_planning_phrase_is_task_not_analysis():
    classifier = TurnClassifier()
    assert classifier.infer_response_mode('如果下一步补代码先动哪块') == 'task'
    assert classifier.infer_response_mode('先跑哪些测试') == 'task'


def test_router_fresh_question_override_supersedes_previous_open_loop():
    router = ModelRouter()
    state = SessionState(session_id='s-fresh', workspace_id='default', active_persona_id='companion_main')
    state.set_dialogue_context(
        response_mode='analysis',
        task_contract=['task anchor', 'session compaction'],
        should_be_structured=True,
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        carryover_mode='task_only',
    )
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['task anchor', 'session compaction'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='task anchor',
        user_goal='解释 task anchor 和 session compaction',
        next_expected_step='session compaction',
        unresolved_question='最容易做坏的点是什么',
        anchor_strength=3,
        updated_turn=8,
    )
    state.append_session_note(
        topic='task anchor',
        response_mode='analysis',
        user_goal='解释 task anchor 和 session compaction',
        open_loop='最容易做坏的点是什么',
        note='上一问还在讲最容易做坏的点',
        priority=0.95,
        ttl=8,
        updated_turn=8,
    )
    state.turn_count = 9

    decision = router.route(
        user_text='如果下一步补代码先动哪块',
        persona_id='companion_main',
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.selected_alias == 'main_assistant'
    assert decision.triggered_by == 'fresh_question_override'
    assert decision.response_mode == 'task'
    assert decision.carryover_mode == 'task_only'


def test_infer_current_topic_keeps_prior_topic_for_action_planning_question():
    state = SessionState(session_id='s-topic', workspace_id='default', active_persona_id='companion_main')
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['控制面', '下一步'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='控制面',
        next_expected_step='下一步',
        anchor_strength=3,
    )
    assert TurnRunner._infer_current_topic('如果下一步补代码先动哪块', ['问题', '方案'], 'task', session_state=state) == '控制面'
    assert TurnRunner._infer_next_step(['问题', '方案'], session_state=state, user_text='如果下一步补代码先动哪块') == '最小改动'


def test_phatic_ack_words_are_short_replies():
    classifier = TurnClassifier()
    assert classifier.infer_response_mode('对的') == 'phatic_short_reply'
    assert classifier.infer_response_mode('没错') == 'phatic_short_reply'
