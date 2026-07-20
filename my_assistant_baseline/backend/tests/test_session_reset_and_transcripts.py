from fastapi.testclient import TestClient

import backend.app.main as main_module


def test_chat_reset_session_avoids_snapshot_pollution(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def fake_handle_user_message(**kwargs):
        return {
            "reply": "ok",
            "session_id": kwargs["session_id"],
            "persona_id": kwargs["persona_id"],
            "workspace_id": kwargs["workspace_id"],
            "user_privacy_level": "SHAREABLE",
            "reply_privacy_level": "SHAREABLE",
            "memory_items_used": 0,
            "memory_command_detected": False,
            "memory_write_outcome": None,
            "memory_write_id": None,
            "snapshot_base_event_id": "evt-test-reset-001",
            "persona_display_name": kwargs["persona_id"],
            "voice_profile_id": None,
            "recent_transcript_items_used": 0,
            "glossary_terms_used": [],
        }

    monkeypatch.setattr(main_module.orchestrator, "handle_user_message", fake_handle_user_message)
    client = TestClient(main_module.app)

    first = client.post(
        "/chat",
        json={
            "message": "第一轮",
            "session_id": "reset-s1",
            "persona_id": "companion_main",
            "workspace_id": "default",
            "enable_transcript": True,
        },
    )
    assert first.status_code == 200, first.text
    assert first.json()["turn_index"] == 1

    second = client.post(
        "/chat",
        json={
            "message": "重置后重新开始",
            "session_id": "reset-s1",
            "persona_id": "companion_main",
            "workspace_id": "default",
            "enable_transcript": True,
            "reset_session": True,
        },
    )
    assert second.status_code == 200, second.text
    assert second.json()["turn_index"] == 1


def test_transcript_endpoint_returns_session_items(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def fake_handle_user_message(**kwargs):
        return {
            "reply": f"reply:{kwargs['text']}",
            "session_id": kwargs["session_id"],
            "persona_id": kwargs["persona_id"],
            "workspace_id": kwargs["workspace_id"],
            "user_privacy_level": "SHAREABLE",
            "reply_privacy_level": "SHAREABLE",
            "memory_items_used": 0,
            "memory_command_detected": False,
            "memory_write_outcome": None,
            "memory_write_id": None,
            "snapshot_base_event_id": "evt-test-transcripts-001",
            "persona_display_name": kwargs["persona_id"],
            "voice_profile_id": None,
            "recent_transcript_items_used": 0,
            "glossary_terms_used": [],
        }

    monkeypatch.setattr(main_module.orchestrator, "handle_user_message", fake_handle_user_message)
    client = TestClient(main_module.app)

    for idx in range(2):
        resp = client.post(
            "/chat",
            json={
                "message": f"第{idx+1}轮",
                "session_id": "tx-s1",
                "persona_id": "companion_main",
                "workspace_id": "default",
                "enable_transcript": True,
                "reset_session": idx == 0,
            },
        )
        assert resp.status_code == 200, resp.text

    query = client.get("/transcripts/tx-s1", params={"limit": 10})
    assert query.status_code == 200, query.text
    body = query.json()
    assert body["session_id"] == "tx-s1"
    assert body["total"] == 2
    assert body["items"][0]["turn_index"] == 1
    assert body["items"][1]["turn_index"] == 2


def test_delete_session_endpoint_clears_runtime(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def fake_handle_user_message(**kwargs):
        return {
            "reply": "ok",
            "session_id": kwargs["session_id"],
            "persona_id": kwargs["persona_id"],
            "workspace_id": kwargs["workspace_id"],
            "user_privacy_level": "SHAREABLE",
            "reply_privacy_level": "SHAREABLE",
            "memory_items_used": 0,
            "memory_command_detected": False,
            "memory_write_outcome": None,
            "memory_write_id": None,
            "snapshot_base_event_id": "evt-test-delete-001",
            "persona_display_name": kwargs["persona_id"],
            "voice_profile_id": None,
            "recent_transcript_items_used": 0,
            "glossary_terms_used": [],
        }

    monkeypatch.setattr(main_module.orchestrator, "handle_user_message", fake_handle_user_message)
    client = TestClient(main_module.app)

    resp = client.post(
        "/chat",
        json={
            "message": "先写一轮",
            "session_id": "delete-s1",
            "persona_id": "companion_main",
            "workspace_id": "default",
            "enable_transcript": True,
        },
    )
    assert resp.status_code == 200, resp.text

    delete_resp = client.delete("/sessions/delete-s1")
    assert delete_resp.status_code == 200, delete_resp.text
    body = delete_resp.json()
    assert body["session_id"] == "delete-s1"
    assert body["cleared_snapshot"] is True
