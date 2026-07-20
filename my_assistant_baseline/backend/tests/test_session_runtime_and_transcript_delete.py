from fastapi.testclient import TestClient

import backend.app.main as main_module
from backend.app.core.session_state import SessionState


def test_session_runtime_endpoint_and_transcript_delete(tmp_path):
    main_module._session_states.clear()
    main_module.transcripts.path = tmp_path / "transcripts.jsonl"
    main_module.snapshots.snapshot_dir = tmp_path / "snapshots"
    main_module.snapshots.snapshot_dir.mkdir(parents=True, exist_ok=True)

    state = SessionState(session_id="sess-debug", workspace_id="default", active_persona_id="core")
    state.turn_count = 3
    state.last_route_reason = "complexity:auto"
    state.last_user_text = "测试查看 session"
    main_module._persist_session_state(state)

    main_module.transcripts.append_turn(
        session_id="sess-debug",
        turn_index=1,
        workspace_id="default",
        persona_id="core",
        persona_display_name="主助手",
        model_alias="main_assistant",
        model_name="qwen3:8b",
        model_tier="strong",
        route_reason="complexity:auto",
        user_text="你好",
        assistant_text="你好",
    )

    client = TestClient(main_module.app)

    resp = client.get('/sessions/sess-debug')
    assert resp.status_code == 200
    data = resp.json()
    assert data['source'] in {'in_memory', 'snapshot'}
    assert data['turn_count'] == 3
    assert data['active_persona_id'] == 'core'

    resp = client.delete('/transcripts/sess-debug')
    assert resp.status_code == 200
    payload = resp.json()
    assert payload['deleted_count'] == 1

    resp = client.get('/transcripts/sess-debug')
    assert resp.status_code == 200
    assert resp.json()['total'] == 0
