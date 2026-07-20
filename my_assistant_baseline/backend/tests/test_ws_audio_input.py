import base64
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

import backend.app.main as main_module
from backend.app.audio.stt_adapter import STTResult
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
        request_event=SimpleNamespace(event_id="evt-ws-audio-001"),
        user_envelope_hash="hash-user-ws-audio-001",
        last_snapshot=None,
        used_memories=[],
        recent_transcript_items_used=0,
        glossary_terms_used=[],
        messages=[{"role": "user", "content": kwargs["text"]}],
        session_state=kwargs.get("session_state"),
    )


def test_ws_audio_commit_emits_stt_final_and_persists_audio(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)
    main_module.AUDIO_INPUT_DIR.mkdir(parents=True, exist_ok=True)

    def fake_transcribe(audio_path_arg, *, language=None, prompt=None):
        audio_path = Path(audio_path_arg)
        assert audio_path.exists()
        return STTResult(
            text="今天先只做转写。",
            confidence=0.88,
            engine="fake_stt",
            model_name="tiny",
            audio_ref=str(audio_path),
            language=language or "zh",
            duration_ms=320,
        )

    monkeypatch.setattr(main_module.stt, "transcribe", fake_transcribe)

    client = TestClient(main_module.app)
    with client.websocket_connect("/ws/chat") as ws:
        assert ws.receive_json()["type"] == "ack"
        ws.send_json(
            {
                "type": "audio_input_start",
                "payload": {
                    "session_id": "ws-audio-1",
                    "audio_format": "wav",
                    "reset_buffer": True,
                },
            }
        )
        recv = ws.receive_json()
        assert recv["type"] == "audio_state"
        assert recv["payload"]["phase"] == "receiving"

        chunk_b64 = base64.b64encode(b"RIFF....fakeaudio").decode("ascii")
        ws.send_json({"type": "audio_chunk", "payload": {"session_id": "ws-audio-1", "chunk_b64": chunk_b64}})
        ack = ws.receive_json()
        assert ack["type"] == "audio_chunk_ack"
        assert ack["payload"]["bytes_received"] > 0

        ws.send_json(
            {
                "type": "audio_commit",
                "payload": {
                    "session_id": "ws-audio-1",
                    "language": "zh",
                    "auto_respond": False,
                },
            }
        )
        transcribing = ws.receive_json()
        stt_final = ws.receive_json()
        idle = ws.receive_json()

    assert transcribing["type"] == "audio_state"
    assert transcribing["payload"]["phase"] == "transcribing"
    assert stt_final["type"] == "stt_final"
    assert stt_final["payload"]["text"] == "今天先只做转写。"
    assert stt_final["payload"]["engine"] == "fake_stt"
    assert stt_final["payload"]["audio_input_ref"].endswith(".wav")
    assert idle["type"] == "audio_state"
    assert idle["payload"]["phase"] == "idle"

    transcript_resp = client.get("/transcripts/ws-audio-1")
    assert transcript_resp.status_code == 200
    assert transcript_resp.json()["total"] == 0


