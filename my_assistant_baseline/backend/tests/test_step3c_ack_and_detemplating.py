from backend.app.control.response_renderer import ResponseRenderer, extract_task_core
from backend.app.control.turn_classifier import TurnClassifier
from backend.app.core.session_state import SessionState
from backend.app.models.router import ModelRouter


def test_extract_task_core_removes_problem_solution_scaffold_and_renderer_prefixes():
    text = '好，我按块说。问题：当前控制面不稳。方案：先收紧线程状态，再补测试。'
    core = extract_task_core(reply_text=text, required_sections=['当前目标', '下一步建议'])
    assert '我按块说' not in core
    assert '问题：' not in core
    assert '方案：' not in core
    assert '当前控制面不稳' in core
    assert '先收紧线程状态' in core


def test_response_renderer_task_wrap_is_not_mechanical_by_default():
    renderer = ResponseRenderer()
    rendered = renderer.render(
        persona_id='companion_main',
        base_answer='问题：当前控制面不稳。方案：先收紧线程状态，再补测试。',
        task_mode='analysis',
        persona_scope='task_wrap_only',
        reasoning_tier='strong_local',
        input_mode='text',
        prefer_low_latency=True,
        context={},
        style_decision={'style_mode': 'strict', 'allow_playful_sentence': False},
    )
    assert not rendered.startswith('好，我按块说')
    assert '问题：' not in rendered
    assert '方案：' not in rendered
    assert '当前控制面不稳' in rendered


def test_acknowledgement_words_classify_as_phatic_short_reply():
    classifier = TurnClassifier()
    assert classifier.infer_response_mode('对的') == 'phatic_short_reply'
    assert classifier.infer_response_mode('没错') == 'phatic_short_reply'


def test_weak_action_followup_after_ack_still_routes_to_main_task_thread():
    router = ModelRouter()
    state = SessionState(session_id='s-ack', workspace_id='default', active_persona_id='companion_main')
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
        current_topic='short-term state',
        user_goal='解释 short-term state 与 task anchor',
        next_expected_step='最小改动',
        unresolved_question='那下一步呢',
        anchor_strength=3,
        updated_turn=6,
    )
    state.turn_count = 7

    decision = router.route(
        user_text='那下一步呢',
        persona_id='companion_main',
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.selected_alias == 'main_assistant'
    assert decision.triggered_by in {'fresh_question_override', 'task_thread_rescue'}
    assert decision.response_mode == 'task'
