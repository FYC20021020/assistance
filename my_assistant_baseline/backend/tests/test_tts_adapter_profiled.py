from pathlib import Path

from backend.app.audio.tts_adapter import TTSAdapter, TTSConfig


def test_runtime_status_falls_back_to_tone_stub_when_pyttsx3_unavailable(monkeypatch):
    adapter = TTSAdapter(TTSConfig(engine_name="pyttsx3"))
    monkeypatch.setattr(adapter, "_is_pyttsx3_available", lambda: False)
    status = adapter.runtime_status()
    assert status["effective_engine"] == "tone_stub"
    assert status["configured_engine_available"] is False
    assert status["fallback_active"] is True
    assert status["degraded"] is True


def test_synthesize_prefers_pyttsx3_when_available(monkeypatch, tmp_path):
    adapter = TTSAdapter(TTSConfig(engine_name="pyttsx3", voice_profile_id="companion_main_v2"))
    monkeypatch.setattr(adapter, "_is_pyttsx3_available", lambda: True)

    def fake_pyttsx3(text, *, target: Path, voice_profile_id=None, speech_style=None):
        target.write_bytes(b"RIFFfake-wav")
        return b"RIFFfake-wav", {"selected_voice_name": "Fake Voice"}

    monkeypatch.setattr(adapter, "_synthesize_pyttsx3", fake_pyttsx3)
    result = adapter.synthesize(
        "你好",
        audio_output_dir=tmp_path,
        session_id="s1",
        turn_index=1,
        voice_profile_id="companion_main_v2",
        speech_style={"pace": 1.0},
    )
    assert result.engine == "pyttsx3"
    assert result.audio_ref is not None
    assert result.metadata["selected_voice_name"] == "Fake Voice"