def test_ws_audio_commit_auto_respond_writes_transcript(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)
    main_module.AUDIO_INPUT_DIR.mkdir(parents=True, exist_ok=True)

    def fake_transcribe(audio_path_arg, *, language=None, prompt=None):
        audio_path = Path(audio_path_arg)
        return STTResult(
            text="帮我整理今天的任务。",
            confidence=0.93,
            engine="fake_stt",
            model_name="tiny",
            audio_ref=str(audio_path),
            language=language or "zh",
            duration_ms=410,
        )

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
            "snapshot_base_event_id": "evt-ws-audio-final-001",
            "persona_display_name": "主助手",
            "voice_profile_id": None,
            "recent_transcript_items_used": 0,
            "glossary_terms_used": [],
        }

    def fake_stream_chat(*, model, messages, options=None):
        yield "先列个清单"
        yield "，再排优先级"

    monkeypatch.setattr(main_module.stt, "transcribe", fake_transcribe)
    monkeypatch.setattr(main_module.orchestrator, "prepare_turn", _fake_prepared_turn)
    monkeypatch.setattr(main_module.orchestrator, "finalize_turn", fake_finalize_turn)
    monkeypatch.setattr(main_module.ollama, "stream_chat", fake_stream_chat)

    client = TestClient(main_module.app)
    with client.websocket_connect("/ws/chat") as ws:
        assert ws.receive_json()["type"] == "ack"
        ws.send_json(
            {
                "type": "audio_input_start",
                "payload": {
                    "session_id": "ws-audio-2",
                    "audio_format": "wav",
                    "reset_buffer": True,
                },
            }
        )
        assert ws.receive_json()["type"] == "audio_state"

        chunk_b64 = base64.b64encode(b"RIFF....fakeaudio2").decode("ascii")
        ws.send_json({"type": "audio_chunk", "payload": {"session_id": "ws-audio-2", "chunk_b64": chunk_b64}})
        assert ws.receive_json()["type"] == "audio_chunk_ack"

        ws.send_json(
            {
                "type": "audio_commit",
                "payload": {
                    "session_id": "ws-audio-2",
                    "persona_id": "companion_main",
                    "workspace_id": "default",
                    "auto_respond": True,
                    "enable_transcript": True,
                    "agent_preference": "work",
                },
            }
        )
        transcribing = ws.receive_json()
        stt_final = ws.receive_json()
        preparing = ws.receive_json()
        route = ws.receive_json()
        delta1 = ws.receive_json()
        delta2 = ws.receive_json()
        final = ws.receive_json()
        idle = ws.receive_json()

    assert transcribing["type"] == "audio_state"
    assert transcribing["payload"]["phase"] == "transcribing"
    assert stt_final["type"] == "stt_final"
    assert stt_final["payload"]["auto_respond"] is True
    assert preparing["type"] == "audio_state"
    assert preparing["payload"]["phase"] == "preparing_reply"
    assert route["type"] == "route"
    assert route["payload"]["agent_id"] == "work_agent"
    assert route["payload"]["response_mode"] in {"chat", "analysis", "task", "repair"}
    assert delta1["payload"]["delta"] == "先列个清单"
    assert delta2["payload"]["delta"] == "，再排优先级"
    assert final["type"] == "final"
    assert final["payload"]["status"] == "completed"
    assert final["payload"]["response"]["reply"] == "先列个清单，再排优先级"
    assert idle["type"] == "state"
    assert idle["payload"]["busy"] is False

    transcript_resp = client.get("/transcripts/ws-audio-2")
    body = transcript_resp.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["user_text"] == "帮我整理今天的任务。"
    assert item["audio_input_ref"].endswith(".wav")
    assert item["metadata"]["input_mode"] == "audio"
    assert item["metadata"]["agent_id"] == "work_agent"

    session_resp = client.get("/sessions/ws-audio-2")
    session_body = session_resp.json()
    assert session_body["active_agent_id"] == "work_agent"
    assert session_body["last_audio_input_ref"].endswith(".wav")

def test_ws_audio_commit_wake_word_gate_blocks_auto_respond(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)
    main_module.AUDIO_INPUT_DIR.mkdir(parents=True, exist_ok=True)

    def fake_transcribe(audio_path_arg, *, language=None, prompt=None):
        audio_path = Path(audio_path_arg)
        return STTResult(
            text="帮我整理今天的任务。",
            confidence=0.91,
            engine="fake_stt",
            model_name="tiny",
            audio_ref=str(audio_path),
            language=language or "zh",
            duration_ms=300,
        )

    monkeypatch.setattr(main_module.stt, "transcribe", fake_transcribe)

    client = TestClient(main_module.app)
    with client.websocket_connect("/ws/chat") as ws:
        assert ws.receive_json()["type"] == "ack"
        ws.send_json(
            {
                "type": "audio_input_start",
                "payload": {
                    "session_id": "ws-audio-gate-1",
                    "audio_format": "wav",
                    "reset_buffer": True,
                },
            }
        )
        assert ws.receive_json()["type"] == "audio_state"

        chunk_b64 = base64.b64encode(b"RIFF....fakeaudio3").decode("ascii")
        ws.send_json({"type": "audio_chunk", "payload": {"session_id": "ws-audio-gate-1", "chunk_b64": chunk_b64}})
        assert ws.receive_json()["type"] == "audio_chunk_ack"

        ws.send_json(
            {
                "type": "audio_commit",
                "payload": {
                    "session_id": "ws-audio-gate-1",
                    "persona_id": "companion_main",
                    "workspace_id": "default",
                    "auto_respond": True,
                    "enable_transcript": True,
                    "wake_word": "星黎",
                    "interaction_mode": "ambient",
                },
            }
        )
        transcribing = ws.receive_json()
        stt_final = ws.receive_json()
        idle = ws.receive_json()

    assert transcribing["type"] == "audio_state"
    assert stt_final["type"] == "stt_final"
    assert stt_final["payload"]["auto_respond"] is True
    assert stt_final["payload"]["auto_respond_effective"] is False
    assert stt_final["payload"]["gate_reason"] == "missing_wake_word"
    assert idle["type"] == "audio_state"
    assert idle["payload"]["phase"] == "idle"


