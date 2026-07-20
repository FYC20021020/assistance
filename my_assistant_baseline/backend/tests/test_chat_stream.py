import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

import backend.app.main as main_module
from backend.app.core.orchestrator import PreparedTurn


def _parse_sse_events(body: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    event_name = None
    data_lines: list[str] = []
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line:
            if event_name is not None:
                payload = json.loads("\n".join(data_lines)) if data_lines else {}
                events.append((event_name, payload))
            event_name = None
            data_lines = []
            continue
        if line.startswith("event: "):
            event_name = line[len("event: ") :]
        elif line.startswith("data: "):
            data_lines.append(line[len("data: ") :])
    if event_name is not None:
        payload = json.loads("\n".join(data_lines)) if data_lines else {}
        events.append((event_name, payload))
    return events


def test_chat_stream_success_writes_transcript_and_snapshot(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def fake_prepare_turn(**kwargs):
        return PreparedTurn(
            session_id=kwargs["session_id"],
            text=kwargs["text"],
            persona_id=kwargs["persona_id"],
            workspace_id=kwargs["workspace_id"],
            model_name=kwargs["model"],
            persona_profile=SimpleNamespace(display_name="陪伴主角色", voice_profile=None),
            assessment=None,
            request_event=SimpleNamespace(event_id="evt-stream-001"),
            user_envelope_hash="hash-user-001",
            last_snapshot=None,
            used_memories=[],
            recent_transcript_items_used=0,
            glossary_terms_used=[],
            messages=[{"role": "user", "content": kwargs["text"]}],
            session_state=kwargs.get("session_state"),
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
            "snapshot_base_event_id": "evt-stream-final-001",
            "persona_display_name": "陪伴主角色",
            "voice_profile_id": None,
            "recent_transcript_items_used": 0,
            "glossary_terms_used": [],
        }

    def fake_stream_chat(*, model, messages, options=None):
        assert model in {"qwen3:4b", "qwen3:8b"}
        yield "你好"
        yield "，世界"

    monkeypatch.setattr(main_module.orchestrator, "prepare_turn", fake_prepare_turn)
    monkeypatch.setattr(main_module.orchestrator, "finalize_turn", fake_finalize_turn)
    monkeypatch.setattr(main_module.ollama, "stream_chat", fake_stream_chat)

    client = TestClient(main_module.app)
    with client.stream(
        "POST",
        "/chat/stream",
        json={
            "message": "给我一个流式回复",
            "session_id": "stream-ok-1",
            "persona_id": "companion_main",
            "workspace_id": "default",
            "enable_transcript": True,
            "prefer_low_latency": False,
            "reset_session": True,
        },
    ) as resp:
        assert resp.status_code == 200
        body = "".join(resp.iter_text())

    events = _parse_sse_events(body)
    assert [name for name, _ in events] == ["meta", "delta", "delta", "final"]
    assert events[1][1]["delta"] == "你好"
    assert events[2][1]["delta"] == "，世界"
    assert events[3][1]["reply"] == "你好，世界"
    assert events[3][1]["transcript_written"] is True
    assert events[3][1]["turn_index"] == 1

    transcript_resp = client.get("/transcripts/stream-ok-1")
    assert transcript_resp.status_code == 200
    transcript_body = transcript_resp.json()
    assert transcript_body["total"] == 1
    assert transcript_body["items"][0]["assistant_text"] == "你好，世界"
    assert transcript_body["items"][0]["metadata"]["streaming"] is True
    assert transcript_body["items"][0]["metadata"]["chunk_count"] == 2

    session_resp = client.get("/sessions/stream-ok-1")
    assert session_resp.status_code == 200
    session_body = session_resp.json()
    assert session_body["turn_count"] == 1
    assert session_body["streaming_enabled"] is True


def test_chat_stream_error_rolls_back_new_session(monkeypatch, tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def fake_prepare_turn(**kwargs):
        return PreparedTurn(
            session_id=kwargs["session_id"],
            text=kwargs["text"],
            persona_id=kwargs["persona_id"],
            workspace_id=kwargs["workspace_id"],
            model_name=kwargs["model"],
            persona_profile=SimpleNamespace(display_name="主助手", voice_profile=None),
            assessment=None,
            request_event=SimpleNamespace(event_id="evt-stream-err-001"),
            user_envelope_hash="hash-user-err-001",
            last_snapshot=None,
            used_memories=[],
            recent_transcript_items_used=0,
            glossary_terms_used=[],
            messages=[{"role": "user", "content": kwargs["text"]}],
            session_state=kwargs.get("session_state"),
        )

    def fake_stream_chat(*, model, messages, options=None):
        yield "半截"
        raise RuntimeError("stream exploded")

    monkeypatch.setattr(main_module.orchestrator, "prepare_turn", fake_prepare_turn)
    monkeypatch.setattr(main_module.ollama, "stream_chat", fake_stream_chat)

    client = TestClient(main_module.app)
    with client.stream(
        "POST",
        "/chat/stream",
        json={
            "message": "这轮会失败",
            "session_id": "stream-err-1",
            "persona_id": "core",
            "workspace_id": "default",
            "enable_transcript": True,
            "reset_session": True,
        },
    ) as resp:
        assert resp.status_code == 200
        body = "".join(resp.iter_text())

    events = _parse_sse_events(body)
    assert [name for name, _ in events] == ["meta", "delta", "error"]
    assert events[-1][1]["message"] == "stream exploded"

    transcript_resp = client.get("/transcripts/stream-err-1")
    assert transcript_resp.status_code == 200
    assert transcript_resp.json()["total"] == 0

    session_resp = client.get("/sessions/stream-err-1")
    assert session_resp.status_code == 200
    session_body = session_resp.json()
    assert session_body["source"] == "absent"
    assert session_body["exists_in_memory"] is False
    assert session_body["exists_in_snapshot"] is False
