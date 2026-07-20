import base64
from pathlib import Path

from fastapi.testclient import TestClient

import backend.app.main as main_module
from backend.app.audio.stt_adapter import STTAdapter, STTConfig, STTResult
from backend.app.audio.tts_adapter import TTSResult
from backend.app.models.router import ModelRouter


def test_low_confidence_audio_commit_emits_confirmation(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)
    main_module.AUDIO_INPUT_DIR.mkdir(parents=True, exist_ok=True)

    def fake_transcribe(audio_path_arg, *, language=None, prompt=None):
        audio_path = Path(audio_path_arg)
        return STTResult(
            text="你在吗 行李",
            confidence=0.32,
            engine="fake_stt",
            model_name="small",
            audio_ref=str(audio_path),
            language=language or "zh",
            duration_ms=280,
            metadata={"confidence_band": "low", "needs_confirmation": True},
        )

    def fake_synthesize(text, *, audio_output_dir, session_id, turn_index, voice_profile_id=None, speech_style=None):
        target = main_module.AUDIO_OUTPUT_DIR / "ws" / session_id / f"{session_id}_confirm{turn_index}.wav"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"RIFFconfirm-wav")
        return TTSResult(
            audio_bytes=b"RIFFconfirm-wav",
            audio_ref=str(target),
            engine="tone_stub",
            model_name="tone_stub",
            mime_type="audio/wav",
            duration_ms=180,
            voice_profile_id=voice_profile_id or "core_default",
        )

    monkeypatch.setattr(main_module.stt, "transcribe", fake_transcribe)
    monkeypatch.setattr(main_module.tts, "synthesize", fake_synthesize)
    monkeypatch.setattr(main_module.tts, "chunk_audio", lambda audio_bytes, *, chunk_bytes: [audio_bytes])

    client = TestClient(main_module.app)
    with client.websocket_connect("/ws/chat") as ws:
        assert ws.receive_json()["type"] == "ack"
        ws.send_json({"type": "audio_input_start", "payload": {"session_id": "ws-audio-low-1", "audio_format": "wav", "reset_buffer": True}})
        assert ws.receive_json()["type"] == "audio_state"
        chunk_b64 = base64.b64encode(b"RIFF....fakeaudio-low").decode("ascii")
        ws.send_json({"type": "audio_chunk", "payload": {"session_id": "ws-audio-low-1", "chunk_b64": chunk_b64}})
        assert ws.receive_json()["type"] == "audio_chunk_ack"
        ws.send_json({"type": "audio_commit", "payload": {"session_id": "ws-audio-low-1", "auto_respond": True}})
        transcribing = ws.receive_json()
        stt_final = ws.receive_json()
        awaiting = ws.receive_json()
        tts_start = ws.receive_json()
        tts_chunk = ws.receive_json()
        tts_end = ws.receive_json()
        final = ws.receive_json()
        idle = ws.receive_json()

    assert transcribing["payload"]["phase"] == "transcribing"
    assert stt_final["type"] == "stt_final"
    assert stt_final["payload"]["confidence_band"] == "low"
    assert stt_final["payload"]["needs_confirmation"] is True
    assert stt_final["payload"]["confirmation_mode"] == "hard_confirm"
    assert stt_final["payload"]["auto_respond_effective"] is False
    assert awaiting["type"] == "audio_state"
    assert awaiting["payload"]["phase"] == "awaiting_confirmation"
    assert tts_start["type"] == "tts_start"
    assert tts_chunk["type"] == "tts_chunk"
    assert tts_end["type"] == "tts_end"
    assert final["type"] == "final"
    assert "没听太稳" in final["payload"]["response"]["reply"]
    assert idle["type"] == "state"
    assert idle["payload"]["busy"] is False


def test_companion_explain_routes_to_main_assistant():
    router = ModelRouter()
    decision = router.route(
        user_text="解释一下当前系统为什么会这样，并结合日志说明问题。",
        persona_id="companion_main",
        requested_model=None,
        session_state=None,
        prefer_low_latency=True,
    )
    assert decision.selected_alias == "main_assistant"
    assert decision.triggered_by in {"response_mode_heuristic", "complexity_heuristic"}
    assert decision.response_mode in {"analysis", "debug_explain"}
    assert decision.should_be_structured is True


def test_stt_adapter_second_pass_prefers_higher_confidence(monkeypatch, tmp_path):
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"RIFFxxxx")
    adapter = STTAdapter(STTConfig(second_pass_model_name="medium", second_pass_min_confidence=0.45))
    calls = []

    def fake_once(self, audio_path, *, language=None, prompt=None, model_name=None):
        calls.append(model_name)
        if model_name == "small":
            return STTResult(text="第一版", confidence=0.31, engine="faster_whisper", model_name="small", metadata={})
        return STTResult(text="第二版", confidence=0.67, engine="faster_whisper", model_name="medium", metadata={})

    monkeypatch.setattr(STTAdapter, "_transcribe_faster_whisper_once", fake_once)
    result = adapter._transcribe_faster_whisper(audio, language="zh", prompt=None)
    assert calls == ["small", "medium"]
    assert result.text == "第二版"
    assert result.model_name == "medium"
    assert result.metadata["second_pass"] is True


def test_low_confidence_followup_transcription_control_stays_out_of_persona(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)
    main_module.AUDIO_INPUT_DIR.mkdir(parents=True, exist_ok=True)

    responses = iter([
        STTResult(
            text="行李",
            confidence=0.22,
            engine="fake_stt",
            model_name="small",
            audio_ref="a.wav",
            language="zh",
            duration_ms=220,
            metadata={"confidence_band": "low", "needs_confirmation": True},
        ),
        STTResult(
            text="请尽量按普通话中文口语转写。",
            confidence=0.82,
            engine="fake_stt",
            model_name="medium",
            audio_ref="b.wav",
            language="zh",
            duration_ms=260,
            metadata={"confidence_band": "high", "needs_confirmation": False},
        ),
    ])

    def fake_transcribe(audio_path_arg, *, language=None, prompt=None):
        return next(responses)

    monkeypatch.setattr(main_module.stt, "transcribe", fake_transcribe)

    client = TestClient(main_module.app)
    with client.websocket_connect("/ws/chat") as ws:
        assert ws.receive_json()["type"] == "ack"
        for session_id in ("ws-audio-followup-1", "ws-audio-followup-1"):
            ws.send_json({"type": "audio_input_start", "payload": {"session_id": session_id, "audio_format": "wav", "reset_buffer": True}})
            assert ws.receive_json()["type"] == "audio_state"
            chunk_b64 = base64.b64encode(b"RIFF....fakeaudio-low").decode("ascii")
            ws.send_json({"type": "audio_chunk", "payload": {"session_id": session_id, "chunk_b64": chunk_b64}})
            assert ws.receive_json()["type"] == "audio_chunk_ack"
            ws.send_json({"type": "audio_commit", "payload": {"session_id": session_id, "auto_respond": True}})
            transcribing = ws.receive_json()
            stt_final = ws.receive_json()
            assert transcribing["payload"]["phase"] == "transcribing"
            assert stt_final["type"] == "stt_final"
            final_msg = None
            saw_idle_state = False
            while True:
                evt = ws.receive_json()
                if evt["type"] == "final":
                    final_msg = evt
                if evt["type"] == "state" and evt["payload"]["busy"] is False:
                    saw_idle_state = True
                if final_msg is not None and saw_idle_state:
                    break
            assert final_msg is not None
        assert "普通话中文口语" in final_msg["payload"]["response"]["reply"]
        assert final_msg["payload"]["response"]["response_mode"] == "low_confidence_confirm"