def test_ws_audio_commit_active_session_soft_allow(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)
    main_module.AUDIO_INPUT_DIR.mkdir(parents=True, exist_ok=True)

    state = main_module.SessionState(session_id="ws-audio-soft-1", workspace_id="default", active_persona_id="companion_main")
    state.turn_count = 1
    state.metadata["voice_gate_open_until_ts"] = 10**10
    main_module._session_states[state.session_id] = state

    def fake_transcribe(audio_path_arg, *, language=None, prompt=None):
        audio_path = Path(audio_path_arg)
        return STTResult(
            text="而且它好像不太行",
            confidence=0.69,
            engine="fake_stt",
            model_name="tiny",
            audio_ref=str(audio_path),
            language=language or "zh",
            duration_ms=260,
        )

    monkeypatch.setattr(main_module.stt, "transcribe", fake_transcribe)
    monkeypatch.setattr(
        main_module.orchestrator,
        "prepare_turn",
        lambda **kwargs: _fake_prepared_turn(**kwargs),
    )
    monkeypatch.setattr(
        main_module.ollama,
        "stream_chat",
        lambda *args, **kwargs: iter(["知道了，", "我接着看。"]),
    )
    monkeypatch.setattr(
        main_module.orchestrator,
        "finalize_turn",
        lambda **kwargs: {
            "session_id": "ws-audio-soft-1",
            "workspace_id": "default",
            "reply": "知道了，我接着看。",
            "status": "completed",
            "persona_id": "companion_main",
            "persona_display_name": "陪伴主角色",
            "user_privacy_level": "local_only",
            "reply_privacy_level": "local_only",
            "memory_items_used": 0,
            "speech_style": None,
        },
    )

    client = TestClient(main_module.app)
    with client.websocket_connect("/ws/chat") as ws:
        assert ws.receive_json()["type"] == "ack"
        ws.send_json({
            "type": "audio_input_start",
            "payload": {
                "session_id": "ws-audio-soft-1",
                "audio_format": "wav",
                "reset_buffer": True,
            },
        })
        assert ws.receive_json()["type"] == "audio_state"

        chunk_b64 = base64.b64encode(b"RIFF....fakeaudio4").decode("ascii")
        ws.send_json({"type": "audio_chunk", "payload": {"session_id": "ws-audio-soft-1", "chunk_b64": chunk_b64}})
        assert ws.receive_json()["type"] == "audio_chunk_ack"

        ws.send_json({
            "type": "audio_commit",
            "payload": {
                "session_id": "ws-audio-soft-1",
                "persona_id": "companion_main",
                "workspace_id": "default",
                "auto_respond": True,
                "enable_transcript": True,
                "wake_word": "星黎",
                "interaction_mode": "ambient",
            },
        })
        transcribing = ws.receive_json()
        stt_final = ws.receive_json()
        preparing = ws.receive_json()
        route = ws.receive_json()
        delta1 = ws.receive_json()
        delta2 = ws.receive_json()
        final = ws.receive_json()

    assert transcribing["type"] == "audio_state"
    assert stt_final["type"] == "stt_final"
    assert stt_final["payload"]["auto_respond_effective"] is True
    assert stt_final["payload"]["gate_reason"] == "active_session_soft_allow"
    assert preparing["type"] == "audio_state"
    assert preparing["payload"]["phase"] == "preparing_reply"
    assert route["type"] == "route"
    assert delta1["type"] == "delta"
    assert delta2["type"] == "delta"
    assert final["type"] == "final"
    assert final["payload"]["status"] == "completed"


