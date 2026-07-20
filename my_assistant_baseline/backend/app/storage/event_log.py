from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Optional

from backend.app.governance.policy_engine import PolicyEngine
from backend.app.observability.redaction import SimplePrivacyClassifier
from backend.app.schemas.core import (
    ActionType,
    ContentForm,
    DecisionContext,
    Envelope,
    EventRecord,
    PolicyDecision,
)


class EventLog:
    def __init__(
        self,
        log_dir: str | Path,
        policy_engine: PolicyEngine,
        classifier: Optional[SimplePrivacyClassifier] = None,
        filename: str = "events.jsonl",
    ) -> None:
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.log_dir / filename
        self.policy_engine = policy_engine
        self.classifier = classifier or SimplePrivacyClassifier()
        self._lock = threading.Lock()
        self._last_hash = self._read_last_hash()

    def append(
        self,
        *,
        kind: str,
        session_id: str,
        workspace_id: str = "default",
        persona_id: str = "core",
        envelope: Optional[Envelope] = None,
        decision: Optional[PolicyDecision] = None,
        payload: Optional[dict[str, Any]] = None,
    ) -> EventRecord:
        public_payload = payload or {}

        if envelope is not None:
            if envelope.hash is None:
                envelope.ensure_hash()

            log_ctx = DecisionContext(
                session_id=session_id,
                workspace_id=workspace_id,
                persona_id=persona_id,
            )
            log_decision = self.policy_engine.decide(
                action=ActionType.LOG_WRITE,
                envelope=envelope,
                ctx=log_ctx,
            )

            preview = None
            if log_decision.allowed_form == ContentForm.SUMMARY:
                preview = self.classifier.summarize_text(envelope.content)
            elif log_decision.allowed_form == ContentForm.REDACTED:
                preview = self.classifier.redact_text(envelope.content)

            envelope_meta = {
                "envelope_id": envelope.id,
                "envelope_type": envelope.type.value,
                "envelope_hash": envelope.hash,
                "source_type": envelope.provenance.source_type.value,
                "privacy_level": envelope.governance.privacy_level.value,
                "trust_level": envelope.governance.trust_level.value,
                "tags": envelope.tags,
            }

            # 关键收紧点：
            # 用户输入与记忆条目不记录 content_preview，避免把正文打进日志。
            if preview is not None and envelope.type.value not in {"USER_MESSAGE", "MEMORY_ITEM"}:
                envelope_meta["content_preview"] = preview

            public_payload = {**public_payload, "envelope": envelope_meta}

        record = EventRecord(
            kind=kind,
            session_id=session_id,
            workspace_id=workspace_id,
            persona_id=persona_id,
            public_payload=public_payload,
            decision=decision,
            prev_hash=self._last_hash,
        ).ensure_hash()

        with self._lock:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record.model_dump(mode="json"), ensure_ascii=False) + "\n")
            self._last_hash = record.hash

        return record

    def _read_last_hash(self) -> Optional[str]:
        if not self.path.exists():
            return None

        last_line = None
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    last_line = line.strip()

        if not last_line:
            return None

        try:
            data = json.loads(last_line)
            return data.get("hash")
        except Exception:
            return None