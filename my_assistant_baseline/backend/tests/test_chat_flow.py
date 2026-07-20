from fastapi.testclient import TestClient

import backend.app.main as main_module


def test_chat_flow(monkeypatch):
    main_module._session_states.clear()

    def fake_handle_user_message(**kwargs):
        return {
            "reply": "测试回复",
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
            "message": "你好",
            "session_id": "s1",
            "persona_id": "core",
            "workspace_id": "default",
            "remember": True,
            "enable_transcript": False,
        },
    )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["reply"] == "测试回复"
    assert body["session_id"] == "s1"
    assert body["persona_id"] == "core"