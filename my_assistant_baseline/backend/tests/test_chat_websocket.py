import time
from types import SimpleNamespace

from fastapi.testclient import TestClient

import backend.app.main as main_module
from backend.app.core.orchestrator import PreparedTurn


def _fake_prepared_turn(**kwargs):
    return PreparedTurn(
        session_id=kwargs["session_id"],
        text=kwargs["text"],
        persona_id=kwargs["persona_id"],
        workspace_id=kwargs["workspace_id"],
        model_name=kwargs["model"],
        persona_profile=SimpleNamespace(display_name="主助手", voice_profile=None),
        assessment=None,
        request_event=SimpleNamespace(event_id="evt-ws-001"),
        user_envelope_hash="hash-user-ws-001",
        last_snapshot=None,
        used_memories=[],
        recent_transcript_items_used=0,
        glossary_terms_used=[],
        messages=[{"role": "user", "content": kwargs["text"]}],
        session_state=kwargs.get("session_state"),
    )


def test_ws_start_turn_then_text_input_uses_prepared_defaults(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def fake_finalize_turn(*, prepared, reply_text, remember=False, auto_candidate=True):
        return {
            "reply": reply_text,
            "session_id": prepared.session_id,
            "persona_id": prepared.persona_id,
            "workspace_id": prepared.workspace_id,
            "user_privacy_level": "SHAREABLE",
            "reply_privacy_level": "SHAREABLE",
            "memory_items_used": 0,
            "memory_command_detected": False,
            "memory_write_outcome": None,
            "memory_write_id": None,
            "snapshot_base_event_id": "evt-ws-final-001",
            "persona_display_name": "陪伴角色",
            "voice_profile_id": None,
            "recent_transcript_items_used": 0,
            "glossary_terms_used": [],
        }

    def fake_stream_chat(*, model, messages, options=None):
        yield "你好"
        yield "，协议收口正常"

    monkeypatch.setattr(main_module.orchestrator, "prepare_turn", _fake_prepared_turn)
    monkeypatch.setattr(main_module.orchestrator, "finalize_turn", fake_finalize_turn)
    monkeypatch.setattr(main_module.ollama, "stream_chat", fake_stream_chat)

    client = TestClient(main_module.app)
    with client.websocket_connect("/ws/chat") as ws:
        ack = ws.receive_json()
        assert ack["type"] == "ack"

        ws.send_json(
            {
                "type": "start_turn",
                "payload": {
                    "session_id": "ws-ok-1",
                    "persona_id": "companion_main",
                    "workspace_id": "default",
                    "enable_transcript": True,
                    "reset_session": True,
                    "agent_preference": "work",
                    "prefer_low_latency": True,
                },
            }
        )
        ready = ws.receive_json()
        assert ready["type"] == "turn_ready"
        assert ready["payload"]["agent_id"] == "work_agent"
        assert ready["payload"]["persona_id"] == "companion_main"

        ws.send_json(
            {
                "type": "text_input",
                "payload": {
                    "message": "请给我一段 websocket 回复",
                    "session_id": "ws-ok-1",
                },
            }
        )

        state_busy = ws.receive_json()
        route = ws.receive_json()
        delta1 = ws.receive_json()
        delta2 = ws.receive_json()
        final = ws.receive_json()
        state_idle = ws.receive_json()

    assert state_busy["type"] == "state"
    assert state_busy["payload"]["busy"] is True
    assert state_busy["payload"]["agent_id"] == "work_agent"

    assert route["type"] == "route"
    assert route["payload"]["agent_id"] == "work_agent"
    assert route["payload"]["session_id"] == "ws-ok-1"
    assert route["payload"]["persona_id"] == "companion_main"

    assert delta1["type"] == "delta"
    assert delta1["payload"]["delta"] == "你好"
    assert delta2["payload"]["delta"] == "，协议收口正常"

    assert final["type"] == "final"
    assert final["payload"]["status"] == "completed"
    assert final["payload"]["agent_id"] == "work_agent"
    assert final["payload"]["response"]["reply"] == "你好，协议收口正常"
    assert final["payload"]["response"]["transcript_written"] is True
    assert final["payload"]["busy"] is False
    assert final["payload"]["turn_active"] is False
    assert final["payload"]["delta_count"] == 2

    assert state_idle["type"] == "state"
    assert state_idle["payload"]["busy"] is False

    transcript_resp = client.get("/transcripts/ws-ok-1")
    assert transcript_resp.status_code == 200
    transcript_body = transcript_resp.json()
    assert transcript_body["total"] == 1
    assert transcript_body["items"][0]["assistant_text"] == "你好，协议收口正常"
    assert transcript_body["items"][0]["metadata"]["transport"] == "websocket"
    assert transcript_body["items"][0]["metadata"]["agent_id"] == "work_agent"

    session_resp = client.get("/sessions/ws-ok-1")
    assert session_resp.status_code == 200
    session_body = session_resp.json()
    assert session_body["active_agent_id"] == "work_agent"
    assert session_body["turn_count"] == 1


def test_ws_chat_cancel_turn_rolls_back_new_session_and_reports_cancel_reason(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def fake_stream_chat(*, model, messages, options=None):
        yield "先出来"
        time.sleep(0.08)
        yield "后半截"
        time.sleep(0.08)
        yield "收尾"

    monkeypatch.setattr(main_module.orchestrator, "prepare_turn", _fake_prepared_turn)
    monkeypatch.setattr(main_module.ollama, "stream_chat", fake_stream_chat)

    client = TestClient(main_module.app)
    with client.websocket_connect("/ws/chat") as ws:
        assert ws.receive_json()["type"] == "ack"
        ws.send_json(
            {
                "type": "text_input",
                "payload": {
                    "message": "这轮随后会被取消",
                    "session_id": "ws-cancel-1",
                    "persona_id": "core",
                    "workspace_id": "default",
                    "enable_transcript": True,
                    "reset_session": True,
                },
            }
        )

        assert ws.receive_json()["type"] == "state"
        assert ws.receive_json()["type"] == "route"
        first_delta = ws.receive_json()
        assert first_delta["type"] == "delta"
        assert first_delta["payload"]["delta"] == "先出来"

        ws.send_json({"type": "cancel_turn", "payload": {"session_id": "ws-cancel-1", "reason": "user_interrupt"}})
        cancelling = ws.receive_json()
        final = ws.receive_json()
        idle = ws.receive_json()

    assert cancelling["type"] == "state"
    assert cancelling["payload"]["cancelling"] is True
    assert final["type"] == "final"
    assert final["payload"]["status"] == "cancelled"
    assert final["payload"]["session_id"] == "ws-cancel-1"
    assert final["payload"]["partial_reply"] == "先出来"
    assert final["payload"]["delta_count"] == 1
    assert final["payload"]["cancel_reason"] == "user_interrupt"
    assert final["payload"]["busy"] is False
    assert final["payload"]["turn_active"] is False
    assert idle["type"] == "state"
    assert idle["payload"]["busy"] is False

    transcript_resp = client.get("/transcripts/ws-cancel-1")
    assert transcript_resp.status_code == 200
    assert transcript_resp.json()["total"] == 0

    session_resp = client.get("/sessions/ws-cancel-1")
    assert session_resp.status_code == 200
    session_body = session_resp.json()
    assert session_body["source"] == "absent"
    assert session_body["exists_in_memory"] is False
    assert session_body["exists_in_snapshot"] is False


def test_ws_text_input_surfaces_backend_error_and_resets_state(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def boom_stream_chat(*, model, messages, options=None):
        raise RuntimeError("Failed to reach Ollama at http://localhost:11434/api: connection refused")
        yield  # pragma: no cover

    monkeypatch.setattr(main_module.orchestrator, "prepare_turn", _fake_prepared_turn)
    monkeypatch.setattr(main_module.ollama, "stream_chat", boom_stream_chat)

    client = TestClient(main_module.app)
    with client.websocket_connect("/ws/chat") as ws:
        assert ws.receive_json()["type"] == "ack"
        ws.send_json(
            {
                "type": "text_input",
                "payload": {
                    "message": "请解释一下当前实时语音助手架构",
                    "session_id": "ws-error-1",
                    "persona_id": "companion_main",
                    "workspace_id": "default",
                    "enable_transcript": True,
                    "reset_session": True,
                },
            }
        )

        state_busy = ws.receive_json()
        route = ws.receive_json()
        error = ws.receive_json()
        state_idle = ws.receive_json()

    assert state_busy["type"] == "state"
    assert state_busy["payload"]["busy"] is True
    assert route["type"] == "route"
    assert route["payload"]["session_id"] == "ws-error-1"
    assert error["type"] == "error"
    assert "Failed to reach Ollama" in error["payload"]["message"]
    assert state_idle["type"] == "state"
    assert state_idle["payload"]["busy"] is False
