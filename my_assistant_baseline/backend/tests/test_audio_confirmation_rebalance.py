import base64
from pathlib import Path

from fastapi.testclient import TestClient

import backend.app.main as main_module
from backend.app.audio.confirmation import determine_confirmation_decision
from backend.app.audio.stt_adapter import STTResult


def test_repeat_consensus_softens_low_risk_confirmation():
    result = STTResult(
        text="没什么事不用在意",
        engine="x",
        model_name="small",
        confidence=0.49,
        metadata={"confidence_band": "low", "needs_confirmation": True},
    )
    decision = determine_confirmation_decision(
        result,
        recent_samples=[
            {"timestamp": 1_000.0, "normalized_text": "没什么事儿不用在意"},
        ],
        now_ts=1_005.0,
    )
    assert decision.confirmation_mode == "soft_confirm"
    assert decision.needs_confirmation is True
    assert decision.repeat_consensus_hit is True
    assert decision.repeat_consensus_count >= 1


def test_repeat_consensus_can_pass_after_multiple_similar_retries():
    result = STTResult(
        text="没什么事不用在意",
        engine="x",
        model_name="small",
        confidence=0.47,
        metadata={"confidence_band": "low", "needs_confirmation": True},
    )
    decision = determine_confirmation_decision(
        result,
        recent_samples=[
            {"timestamp": 2_000.0, "normalized_text": "没什么事不用在意"},
            {"timestamp": 2_003.0, "normalized_text": "没什么事儿不用在意"},
        ],
        now_ts=2_006.0,
    )
    assert decision.confirmation_mode == "pass"
    assert decision.needs_confirmation is False
    assert decision.repeat_consensus_hit is True
    assert decision.repeat_consensus_count >= 2


def test_ws_audio_commit_soft_confirmation_exposes_mode(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)
    main_module.AUDIO_INPUT_DIR.mkdir(parents=True, exist_ok=True)

    responses = iter([
        STTResult(
            text="没什么事儿不用在意",
            confidence=0.36,
            engine="fake_stt",
            model_name="small",
            audio_ref="a.wav",
            language="zh",
            duration_ms=180,
            metadata={"confidence_band": "low", "needs_confirmation": True},
        ),
        STTResult(
            text="没什么事不用在意",
            confidence=0.49,
            engine="fake_stt",
            model_name="small",
            audio_ref="b.wav",
            language="zh",
            duration_ms=180,
            metadata={"confidence_band": "low", "needs_confirmation": True},
        ),
    ])

    monkeypatch.setattr(main_module.stt, "transcribe", lambda *args, **kwargs: next(responses))

    client = TestClient(main_module.app)
    with client.websocket_connect("/ws/chat") as ws:
        assert ws.receive_json()["type"] == "ack"
        for _ in range(2):
            ws.send_json({"type": "audio_input_start", "payload": {"session_id": "ws-soft-confirm-1", "audio_format": "wav", "reset_buffer": True}})
            assert ws.receive_json()["type"] == "audio_state"
            chunk_b64 = base64.b64encode(b"RIFF....fakeaudio-low").decode("ascii")
            ws.send_json({"type": "audio_chunk", "payload": {"session_id": "ws-soft-confirm-1", "chunk_b64": chunk_b64}})
            assert ws.receive_json()["type"] == "audio_chunk_ack"
            ws.send_json({"type": "audio_commit", "payload": {"session_id": "ws-soft-confirm-1", "auto_respond": False}})
            assert ws.receive_json()["type"] == "audio_state"
            stt_final = ws.receive_json()
            assert stt_final["type"] == "stt_final"
            last_payload = stt_final["payload"]
            assert ws.receive_json()["type"] == "audio_state"
    assert last_payload["confirmation_mode"] == "soft_confirm"
    assert last_payload["repeat_consensus_hit"] is True
