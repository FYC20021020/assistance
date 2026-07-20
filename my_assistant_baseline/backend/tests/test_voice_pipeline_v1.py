from pathlib import Path

from fastapi.testclient import TestClient

import backend.app.main as main_module
from backend.app.audio.stt_adapter import STTResult


def _fake_reply(**kwargs):
    return {
        "reply": "收到，我接着来。",
        "session_id": kwargs["session_id"],
        "persona_id": kwargs["persona_id"],
        "workspace_id": kwargs["workspace_id"],
        "user_privacy_level": "SHAREABLE",
        "reply_privacy_level": "SHAREABLE",
        "memory_items_used": 0,
        "memory_command_detected": False,
        "memory_write_outcome": None,
        "memory_write_id": None,
        "snapshot_base_event_id": "evt-voice-pipeline-001",
        "persona_display_name": "陪伴角色",
        "voice_profile_id": "companion_main_v2",
        "recent_transcript_items_used": 0,
        "glossary_terms_used": [],
    }


def test_voice_chat_updates_shared_session_input_state(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)

    audio_path = tmp_path / "voice.wav"
    audio_path.write_bytes(b"RIFF")

    def fake_transcribe(audio_path_arg, *, language=None, prompt=None):
        return STTResult(
            text="  我 今天 有点烦  ",
            confidence=0.91,
            engine="fake_stt",
            model_name="tiny",
            audio_ref=str(audio_path_arg),
            language=language or "zh",
            duration_ms=720,
        )

    monkeypatch.setattr(main_module.stt, "transcribe", fake_transcribe)
    monkeypatch.setattr(main_module.orchestrator, "handle_user_message", _fake_reply)
    client = TestClient(main_module.app)

    resp = client.post(
        "/voice/chat",
        json={
            "audio_path": str(audio_path),
            "session_id": "voice-shared-1",
            "persona_id": "companion_main",
            "workspace_id": "default",
            "enable_transcript": True,
        },
    )

    assert resp.status_code == 200, resp.text
    state = main_module._session_states["voice-shared-1"]
    assert state.input_state["last_input_mode"] == "voice"
    assert state.input_state["normalized_text"] == "我 今天 有点烦"
    assert state.last_audio_input_ref == str(audio_path)
    assert state.last_reliable_user_text == "我 今天 有点烦"



def test_text_turn_reuses_same_session_state_after_voice_turn(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)

    audio_path = tmp_path / "voice.wav"
    audio_path.write_bytes(b"RIFF")

    def fake_transcribe(audio_path_arg, *, language=None, prompt=None):
        return STTResult(
            text="先帮我梳理当前系统",
            confidence=0.95,
            engine="fake_stt",
            model_name="tiny",
            audio_ref=str(audio_path_arg),
            language=language or "zh",
            duration_ms=540,
        )

    monkeypatch.setattr(main_module.stt, "transcribe", fake_transcribe)
    monkeypatch.setattr(main_module.orchestrator, "handle_user_message", _fake_reply)
    client = TestClient(main_module.app)

    first = client.post(
        "/voice/chat",
        json={
            "audio_path": str(audio_path),
            "session_id": "voice-text-shared-1",
            "persona_id": "companion_main",
            "workspace_id": "default",
            "enable_transcript": True,
        },
    )
    assert first.status_code == 200, first.text

    second = client.post(
        "/chat",
        json={
            "message": "然后",
            "session_id": "voice-text-shared-1",
            "persona_id": "companion_main",
            "workspace_id": "default",
            "enable_transcript": True,
        },
    )
    assert second.status_code == 200, second.text

    state = main_module._session_states["voice-text-shared-1"]
    assert state.turn_count == 2
    assert state.input_state["last_input_mode"] == "text"
    assert state.last_user_text == "然后"
    assert state.last_audio_input_ref == str(audio_path)
