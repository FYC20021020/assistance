from backend.app.control.response_renderer import ResponseRenderer
from backend.app.core.session_state import SessionState
from backend.app.models.router import ModelRouter


def _make_task_state() -> SessionState:
    state = SessionState(session_id='soft-1', workspace_id='default', active_persona_id='companion_main')
    state.set_task_anchor(
        response_mode='system_explain',
        task_contract=['文件架构', '真实目录结构'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='文件架构',
        anchor_strength=3,
    )
    state.set_active_topic(topic='文件架构', topic_class='technical', source='test')
    state.set_dialogue_context(
        response_mode='system_explain',
        task_contract=['文件架构', '真实目录结构'],
        should_use_glossary=True,
        should_be_structured=True,
        carryover_mode='task_only',
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
    )
    return state


def test_soft_followup_keeps_task_thread_alive():
    router = ModelRouter()
    state = _make_task_state()

    decision = router.route(
        user_text='你继续',
        persona_id='companion_main',
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.selected_alias == 'main_assistant'
    assert decision.triggered_by in {'continuation_carryover', 'session_state', 'task_anchor_soft_resume'}
    assert decision.topic_hygiene_action in {'continue', 'soft_continue', 'none'}


def test_task_wrap_renderer_keeps_light_persona_without_fixed_phrase():
    renderer = ResponseRenderer()
    rendered = renderer.render(
        persona_id='companion_main',
        base_answer='当前架构主要由语音、控制、记忆和模型几个部分组成。',
        task_mode='analysis',
        persona_scope='task_wrap_only',
        reasoning_tier='strong_local',
        input_mode='text',
        prefer_low_latency=True,
        context={},
        style_decision={'style_mode': 'strict', 'allow_playful_sentence': False},
    )

    assert '我直接说重点' not in rendered
    assert '当前架构' in rendered
    assert rendered.startswith('当前架构')
