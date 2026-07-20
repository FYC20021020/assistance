from pathlib import Path

from backend.app.governance.policy_engine import PolicyEngine
from backend.app.memory.classifier import MemoryClassifier
from backend.app.memory.manager import MemoryManager
from backend.app.memory.writer import MemoryWriter
from backend.app.schemas.core import Envelope, EnvelopeType, GovernanceInfo, Provenance, SourceType


def test_candidate_promotes_after_repeated_preference(tmp_path: Path):
    writer = MemoryWriter(memory_dir=tmp_path, policy_engine=PolicyEngine())
    manager = MemoryManager(memory_writer=writer, classifier=MemoryClassifier())

    for idx in range(2):
        env = Envelope(
            type=EnvelopeType.MEMORY_ITEM,
            content="我更喜欢中文回答，而且解释尽量详细。",
            provenance=Provenance(source_type=SourceType.USER, source_ref=f"evt-{idx}"),
            governance=GovernanceInfo(),
        ).ensure_hash()
        manager.capture_candidate_from_turn(
            envelope=env,
            session_id=f"s{idx}",
            workspace_id="default",
            persona_id="core",
            source_event_id=f"evt-{idx}",
        )

    records = writer.list_records()
    active_long_term = [rec for rec in records if rec.layer.value == "long_term" and rec.status.value == "active"]
    archived_candidates = [rec for rec in records if rec.layer.value == "candidate" and rec.status.value == "archived"]

    assert len(active_long_term) == 1
    assert active_long_term[0].kind.value == "preference"
    assert len(archived_candidates) >= 1
