from types import SimpleNamespace

from fastapi.testclient import TestClient

import backend.app.main as main_module
from backend.app.audio.tts_adapter import TTSResult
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
        request_event=SimpleNamespace(event_id="evt-ws-tts-001"),
        user_envelope_hash="hash-user-ws-tts-001",
        last_snapshot=None,
        used_memories=[],
        recent_transcript_items_used=0,
        glossary_terms_used=[],
        messages=[{"role": "user", "content": kwargs["text"]}],
        session_state=kwargs.get("session_state"),
    )


def test_ws_chat_tts_events_and_transcript_audio_output(monkeypatch, tmp_path):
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
            "snapshot_base_event_id": "evt-ws-tts-final-001",
            "persona_display_name": "陪伴角色",
            "voice_profile_id": None,
            "recent_transcript_items_used": 0,
            "glossary_terms_used": [],
        }

    def fake_stream_chat(*, model, messages, options=None):
        yield "你好"
        yield "，这是语音输出测试"

    def fake_synthesize(text, *, audio_output_dir, session_id, turn_index, voice_profile_id=None):
        target = main_module.AUDIO_OUTPUT_DIR / "ws" / session_id / f"{session_id}_turn{turn_index}.wav"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"RIFFfake-wav-bytes")
        return TTSResult(
            audio_bytes=b"RIFFfake-wav-bytes",
            audio_ref=str(target),
            engine="tone_stub",
            model_name="tone_stub",
            mime_type="audio/wav",
            duration_ms=320,
            voice_profile_id=voice_profile_id or "companion_main_v2",
        )

    monkeypatch.setattr(main_module.orchestrator, "prepare_turn", _fake_prepared_turn)
    monkeypatch.setattr(main_module.orchestrator, "finalize_turn", fake_finalize_turn)
    monkeypatch.setattr(main_module.ollama, "stream_chat", fake_stream_chat)
    monkeypatch.setattr(main_module.tts, "synthesize", fake_synthesize)
    monkeypatch.setattr(main_module.tts, "chunk_audio", lambda audio_bytes, *, chunk_bytes: [audio_bytes[:8], audio_bytes[8:]])

    client = TestClient(main_module.app)
    with client.websocket_connect("/ws/chat") as ws:
        assert ws.receive_json()["type"] == "ack"
        ws.send_json(
            {
                "type": "text_input",
                "payload": {
                    "message": "来一段带 TTS 的回复",
                    "session_id": "ws-tts-1",
                    "persona_id": "companion_main",
                    "workspace_id": "default",
                    "enable_transcript": True,
                    "tts_enabled": True,
                    "voice_profile_id": "companion_main_v2",
                    "reset_session": True,
                },
            }
        )

        state_busy = ws.receive_json()
        route = ws.receive_json()
        delta1 = ws.receive_json()
        delta2 = ws.receive_json()
        tts_start = ws.receive_json()
        tts_chunk1 = ws.receive_json()
        tts_chunk2 = ws.receive_json()
        tts_end = ws.receive_json()
        final = ws.receive_json()
        state_idle = ws.receive_json()

    assert state_busy["type"] == "state"
    assert route["type"] == "route"
    assert delta1["type"] == "delta"
    assert delta2["type"] == "delta"

    assert tts_start["type"] == "tts_start"
    assert tts_start["payload"]["engine"] == "tone_stub"
    assert tts_start["payload"]["chunk_count"] == 2
    assert tts_start["payload"]["audio_output_url"].endswith("ws-tts-1_turn1.wav")

    assert tts_chunk1["type"] == "tts_chunk"
    assert tts_chunk1["payload"]["chunk_index"] == 1
    assert tts_chunk2["type"] == "tts_chunk"
    assert tts_chunk2["payload"]["is_last"] is True

    assert tts_end["type"] == "tts_end"
    assert tts_end["payload"]["duration_ms"] == 320

    assert final["type"] == "final"
    assert final["payload"]["status"] == "completed"
    assert final["payload"]["response"]["audio_output_ref"].endswith("ws-tts-1_turn1.wav")
    assert final["payload"]["response"]["audio_output_url"].endswith("ws-tts-1_turn1.wav")

    assert state_idle["type"] == "state"
    assert state_idle["payload"]["busy"] is False

    transcript_resp = client.get("/transcripts/ws-tts-1")
    body = transcript_resp.json()
    assert body["total"] == 1
    assert body["items"][0]["audio_output_ref"].endswith("ws-tts-1_turn1.wav")
    assert body["items"][0]["audio_output_url"].endswith("ws-tts-1_turn1.wav")
    assert body["items"][0]["metadata"]["tts_enabled"] is True

    session_resp = client.get("/sessions/ws-tts-1")
    session_body = session_resp.json()
    assert session_body["last_audio_output_ref"].endswith("ws-tts-1_turn1.wav")
    assert session_body["last_audio_output_url"].endswith("ws-tts-1_turn1.wav")


def test_ws_final_reply_preserves_full_text_for_long_stream(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)

    long_chunks = ["这一段是第一部分。" * 8, "这一段是第二部分。" * 8]
    full_text = "".join(long_chunks)

    monkeypatch.setattr(main_module.orchestrator, "prepare_turn", _fake_prepared_turn)
    monkeypatch.setattr(main_module.ollama, "stream_chat", lambda *args, **kwargs: iter(long_chunks))
    monkeypatch.setattr(main_module.orchestrator, "finalize_turn", lambda **kwargs: {
        "reply": kwargs["reply_text"],
        "session_id": kwargs["prepared"].session_id,
        "persona_id": kwargs["prepared"].persona_id,
        "workspace_id": kwargs["prepared"].workspace_id,
        "user_privacy_level": "SHAREABLE",
        "reply_privacy_level": "SHAREABLE",
        "memory_items_used": 0,
        "memory_command_detected": False,
        "memory_write_outcome": None,
        "memory_write_id": None,
        "snapshot_base_event_id": "evt-ws-final-full-001",
        "persona_display_name": "陪伴角色",
        "voice_profile_id": None,
        "recent_transcript_items_used": 0,
        "glossary_terms_used": [],
    })

    client = TestClient(main_module.app)
    with client.websocket_connect("/ws/chat") as ws:
        assert ws.receive_json()["type"] == "ack"
        ws.send_json({
            "type": "text_input",
            "payload": {
                "message": "来一段很长的回复",
                "session_id": "ws-long-final-1",
                "persona_id": "companion_main",
                "workspace_id": "default",
                "enable_transcript": True,
                "reset_session": True,
            },
        })
        final = None
        while True:
            evt = ws.receive_json()
            if evt["type"] == "final":
                final = evt
            if evt["type"] == "state" and evt["payload"]["busy"] is False:
                break

    assert final is not None
    assert final["payload"]["response"]["reply"] == full_text
    transcript_resp = client.get("/transcripts/ws-long-final-1")
    assert transcript_resp.json()["items"][0]["assistant_text"] == full_text
