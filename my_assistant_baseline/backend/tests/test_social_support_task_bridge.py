from backend.app.control.turn_state_parser import TurnStateParser
from backend.app.core.session_state import SessionState
from backend.app.core.task_planner import TaskPlanner
from backend.app.models.router import ModelRouter


def test_parser_detects_requested_humor_relief_without_forcing_task_mode() -> None:
    parser = TurnStateParser()
    state = parser.parse('给我讲个笑话吧')
    assert state.requested_assistant_act == 'humor_relief'
    assert state.response_mode == 'chat'
    assert state.user_intent in {'social_ack', 'chat'}


def test_task_planner_builds_chat_level_social_act_plan() -> None:
    planner = TaskPlanner()
    plan = planner.build_plan('给我讲个笑话吧', response_mode='chat')
    assert plan.assistant_act == 'humor_relief'
    assert plan.contract_name == 'chat_humor_relief'
    assert '笑点' in ''.join(plan.required_sections)


def test_task_planner_pivots_negative_career_chat_to_practical_support() -> None:
    planner = TaskPlanner()
    plan = planner.build_plan('我最近在找工作，有点焦虑', response_mode='chat')
    assert plan.assistant_act == 'practical_support'
    assert plan.contract_name == 'chat_practical_support'
    assert any('下一步' in item for item in plan.required_sections)


def test_router_suppresses_affective_ack_on_practical_shift_turn() -> None:
    router = ModelRouter()
    session = SessionState(session_id='demo')
    session.turn_count = 8
    session.set_social_residue(
        response_mode='chat',
        thread_mode='affective',
        bid_active=True,
        updated_turn=7,
    )
    session.set_latest_turn_state({
        'response_mode': 'chat',
        'user_intent': 'chat',
        'task_anchor': {'topic': 'work'},
    })
    assert router._should_affective_ack(session_state=session, text='我最近在找工作，有点焦虑') is False
