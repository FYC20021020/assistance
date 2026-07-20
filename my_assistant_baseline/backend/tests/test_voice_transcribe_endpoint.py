from pathlib import Path

from fastapi.testclient import TestClient

import backend.app.main as main_module
from backend.app.audio.stt_adapter import STTAdapter, STTConfig


def test_voice_transcribe_reads_sidecar(tmp_path):
    main_module._session_states.clear()
    audio_path = tmp_path / "demo.wav"
    audio_path.write_bytes(b"RIFF")
    Path(str(audio_path) + ".txt").write_text("你好，这是测试转写。", encoding="utf-8")

    main_module.stt = STTAdapter(STTConfig(engine_name="sidecar_text"))
    client = TestClient(main_module.app)

    resp = client.post(
        "/voice/transcribe",
        json={
            "audio_path": str(audio_path),
            "session_id": "voice-preview-1",
            "persona_id": "core",
            "workspace_id": "default",
        },
    )

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["text"] == "你好，这是测试转写。"
    assert data["engine"] == "sidecar_text"
    assert data["audio_ref"] == str(audio_path)
