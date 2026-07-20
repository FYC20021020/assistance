from pathlib import Path

from backend.app.governance.policy_engine import PolicyEngine
from backend.app.memory.compactor import MemoryCompactor
from backend.app.memory.writer import MemoryWriter
from backend.app.schemas.core import (
    DecisionContext,
    EgressLevel,
    Envelope,
    EnvelopeType,
    GovernanceInfo,
    MemoryKind,
    MemoryScope,
    Provenance,
    SourceType,
)


def test_compactor_supersedes_duplicate_preferences(tmp_path: Path):
    writer = MemoryWriter(memory_dir=tmp_path, policy_engine=PolicyEngine())

    for content in [
        "以后默认用中文回答。",
        "默认用中文回答",
    ]:
        env = Envelope(
            type=EnvelopeType.MEMORY_ITEM,
            content=content,
            provenance=Provenance(source_type=SourceType.USER),
            governance=GovernanceInfo(),
        ).ensure_hash()
        record = writer.build_record(
            env,
            scope=MemoryScope.USER_PROFILE,
            kind=MemoryKind.PREFERENCE,
            workspace_id="default",
            persona_id="core",
            write_reason="test_pref",
        )
        writer.write(
            record,
            DecisionContext(
                session_id="s1",
                workspace_id="default",
                persona_id="core",
                explicit_user_intent=True,
                destination_egress=EgressLevel.LOCAL_ONLY,
            ),
        )

    report = MemoryCompactor(memory_dir=tmp_path).run()
    records = writer.list_records()
    active = [rec for rec in records if rec.status.value == "active"]
    superseded = [rec for rec in records if rec.status.value == "superseded"]

    assert report.superseded >= 1
    assert len(active) == 1
    assert len(superseded) == 1
