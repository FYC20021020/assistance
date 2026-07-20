from pathlib import Path

from backend.app.governance.policy_engine import PolicyEngine
from backend.app.memory.retriever import MemoryRetriever
from backend.app.memory.writer import MemoryWriter
from backend.app.observability.redaction import SimplePrivacyClassifier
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


def test_omniscient_persona_can_read_other_persona_private_memory(tmp_path: Path):
    policy = PolicyEngine()
    writer = MemoryWriter(memory_dir=tmp_path, policy_engine=policy)
    retriever = MemoryRetriever(memory_dir=tmp_path, policy_engine=policy, classifier=SimplePrivacyClassifier())

    env = Envelope(
        type=EnvelopeType.MEMORY_ITEM,
        content="这是角色A独有的设定记忆。",
        provenance=Provenance(source_type=SourceType.USER),
        governance=GovernanceInfo(),
    ).ensure_hash()
    record = writer.build_record(
        env,
        scope=MemoryScope.PERSONA_PRIVATE,
        kind=MemoryKind.FACT,
        workspace_id="default",
        persona_id="role_a",
        write_reason="seed",
    )
    writer.write(
        record,
        DecisionContext(
            session_id="s1",
            workspace_id="default",
            persona_id="role_a",
            explicit_user_intent=True,
            destination_egress=EgressLevel.LOCAL_ONLY,
        ),
    )

    normal_ctx = DecisionContext(session_id="s2", workspace_id="default", persona_id="role_b", destination_egress=EgressLevel.LOCAL_ONLY)
    omni_ctx = DecisionContext(
        session_id="s3",
        workspace_id="default",
        persona_id="omniscient",
        destination_egress=EgressLevel.LOCAL_ONLY,
        meta={"is_omniscient": True},
    )

    assert retriever.search("独有设定", normal_ctx, limit=5) == []
    assert len(retriever.search("独有设定", omni_ctx, limit=5)) == 1
