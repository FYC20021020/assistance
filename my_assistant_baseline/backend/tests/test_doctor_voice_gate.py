from fastapi.testclient import TestClient

import backend.app.main as main_module


def test_doctor_marks_configured_tts_unavailable_as_degraded(monkeypatch):
    monkeypatch.setattr(main_module, "check_ollama_available", lambda *_args, **_kwargs: (True, "ok"))
    monkeypatch.setattr(main_module.stt, "runtime_status", lambda: {"engine_ready": True, "realtime_ready": True})
    monkeypatch.setattr(
        main_module.tts,
        "runtime_status",
        lambda: {
            "configured_engine": "pyttsx3",
            "effective_engine": "tone_stub",
            "effective_engine_available": True,
            "configured_engine_available": False,
            "fallback_active": True,
            "degraded": True,
        },
    )

    client = TestClient(main_module.app)
    resp = client.get("/doctor")
    body = resp.json()

    assert body["status"] == "degraded"
    assert body["checks"]["tts_effective_engine_available"] is True
    assert body["checks"]["tts_configured_engine_ready"] is False
