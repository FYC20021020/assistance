from backend.app.control.grounding import GroundingBuilder
from backend.app.control.turn_classifier import TurnClassifier
from backend.app.core.task_planner import TaskPlanner
from backend.app.core.session_state import SessionState


def test_architecture_question_enters_system_explain():
    classifier = TurnClassifier()
    assert classifier.infer_response_mode('你帮我解释一下现在的文件架构吧，按 backend/app 讲') == 'system_explain'


def test_task_planner_uses_architecture_sections():
    planner = TaskPlanner()
    plan = planner.build_plan('解释一下现在的 backend/app 文件架构')
    assert plan.response_mode == 'system_explain'
    assert '真实目录快照' in plan.required_sections


def test_grounding_includes_real_app_tree_snapshot():
    planner = TaskPlanner()
    plan = planner.build_plan('解释一下现在的 backend/app 文件架构')
    state = SessionState(session_id='s1', workspace_id='default')
    state.set_dialogue_context(response_mode=plan.response_mode, task_contract=plan.required_sections, should_use_glossary=True, should_be_structured=True)
    block = GroundingBuilder().build(session_state=state, last_snapshot=None, task_plan=plan, user_text='解释一下现在的 backend/app 文件架构')
    assert 'backend/app 真实目录快照' in block
    assert 'audio/' in block
    assert 'core/' in block
