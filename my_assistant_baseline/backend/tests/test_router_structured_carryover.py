from backend.app.core.session_state import SessionState
from backend.app.models.router import ModelRouter


def test_short_turn_inherits_previous_structured_mode():
    router = ModelRouter()
    state = SessionState(session_id="s1", workspace_id="default", active_persona_id="companion_main")
    state.metadata["response_mode"] = "analysis"
    state.metadata["task_contract"] = ["当前架构", "问题", "方案"]
    state.metadata["carryover_mode"] = "task_only"

    decision = router.route(
        user_text="好的",
        persona_id="companion_main",
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.selected_alias == "main_assistant"
    assert decision.triggered_by == "ack_continuation"
    assert decision.response_mode == "ack_continuation"


def test_then_followup_inherits_previous_structured_mode():
    router = ModelRouter()
    state = SessionState(session_id="s2", workspace_id="default", active_persona_id="companion_main")
    state.set_dialogue_context(
        response_mode="analysis",
        task_contract=["当前架构", "问题", "方案"],
        should_be_structured=True,
        reasoning_tier="strong_local",
        grounding_required=False,
        persona_scope="task_wrap_only",
        carryover_mode="task_only",
    )

    decision = router.route(
        user_text="然后呢",
        persona_id="companion_main",
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.selected_alias == "main_assistant"
    assert decision.triggered_by == "continuation_carryover"
    assert decision.response_mode == "analysis"
    assert "问题" in decision.task_contract


def test_session_state_handoff_only_inherits_task_tracks_not_social_affect():
    router = ModelRouter()
    state = SessionState(session_id="s3", workspace_id="default", active_persona_id="companion_main")
    state.pending_handoff_to_main = True
    state.set_dialogue_context(
        response_mode="social_ack",
        task_contract=["接住夸奖"],
        should_be_structured=False,
        reasoning_tier="lite",
        grounding_required=False,
        persona_scope="full_social",
        carryover_mode="none",
    )

    decision = router.route(
        user_text="嗯",
        persona_id="companion_main",
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.triggered_by != "session_state"
