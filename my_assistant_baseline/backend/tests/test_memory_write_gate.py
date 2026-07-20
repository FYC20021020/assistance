from pathlib import Path

from backend.app.governance.policy_engine import PolicyEngine
from backend.app.memory.writer import MemoryWriter
from backend.app.schemas.core import (
    DecisionContext,
    EgressLevel,
    Envelope,
    EnvelopeType,
    GovernanceInfo,
    MemoryKind,
    MemoryScope,
    PrivacyLevel,
    Provenance,
    SourceType,
)


def test_memory_write_gate_allows_explicit_low_risk(tmp_path: Path):
    writer = MemoryWriter(memory_dir=tmp_path, policy_engine=PolicyEngine())

    env = Envelope(
        type=EnvelopeType.MEMORY_ITEM,
        content="我更喜欢中文回答，而且希望回答直接一点。",
        provenance=Provenance(source_type=SourceType.USER),
        governance=GovernanceInfo(
            privacy_level=PrivacyLevel.SHAREABLE,
            egress_cap=EgressLevel.LOCAL_ONLY,
        ),
    ).ensure_hash()

    record = writer.build_record(
        env,
        scope=MemoryScope.PERSONA_PRIVATE,
        kind=MemoryKind.NOTE,
        workspace_id="default",
        persona_id="core",
        write_reason="test_explicit_write",
    )

    decision, written = writer.write(
        record,
        DecisionContext(
            session_id="s1",
            workspace_id="default",
            persona_id="core",
            explicit_user_intent=True,
            destination_egress=EgressLevel.LOCAL_ONLY,
        ),
    )

    assert decision.outcome.value == "ALLOW"
    assert written is not None
    assert writer.path.exists()


def test_memory_write_gate_denies_secret_credentials(tmp_path: Path):
    writer = MemoryWriter(memory_dir=tmp_path, policy_engine=PolicyEngine())

    env = Envelope(
        type=EnvelopeType.MEMORY_ITEM,
        content="sk-abcdefghijklmnopqrstuvwxyz123456",
        provenance=Provenance(source_type=SourceType.USER),
        governance=GovernanceInfo(
            privacy_level=PrivacyLevel.SECRET_CREDENTIAL,
            egress_cap=EgressLevel.LOCAL_ONLY,
        ),
    ).ensure_hash()

    record = writer.build_record(
        env,
        scope=MemoryScope.PERSONA_PRIVATE,
        kind=MemoryKind.NOTE,
        workspace_id="default",
        persona_id="core",
        write_reason="test_secret_write",
    )

    decision, written = writer.write(
        record,
        DecisionContext(
            session_id="s1",
            workspace_id="default",
            persona_id="core",
            explicit_user_intent=True,
            destination_egress=EgressLevel.LOCAL_ONLY,
        ),
    )

    assert decision.outcome.value == "DENY"
    assert written is None