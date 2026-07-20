from types import SimpleNamespace

import backend.app.main as main_module
from backend.app.core.orchestrator import PreparedTurn
from backend.app.core.persona_guard import PersonaGuard
from backend.app.persona.baseline_registry import PersonaBaselineRegistry


def test_baseline_registry_loads_companion_main():
    registry = PersonaBaselineRegistry(main_module.persona_registry.persona_dir)
    baseline = registry.get_baseline("companion_main")
    assert baseline is not None
    assert baseline.persona_id == "companion_main"
    assert baseline.baseline_version == "0.3.8.5"
    assert "轻微傲娇" in baseline.summary


def test_persona_guard_marks_meta_reply_as_replace():
    guard = PersonaGuard(PersonaBaselineRegistry(main_module.persona_registry.persona_dir))
    report = guard.evaluate(
        persona_id="companion_main",
        user_text="你怎么样了",
        reply_text="首先，用户说：你怎么样了。这是最近会话摘要。",
    )
    assert report.action == "replace"
    assert "meta_reply" in report.flags
    assert report.severity in {"high", "critical"}


def test_finalize_turn_replaces_companion_meta_reply_with_rescue(monkeypatch):
    prepared = PreparedTurn(
        session_id="guard-s1",
        text="你怎么样了",
        persona_id="companion_main",
        workspace_id="default",
        model_name="qwen3:8b",
        persona_profile=SimpleNamespace(display_name="陪伴角色", voice_profile=None),
        assessment=SimpleNamespace(level=SimpleNamespace(value="SHAREABLE")),
        request_event=SimpleNamespace(event_id="evt-guard-1"),
        user_envelope_hash="hash-1",
        last_snapshot=None,
        used_memories=[],
        recent_transcript_items_used=0,
        glossary_terms_used=[],
        messages=[{"role": "user", "content": "你怎么样了"}],
        prefer_low_latency=True,
        input_mode="text",
        session_state=None,
    )

    result = main_module.orchestrator.finalize_turn(
        prepared=prepared,
        reply_text="首先，用户说：你怎么样了。根据角色设定，我需要回应。",
        remember=False,
        auto_candidate=False,
    )

    assert result["reply"] != "首先，用户说：你怎么样了。根据角色设定，我需要回应。"
    assert "首先" not in result["reply"]
    assert result["persona_guard"]["action"] == "allow"
    assert result["persona_guard"]["severity"] in {"none", "low", "medium"}


def test_companion_recent_context_skips_guard_flagged_turn(tmp_path):
    store = main_module.TranscriptStore(tmp_path)
    store.append_turn(
        session_id="guard-tx-1",
        turn_index=1,
        workspace_id="default",
        persona_id="companion_main",
        persona_display_name="陪伴角色",
        model_alias="main_assistant",
        model_name="qwen3:8b",
        model_tier="strong",
        route_reason="persona_priority",
        user_text="你怎么样了",
        assistant_text="我在，刚才那下回得有点僵，现在正常了。",
        metadata={"persona_guard": {"severity": "none", "action": "allow"}},
    )
    store.append_turn(
        session_id="guard-tx-1",
        turn_index=2,
        workspace_id="default",
        persona_id="companion_main",
        persona_display_name="陪伴角色",
        model_alias="main_assistant",
        model_name="qwen3:8b",
        model_tier="strong",
        route_reason="persona_priority",
        user_text="刚才你好像有点怪",
        assistant_text="我在。",
        metadata={"persona_guard": {"severity": "critical", "action": "replace"}},
    )

    context, used = store.render_recent_context("guard-tx-1", limit=4, max_chars=500)
    assert used == 1
    assert "先承认了刚才那下不太对，再把话接了回来" in context
    assert "我在。" not in context
