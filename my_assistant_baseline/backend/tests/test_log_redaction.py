import json
from pathlib import Path

from backend.app.governance.policy_engine import PolicyEngine
from backend.app.observability.redaction import SimplePrivacyClassifier
from backend.app.schemas.core import (
    Envelope,
    EnvelopeType,
    GovernanceInfo,
    Provenance,
    SourceType,
)
from backend.app.storage.event_log import EventLog


def test_event_log_hides_user_and_memory_previews_but_keeps_model_preview(tmp_path: Path):
    classifier = SimplePrivacyClassifier()
    policy = PolicyEngine()
    log = EventLog(log_dir=tmp_path, policy_engine=policy, classifier=classifier)

    user_env = Envelope(
        type=EnvelopeType.USER_MESSAGE,
        content="这是我的邮箱 test@example.com，请记住。",
        provenance=Provenance(source_type=SourceType.USER),
        governance=GovernanceInfo(),
    ).ensure_hash()

    model_env = Envelope(
        type=EnvelopeType.MODEL_OUTPUT,
        content="收到，联系邮箱是 test@example.com。",
        provenance=Provenance(source_type=SourceType.SYSTEM),
        governance=GovernanceInfo(),
    ).ensure_hash()

    log.append(kind="request_received", session_id="s1", envelope=user_env)
    log.append(kind="response_emitted", session_id="s1", envelope=model_env)

    lines = log.path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2

    first = json.loads(lines[0])
    second = json.loads(lines[1])

    first_env = first["public_payload"]["envelope"]
    second_env = second["public_payload"]["envelope"]

    assert "content_preview" not in first_env
    assert "content_preview" in second_env
    assert "[REDACTED_EMAIL]" in second_env["content_preview"]