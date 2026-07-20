from fastapi.testclient import TestClient

import backend.app.main as main_module


def test_p3_chat_routing_and_transcript(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def fake_handle_user_message(**kwargs):
        return {
            "reply": f"模型={kwargs['model']} persona={kwargs['persona_id']}",
            "session_id": kwargs["session_id"],
            "persona_id": kwargs["persona_id"],
            "workspace_id": kwargs["workspace_id"],
            "user_privacy_level": "SHAREABLE",
            "reply_privacy_level": "SHAREABLE",
            "memory_items_used": 0,
            "memory_command_detected": kwargs.get("remember", False),
            "memory_write_outcome": None,
            "memory_write_id": None,
            "snapshot_base_event_id": "evt-test-001",
            "persona_display_name": "主助手" if kwargs["persona_id"] == "core" else kwargs["persona_id"],
            "voice_profile_id": None,
            "recent_transcript_items_used": 0,
            "glossary_terms_used": [],
        }

    monkeypatch.setattr(main_module.orchestrator, "handle_user_message", fake_handle_user_message)
    client = TestClient(main_module.app)

    resp = client.post(
        "/chat",
        json={
            "message": "请深度分析这个架构并给出代码重构建议",
            "session_id": "p3-s1",
            "persona_id": "companion_main",
            "workspace_id": "default",
            "enable_transcript": True,
        },
    )

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["model_tier"] == "strong"
    assert data["model_alias"] == "main_assistant"
    assert data["reasoning_tier"] == "strong_local"
    assert data["persona_scope"] == "task_wrap_only"
    assert data["carryover_mode"] == "task_only"
    assert data["transcript_written"] is True
    assert data["turn_index"] == 1