def test_ws_audio_commit_queues_when_previous_turn_active(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)
    main_module.AUDIO_INPUT_DIR.mkdir(parents=True, exist_ok=True)

    responses = iter([
        STTResult(text="第一句话", confidence=0.9, engine="fake_stt", model_name="tiny", audio_ref="a.wav", language="zh", duration_ms=120),
        STTResult(text="第二句话", confidence=0.9, engine="fake_stt", model_name="tiny", audio_ref="b.wav", language="zh", duration_ms=120),
    ])

    def fake_transcribe(audio_path_arg, *, language=None, prompt=None):
        return next(responses)

    def fake_stream_chat(*args, **kwargs):
        yield "好"

    monkeypatch.setattr(main_module.stt, "transcribe", fake_transcribe)
    monkeypatch.setattr(main_module.orchestrator, "prepare_turn", lambda **kwargs: _fake_prepared_turn(**kwargs))
    monkeypatch.setattr(main_module.ollama, "stream_chat", fake_stream_chat)
    monkeypatch.setattr(main_module.orchestrator, "finalize_turn", lambda **kwargs: {
        "reply": "好",
        "session_id": kwargs["prepared"].session_id,
        "workspace_id": kwargs["prepared"].workspace_id,
        "status": "completed",
        "persona_id": kwargs["prepared"].persona_id,
        "persona_display_name": "陪伴主角色",
        "user_privacy_level": "local_only",
        "reply_privacy_level": "local_only",
        "memory_items_used": 0,
        "speech_style": None,
    })

    client = TestClient(main_module.app)
    with client.websocket_connect("/ws/chat") as ws:
        assert ws.receive_json()["type"] == "ack"
        for idx in (1, 2):
            sid = f"ws-queue-{idx}"
            ws.send_json({"type": "audio_input_start", "payload": {"session_id": sid, "audio_format": "wav", "reset_buffer": True}})
            assert ws.receive_json()["type"] == "audio_state"
            chunk_b64 = base64.b64encode(f"audio-{idx}".encode()).decode("ascii")
            ws.send_json({"type": "audio_chunk", "payload": {"session_id": sid, "chunk_b64": chunk_b64}})
            assert ws.receive_json()["type"] == "audio_chunk_ack"

        ws.send_json({"type": "audio_commit", "payload": {"session_id": "ws-queue-1", "persona_id": "companion_main", "workspace_id": "default", "auto_respond": True}})
        assert ws.receive_json()["payload"]["phase"] == "transcribing"
        assert ws.receive_json()["type"] == "stt_final"
        assert ws.receive_json()["payload"]["phase"] == "preparing_reply"
        assert ws.receive_json()["type"] == "route"

        ws.send_json({"type": "audio_commit", "payload": {"session_id": "ws-queue-2", "persona_id": "companion_main", "workspace_id": "default", "auto_respond": True}})

        def recv_until(predicate, limit=40):
            for _ in range(limit):
                msg = ws.receive_json()
                if predicate(msg):
                    return msg
            raise AssertionError("did not receive expected websocket event in time")

        queued = recv_until(
            lambda msg: msg.get("type") == "audio_state"
            and msg.get("payload", {}).get("session_id") == "ws-queue-2"
            and msg.get("payload", {}).get("phase") == "queued"
        )
        assert queued["payload"]["phase"] == "queued"

        final_first = recv_until(
            lambda msg: msg.get("type") == "final"
            and msg.get("payload", {}).get("session_id") == "ws-queue-1"
        )
        assert final_first["type"] == "final"

        next_evt = recv_until(
            lambda msg: msg.get("type") == "audio_state"
            and msg.get("payload", {}).get("session_id") == "ws-queue-2"
            and msg.get("payload", {}).get("phase") == "transcribing"
        )
        assert next_evt["payload"]["phase"] == "transcribing"
