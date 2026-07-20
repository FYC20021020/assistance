from __future__ import annotations

from backend.app.audio.confirmation import determine_confirmation_decision
from backend.app.audio.stt_adapter import STTResult
from backend.app.control.turn_classifier import TurnClassifier
from backend.app.core.session_state import SessionState
from backend.app.core.task_planner import TaskPlanner
from backend.app.models.router import ModelRouter
from backend.app.runtime.turn_runner import TurnRunner


def test_turn_classifier_detects_factual_explain_for_topic_intro() -> None:
    classifier = TurnClassifier()
    contract = classifier.build_contract('你能给我介绍一下鲸鱼吗')
    assert contract.response_mode == 'factual_explain'
    assert contract.grounding_required is True


def test_task_planner_builds_factual_explain_plan() -> None:
    planner = TaskPlanner()
    plan = planner.build(text='你能给我介绍一下鲸鱼吗')
    assert plan.response_mode == 'factual_explain'
    assert '围绕“鲸鱼”直接说明' in ' '.join(plan.required_sections)


def test_router_binds_generic_plan_followup_back_to_recent_factual_anchor() -> None:
    state = SessionState(session_id='s')
    state.turn_count = 12
    state.set_dialogue_context(
        response_mode='factual_explain',
        task_contract=['围绕“鲸鱼”直接说明'],
        should_use_glossary=True,
        should_be_structured=True,
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        carryover_mode='task_only',
    )
    state.set_task_anchor(
        response_mode='factual_explain',
        task_contract=['围绕“鲸鱼”直接说明'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='鲸鱼',
        user_goal='介绍一下鲸鱼',
        open_loop='用户接下来可能会追问能不能养、怎么养',
        anchor_strength=3,
        updated_turn=12,
        intent='topic_explain',
        entities=['鲸鱼'],
    )
    router = ModelRouter()
    decision = router.route(user_text='那鲸鱼能养吗', persona_id='companion_main', session_state=state)
    assert decision.response_mode == 'factual_explain'
    assert decision.carryover_mode == 'task_only'


def test_turn_runner_uses_previous_anchor_topic_for_generic_factual_followup() -> None:
    state = SessionState(session_id='s')
    state.turn_count = 3
    state.set_task_anchor(
        response_mode='factual_explain',
        task_contract=['围绕“鲸鱼”直接说明'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='鲸鱼',
        user_goal='介绍一下鲸鱼',
        open_loop='继续围绕鲸鱼回答',
        anchor_strength=2,
        updated_turn=3,
        intent='topic_explain',
        entities=['鲸鱼'],
    )
    runner = TurnRunner.__new__(TurnRunner)
    assert runner._infer_current_topic(user_text='那鲸鱼能养吗', response_mode='factual_explain', task_contract=[], session_state=state) == '鲸鱼'


def test_anchor_topic_mismatch_soft_confirms_medium_confidence_followup() -> None:
    stt = STTResult(
        text='把鲜鱼当宠物养',
        engine='faster_whisper',
        model_name='small',
        confidence=0.74,
        metadata={'confidence_band': 'medium'},
    )
    decision = determine_confirmation_decision(stt, anchor_topic='鲸鱼')
    assert decision.needs_confirmation is True
    assert decision.confirmation_mode == 'soft_confirm'
