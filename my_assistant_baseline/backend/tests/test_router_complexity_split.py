from backend.app.models.router import ModelRouter


def test_complexity_routing_is_not_treated_as_explicit_main_trigger():
    router = ModelRouter()
    decision = router.route(
        user_text="请详细说明当前系统的 transcript、session state 和 persona registry 是怎么一起工作的，并给出架构分析与改造方案。",
        persona_id="companion_main",
        requested_model=None,
        session_state=None,
        prefer_low_latency=False,
    )

    assert decision.selected_alias == "main_assistant"
    assert decision.triggered_by in {"complexity_heuristic", "response_mode_heuristic"}
    assert decision.should_handoff_to_main is True
    assert decision.response_mode == "analysis"
    assert "当前架构" in decision.task_contract



def test_4b_8b_glossary_phrase_does_not_false_trigger_slash_command():
    router = ModelRouter()
    decision = router.route(
        user_text="请解释本项目里的 4B/8B 路由机制，不要按硬件通信协议解释。",
        persona_id="core",
        requested_model=None,
        session_state=None,
        prefer_low_latency=False,
    )

    assert decision.selected_alias == "main_assistant"
    assert decision.triggered_by in {"complexity_heuristic", "persona_default_main", "response_mode_heuristic"}
    assert decision.triggered_by != "explicit_trigger"


def test_core_persona_can_default_to_main_without_explicit_command():
    router = ModelRouter()
    decision = router.route(
        user_text="帮我看看这个设计是否合理。",
        persona_id="core",
        requested_model=None,
        session_state=None,
        prefer_low_latency=False,
    )

    assert decision.selected_alias == "main_assistant"
    assert decision.triggered_by in {"complexity_heuristic", "persona_default_main", "response_mode_heuristic"}
