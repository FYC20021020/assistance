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
    PrivacyLevel,
    Provenance,
    SourceType,
)


def test_memory_retrieval_cn_prefers_chinese_style_memory(tmp_path: Path):
    policy = PolicyEngine()
    classifier = SimplePrivacyClassifier()
    writer = MemoryWriter(memory_dir=tmp_path, policy_engine=policy)
    retriever = MemoryRetriever(memory_dir=tmp_path, policy_engine=policy, classifier=classifier)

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
        write_reason="test_cn_memory",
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

    ctx = DecisionContext(
        session_id="s1",
        workspace_id="default",
        persona_id="core",
        destination_egress=EgressLevel.LOCAL_ONLY,
    )

    results = retriever.search("你记得我的回答偏好吗？", ctx, limit=5)
    assert len(results) >= 1

    context_text, kept = retriever.build_context("你记得我的回答偏好吗？", ctx, limit=5)
    assert len(kept) >= 1
    assert "中文回答" in context_text or "直接一点" in context_text