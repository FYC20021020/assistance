from backend.app.core.session_state import SessionState
from backend.app.core.router import RoutingDecision, AssistantRouter
from backend.app.models.router import ModelRouter
from backend.app.persona.registry import PersonaRegistry


def test_session_state_domains_stay_in_sync_with_route_updates():
    state = SessionState(session_id="s1")
    router = AssistantRouter(persona_registry=PersonaRegistry("data/personas", "data/voices"), model_router=ModelRouter())
    decision = RoutingDecision(
        resolved_persona_id="core",
        resolved_persona_display_name="主助手",
        selected_model_alias="main_assistant",
        selected_model_name="qwen3:8b",
        selected_model_tier="strong",
        should_handoff_to_main=True,
        response_mode="analysis",
        task_contract=["结论", "问题", "方案"],
        should_use_glossary=True,
        should_be_structured=True,
        cognitive_persona_id="core",
        reasoning_tier="strong_local",
        grounding_required=True,
        persona_scope="task_wrap_only",
        carryover_mode="task_only",
        route_reason="unit-test",
        triggered_by="test",
    )

    router.apply_to_state(decision, state)

    assert state.response_mode == "analysis"
    assert state.task_contract == ["结论", "问题", "方案"]
    assert state.dialogue_state["should_be_structured"] is True
    assert state.dialogue_state["reasoning_tier"] == "strong_local"
    assert state.dialogue_state["grounding_required"] is True
    assert state.dialogue_state["persona_scope"] == "task_wrap_only"
    assert state.dialogue_state["carryover_mode"] == "task_only"
    assert state.persona_state["active_model_alias"] == "main_assistant"
    assert state.metadata["response_mode"] == "analysis"
    assert state.metadata["reasoning_tier"] == "strong_local"


def test_session_state_bump_turn_updates_input_state():
    state = SessionState(session_id="s2")
    state.bump_turn("这句可能不太稳", reliable=False, needs_confirmation=True)
    assert state.input_state["last_user_text"] == "这句可能不太稳"
    assert state.input_state["last_turn_was_low_confidence"] is True
    assert state.input_state["last_turn_needs_confirmation"] is True


def test_session_state_defaults_do_not_inherit_social_affect_as_task_carryover():
    state = SessionState(session_id="s3")
    assert state.carryover_mode == "none"
    assert state.persona_scope == "full_social"
