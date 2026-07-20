from pathlib import Path

from backend.app.schemas.core import SnapshotRecord
from backend.app.storage.snapshots import SnapshotStore


def test_snapshot_flow_roundtrip(tmp_path: Path):
    store = SnapshotStore(snapshot_dir=tmp_path)

    snapshot = SnapshotRecord(
        scope="session",
        key="s1",
        state={
            "last_request_event_id": "evt-001",
            "last_response_event_id": "evt-002",
            "last_memory_write_id": "mem-001",
            "memory_command_detected": True,
        },
        base_event_id="evt-002",
    )

    saved_path = store.save(snapshot)
    assert saved_path.exists()

    loaded = store.load(scope="session", key="s1")
    assert loaded is not None
    assert loaded.key == "s1"
    assert loaded.base_event_id == "evt-002"
    assert loaded.state["last_memory_write_id"] == "mem-001"
    assert loaded.state["memory_command_detected"] is True