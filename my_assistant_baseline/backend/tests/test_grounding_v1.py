from backend.app.control.grounding import GroundingBuilder
from backend.app.core.session_state import SessionState
from backend.app.core.task_planner import TaskPlan


def test_grounding_builder_uses_session_facts_only():
    builder = GroundingBuilder()
    state = SessionState(session_id='s1', active_persona_id='companion_main', active_model_alias='main_assistant')
    state.set_dialogue_context(
        response_mode='analysis',
        task_contract=['结论', '问题', '方案'],
        should_use_glossary=True,
        should_be_structured=True,
        cognitive_persona_id='core',
    )
    state.bump_turn('看一下日志', reliable=True, needs_confirmation=False)
    text = builder.build(
        session_state=state,
        last_snapshot=None,
        task_plan=TaskPlan(response_mode='analysis', required_sections=['结论', '问题', '方案']),
        user_text='看一下日志，分析一下现在的问题',
    )

    assert '事实锚点' in text
    assert '当前会话 persona' in text
    assert '最近可靠用户输入' in text
    assert '优先解释已观察到的问题与修正方向' in text
