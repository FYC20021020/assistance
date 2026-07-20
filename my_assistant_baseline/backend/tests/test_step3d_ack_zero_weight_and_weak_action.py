from backend.app.control.response_renderer import ResponseRenderer
from backend.app.core.session_state import SessionState
from backend.app.models.router import ModelRouter


def test_acknowledgement_turn_is_routed_as_ack_continuation_inside_task_thread():
    router = ModelRouter()
    state = SessionState(session_id="s-ack-zero", workspace_id="default", active_persona_id="companion_main")
    state.set_dialogue_context(
        response_mode="analysis",
        task_contract=["short-term state", "task anchor"],
        should_be_structured=True,
        reasoning_tier="strong_local",
        grounding_required=True,
        persona_scope="task_wrap_only",
        carryover_mode="task_only",
    )
    state.set_task_anchor(
        response_mode="analysis",
        task_contract=["short-term state", "task anchor"],
        reasoning_tier="strong_local",
        grounding_required=True,
        persona_scope="task_wrap_only",
        current_topic="short-term state",
        next_expected_step="task anchor",
        unresolved_question="展开 task anchor",
        anchor_strength=3,
        updated_turn=5,
    )
    state.turn_count = 6

    decision = router.route(
        user_text="对的",
        persona_id="companion_main",
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.triggered_by == "ack_continuation"
    assert decision.response_mode == "ack_continuation"


def test_weak_action_followup_routes_to_task_after_recent_anchor():
    router = ModelRouter()
    state = SessionState(session_id="s-weak-next", workspace_id="default", active_persona_id="companion_main")
    state.set_dialogue_context(
        response_mode="analysis",
        task_contract=["short-term state", "session compaction"],
        should_be_structured=True,
        reasoning_tier="strong_local",
        grounding_required=True,
        persona_scope="task_wrap_only",
        carryover_mode="task_only",
    )
    state.set_task_anchor(
        response_mode="analysis",
        task_contract=["short-term state", "session compaction"],
        reasoning_tier="strong_local",
        grounding_required=True,
        persona_scope="task_wrap_only",
        current_topic="session compaction",
        next_expected_step="最小改动",
        unresolved_question="继续说 session compaction",
        anchor_strength=3,
        updated_turn=8,
    )
    state.turn_count = 9

    decision = router.route(
        user_text="那下一步呢",
        persona_id="companion_main",
        requested_model=None,
        session_state=state,
        prefer_low_latency=True,
    )

    assert decision.selected_alias == "main_assistant"
    assert decision.triggered_by in {"fresh_question_override", "task_thread_rescue"}
    assert decision.response_mode == "task"


def test_renderer_removes_ack_prefix_and_action_headings_from_task_reply():
    renderer = ResponseRenderer()
    rendered = renderer.render(
        persona_id="companion_main",
        base_answer="对的，当前目标：明确下一步操作方向。下一步建议：先补 short-term state。最小改动：增加一个轻量状态模块。测试验证：先测状态持久化与恢复。",
        task_mode="task",
        persona_scope="task_wrap_only",
        reasoning_tier="strong_local",
        input_mode="text",
        prefer_low_latency=True,
        context={},
        style_decision={"style_mode": "strict", "allow_playful_sentence": False},
    )
    assert not rendered.startswith("对的")
    assert "当前目标" not in rendered
    assert "下一步建议" not in rendered
    assert "最小改动" not in rendered
    assert "测试验证" not in rendered
    assert "short-term state" in rendered
