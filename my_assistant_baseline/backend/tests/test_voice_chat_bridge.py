from pathlib import Path

from fastapi.testclient import TestClient

import backend.app.main as main_module
from backend.app.audio.stt_adapter import STTResult


def test_voice_chat_bridges_stt_to_chat(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"

    audio_path = tmp_path / "bridge.wav"
    audio_path.write_bytes(b"RIFF")

    def fake_transcribe(audio_path_arg, *, language=None, prompt=None):
        return STTResult(
            text="我今天有点烦。",
            confidence=0.91,
            engine="fake_stt",
            model_name="tiny",
            audio_ref=str(audio_path_arg),
            language=language or "zh",
            duration_ms=800,
        )

    def fake_handle_user_message(**kwargs):
        return {
            "reply": "我在，慢慢说。",
            "session_id": kwargs["session_id"],
            "persona_id": kwargs["persona_id"],
            "workspace_id": kwargs["workspace_id"],
            "user_privacy_level": "SHAREABLE",
            "reply_privacy_level": "SHAREABLE",
            "memory_items_used": 0,
            "memory_command_detected": False,
            "memory_write_outcome": None,
            "memory_write_id": None,
            "snapshot_base_event_id": "evt-test-voice-001",
            "persona_display_name": "陪伴角色",
            "voice_profile_id": "companion_main_v2",
            "recent_transcript_items_used": 0,
            "glossary_terms_used": [],
        }

    monkeypatch.setattr(main_module.stt, "transcribe", fake_transcribe)
    monkeypatch.setattr(main_module.orchestrator, "handle_user_message", fake_handle_user_message)
    client = TestClient(main_module.app)

    resp = client.post(
        "/voice/chat",
        json={
            "audio_path": str(audio_path),
            "session_id": "voice-chat-1",
            "persona_id": "companion_main",
            "workspace_id": "default",
            "enable_transcript": True,
            "prefer_low_latency": True,
        },
    )

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["recognized_text"] == "我今天有点烦。"
    assert data["reply"] == "我在，慢慢说。"
    assert data["stt_engine"] == "fake_stt"
    assert data["audio_input_ref"] == str(audio_path)
    assert data["transcript_written"] is True
