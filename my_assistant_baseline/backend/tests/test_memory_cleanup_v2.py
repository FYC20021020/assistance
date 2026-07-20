from datetime import timedelta
from pathlib import Path

from backend.app.governance.policy_engine import PolicyEngine
from backend.app.memory.cleanup import MemoryCleanup
from backend.app.memory.writer import MemoryWriter
from backend.app.schemas.core import (
    DecisionContext,
    EgressLevel,
    Envelope,
    EnvelopeType,
    GovernanceInfo,
    MemoryKind,
    MemoryLayer,
    MemoryScope,
    Provenance,
    SourceType,
    utc_now,
)


def test_cleanup_archives_old_short_term_state(tmp_path: Path):
    writer = MemoryWriter(memory_dir=tmp_path, policy_engine=PolicyEngine())
    env = Envelope(
        type=EnvelopeType.MEMORY_ITEM,
        content="这周先做 classifier。",
        provenance=Provenance(source_type=SourceType.USER),
        governance=GovernanceInfo(ttl_days=1),
    ).ensure_hash()
    record = writer.build_record(
        env,
        scope=MemoryScope.WORKSPACE,
        kind=MemoryKind.TASK_STATE,
        workspace_id="proj",
        persona_id="core",
        write_reason="test_task_state",
        layer=MemoryLayer.SHORT_TERM,
    )
    record.created_at = utc_now() - timedelta(days=40)
    record.updated_at = record.created_at
    record.expires_at = utc_now() - timedelta(days=1)
    writer.write(
        record,
        DecisionContext(
            session_id="s1",
            workspace_id="proj",
            persona_id="core",
            explicit_user_intent=True,
            destination_egress=EgressLevel.LOCAL_ONLY,
        ),
    )

    report = MemoryCleanup(memory_dir=tmp_path).run()
    records = writer.list_records()
    assert report.archived >= 1
    assert records[0].status.value == "archived"
