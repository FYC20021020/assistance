from backend.app.control.response_renderer import ResponseRenderer, extract_task_core
from backend.app.models.router import ModelRouter
from backend.app.core.session_state import SessionState


def test_extract_task_core_strips_meta_speculation_but_keeps_core_answer():
    text = '好，我直接按正题给你拆。你突然问这个,是不是觉得我刚才说得不够详细?不过没关系,我来认真说说。结论:当前语音助手架构是基于模块化设计。'
    core = extract_task_core(reply_text=text, required_sections=['当前架构'])
    assert '是不是觉得我刚才说得不够详细' not in core
    assert '不过没关系' not in core
    assert '当前语音助手架构是基于模块化设计' in core
    assert '结论' not in core


def test_response_renderer_keeps_persona_but_does_not_add_long_meta_prefixes():
    renderer = ResponseRenderer()
    rendered = renderer.render(
        persona_id='companion_main',
        base_answer='你突然问这个,是不是觉得我刚才说得不够详细?结论：当前架构分为语音输入输出、路由和记忆。',
        task_mode='analysis',
        persona_scope='task_wrap_only',
        reasoning_tier='strong_local',
        input_mode='text',
        prefer_low_latency=True,
        context={},
        style_decision={'style_mode': 'strict', 'allow_playful_sentence': False},
    )
    assert '是不是觉得我刚才说得不够详细' not in rendered
    assert not rendered.startswith('我直接说重点')
    assert rendered.startswith('当前架构')
    assert '当前架构' in rendered
    assert '结论' not in rendered


def test_short_task_feedback_does_not_fall_back_to_companion_default_main():
    router = ModelRouter()
    state = SessionState(session_id='s1', workspace_id='default', active_persona_id='companion_main')
    decision = router.route(
        user_text='说清楚',
        persona_id='companion_main',
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )
    assert decision.triggered_by in {'correction_mode', 'response_mode_heuristic'}
    assert decision.response_mode in {'user_correction', 'reply_clarification'}
    assert decision.selected_alias == 'main_assistant'
