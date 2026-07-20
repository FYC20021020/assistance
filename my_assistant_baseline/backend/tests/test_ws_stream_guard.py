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
        persona_profile=SimpleNamespace(display_name="陪伴角色", voice_profile=None),
        assessment=None,
        request_event=SimpleNamespace(event_id="evt-ws-guard-001"),
        user_envelope_hash="hash-user-ws-guard-001",
        last_snapshot=None,
        used_memories=[],
        recent_transcript_items_used=0,
        glossary_terms_used=[],
        response_mode="chat",
        messages=[{"role": "user", "content": kwargs["text"]}],
        session_state=kwargs.get("session_state"),
    )


def test_ws_stream_guard_suppresses_meta_prefix_deltas(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def fake_finalize_turn(*, prepared, reply_text, remember=False, auto_candidate=True):
        return {
            "reply": "在，听着呢。你继续说。",
            "session_id": prepared.session_id,
            "persona_id": prepared.persona_id,
            "workspace_id": prepared.workspace_id,
            "user_privacy_level": "SHAREABLE",
            "reply_privacy_level": "SHAREABLE",
            "memory_items_used": 0,
            "memory_command_detected": False,
            "memory_write_outcome": None,
            "memory_write_id": None,
            "snapshot_base_event_id": "evt-ws-guard-final-001",
            "persona_display_name": "陪伴角色",
            "voice_profile_id": None,
            "recent_transcript_items_used": 0,
            "glossary_terms_used": [],
        }

    def fake_stream_chat(*, model, messages, options=None):
        yield "首先，"
        yield "用户说"
        yield "这个请求"
        yield "很简单。"

    monkeypatch.setattr(main_module.orchestrator, "prepare_turn", _fake_prepared_turn)
    monkeypatch.setattr(main_module.orchestrator, "finalize_turn", fake_finalize_turn)
    monkeypatch.setattr(main_module.ollama, "stream_chat", fake_stream_chat)

    client = TestClient(main_module.app)
    with client.websocket_connect("/ws/chat") as ws:
        assert ws.receive_json()["type"] == "ack"
        ws.send_json(
            {
                "type": "text_input",
                "payload": {
                    "message": "好的",
                    "session_id": "ws-guard-1",
                    "persona_id": "companion_main",
                    "workspace_id": "default",
                    "enable_transcript": True,
                    "reset_session": True,
                },
            }
        )

        state_busy = ws.receive_json()
        route = ws.receive_json()
        final = ws.receive_json()
        state_idle = ws.receive_json()

    assert state_busy["type"] == "state"
    assert route["type"] == "route"
    assert final["type"] == "final"
    assert final["payload"]["response"]["reply"] == "在，听着呢。你继续说。"
    assert final["payload"]["delta_count"] == 0
    assert state_idle["type"] == "state"
