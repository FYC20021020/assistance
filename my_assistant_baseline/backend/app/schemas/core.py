from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from enum import Enum
from hashlib import sha256
from typing import Any, Optional
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def stable_dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)


class EnvelopeType(str, Enum):
    USER_MESSAGE = "USER_MESSAGE"
    TOOL_RESULT = "TOOL_RESULT"
    DOC_CHUNK = "DOC_CHUNK"
    MEMORY_ITEM = "MEMORY_ITEM"
    MODEL_OUTPUT = "MODEL_OUTPUT"
    SUMMARY = "SUMMARY"


class SourceType(str, Enum):
    USER = "user"
    LOCAL_FILE = "local_file"
    WEB = "web"
    TOOL = "tool"
    SYSTEM = "system"


class PrivacyLevel(str, Enum):
    PUBLIC = "PUBLIC"
    SHAREABLE = "SHAREABLE"
    LOCAL_PRIVATE = "LOCAL_PRIVATE"
    STRICT_PRIVATE = "STRICT_PRIVATE"
    SECRET_CREDENTIAL = "SECRET_CREDENTIAL"


class TrustLevel(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    UNTRUSTED = "UNTRUSTED"


class EgressLevel(str, Enum):
    LOCAL_ONLY = "LOCAL_ONLY"
    LOCAL_PREFERRED = "LOCAL_PREFERRED"
    NETWORK_READ = "NETWORK_READ"
    CLOUD_INFERENCE = "CLOUD_INFERENCE"
    EXTERNAL_SYNC = "EXTERNAL_SYNC"


class LogMode(str, Enum):
    NONE = "NONE"
    REDACTED = "REDACTED"
    SUMMARY_ONLY = "SUMMARY_ONLY"


class ActionType(str, Enum):
    MEMORY_WRITE = "MEMORY_WRITE"
    CONTEXT_INJECT = "CONTEXT_INJECT"
    TOOL_CALL = "TOOL_CALL"
    EGRESS_SEND = "EGRESS_SEND"
    LOG_WRITE = "LOG_WRITE"


class DecisionOutcome(str, Enum):
    ALLOW = "ALLOW"
    ALLOW_WITH_TRANSFORM = "ALLOW_WITH_TRANSFORM"
    DENY = "DENY"


class ContentForm(str, Enum):
    FULL = "FULL"
    SUMMARY = "SUMMARY"
    REDACTED = "REDACTED"
    NONE = "NONE"


class MemoryScope(str, Enum):
    SHARED = "shared"
    WORLD_SHARED = "world_shared"
    PERSONA_PRIVATE = "persona_private"
    WORKSPACE = "workspace"
    USER_PROFILE = "user_profile"
    REFLECTION = "reflection"
    AFFECT_TRACE = "affect_trace"
    RELATIONSHIP_TRACE = "relationship_trace"


class MemoryKind(str, Enum):
    FACT = "fact"
    PREFERENCE = "preference"
    SKILL = "skill"
    TASK_STATE = "task_state"
    RELATION = "relation"
    AFFECT = "affect"
    REFLECTION = "reflection"
    NOTE = "note"


class MemoryLayer(str, Enum):
    SHORT_TERM = "short_term"
    LONG_TERM = "long_term"
    CANDIDATE = "candidate"


class MemoryStatus(str, Enum):
    ACTIVE = "active"
    STALE = "stale"
    ARCHIVED = "archived"
    SUPERSEDED = "superseded"
    DELETED = "deleted"
    REJECTED = "rejected"


class Provenance(BaseModel):
    source_type: SourceType
    source_ref: Optional[str] = None
    captured_at: datetime = Field(default_factory=utc_now)


class RollbackInfo(BaseModel):
    eligible: bool = True
    reason: Optional[str] = None


class GovernanceInfo(BaseModel):
    privacy_level: PrivacyLevel = PrivacyLevel.SHAREABLE
    trust_level: TrustLevel = TrustLevel.HIGH
    egress_cap: EgressLevel = EgressLevel.LOCAL_ONLY
    allow_logging: LogMode = LogMode.REDACTED
    ttl_days: int = 0
    rollback: RollbackInfo = Field(default_factory=RollbackInfo)


class Envelope(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    type: EnvelopeType
    content: str
    provenance: Provenance
    governance: GovernanceInfo = Field(default_factory=GovernanceInfo)
    tags: list[str] = Field(default_factory=list)
    hash: Optional[str] = None

    def ensure_hash(self) -> "Envelope":
        payload = {
            "id": self.id,
            "type": self.type.value,
            "content": self.content,
            "provenance": self.provenance.model_dump(mode="json"),
            "governance": self.governance.model_dump(mode="json"),
            "tags": self.tags,
        }
        self.hash = sha256(stable_dumps(payload).encode("utf-8")).hexdigest()
        return self


class PrivacyAssessment(BaseModel):
    level: PrivacyLevel
    confidence: float
    tags: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    trust_level: TrustLevel = TrustLevel.HIGH
    recommended_log_mode: LogMode = LogMode.REDACTED


class DecisionContext(BaseModel):
    session_id: str
    workspace_id: str = "default"
    persona_id: str = "core"
    destination_egress: EgressLevel = EgressLevel.LOCAL_ONLY
    explicit_user_intent: bool = False
    allow_automatic_low_risk: bool = False
    meta: dict[str, Any] = Field(default_factory=dict)


class PolicyDecision(BaseModel):
    action: ActionType
    outcome: DecisionOutcome
    allowed_form: ContentForm = ContentForm.NONE
    rule_id: str
    reasons: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    policy_version: str = "v3.0"
    decided_at: datetime = Field(default_factory=utc_now)


class EventRecord(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    kind: str
    ts: datetime = Field(default_factory=utc_now)
    session_id: str
    workspace_id: str = "default"
    persona_id: str = "core"
    public_payload: dict[str, Any] = Field(default_factory=dict)
    decision: Optional[PolicyDecision] = None
    prev_hash: Optional[str] = None
    hash: Optional[str] = None
    schema_version: str = "1.0"

    def ensure_hash(self) -> "EventRecord":
        payload = {
            "event_id": self.event_id,
            "kind": self.kind,
            "ts": self.ts.isoformat(),
            "session_id": self.session_id,
            "workspace_id": self.workspace_id,
            "persona_id": self.persona_id,
            "public_payload": self.public_payload,
            "decision": self.decision.model_dump(mode="json") if self.decision else None,
            "prev_hash": self.prev_hash,
            "schema_version": self.schema_version,
        }
        self.hash = sha256(stable_dumps(payload).encode("utf-8")).hexdigest()
        return self


class SnapshotRecord(BaseModel):
    scope: str
    key: str
    state: dict[str, Any]
    created_at: datetime = Field(default_factory=utc_now)
    base_event_id: Optional[str] = None
    snapshot_version: str = "1.0"


class MemoryRecord(BaseModel):
    memory_id: str = Field(default_factory=lambda: str(uuid4()))
    scope: MemoryScope
    kind: MemoryKind
    layer: MemoryLayer = MemoryLayer.LONG_TERM
    status: MemoryStatus = MemoryStatus.ACTIVE
    envelope: Envelope
    workspace_id: str = "default"
    persona_id: str = "core"
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    expires_at: Optional[datetime] = None
    review_after: Optional[datetime] = None
    source_event_id: Optional[str] = None
    source_session_id: Optional[str] = None
    confidence: float = 0.5
    importance: int = 1
    last_accessed_at: Optional[datetime] = None
    access_count: int = 0
    write_reason: Optional[str] = None
    classifier_version: Optional[str] = None
    retention_class: Optional[str] = None
    summary_of: list[str] = Field(default_factory=list)
    supersedes: list[str] = Field(default_factory=list)
    superseded_by: Optional[str] = None
    candidate_key: Optional[str] = None
    candidate_hits: int = 1
    candidate_promoted: bool = False
    candidate_rejected_reason: Optional[str] = None

    @staticmethod
    def compute_expiry(ttl_days: int) -> Optional[datetime]:
        if ttl_days <= 0:
            return None
        return utc_now() + timedelta(days=ttl_days)

    @staticmethod
    def compute_review_after(review_days: int) -> Optional[datetime]:
        if review_days <= 0:
            return None
        return utc_now() + timedelta(days=review_days)

    def is_expired(self, now: Optional[datetime] = None) -> bool:
        if self.expires_at is None:
            return False
        now = now or utc_now()
        return self.expires_at <= now

    def is_review_due(self, now: Optional[datetime] = None) -> bool:
        if self.review_after is None:
            return False
        now = now or utc_now()
        return self.review_after <= now

    def is_active(self, now: Optional[datetime] = None) -> bool:
        if self.status != MemoryStatus.ACTIVE:
            return False
        return not self.is_expired(now=now)

    def is_retrievable(self, now: Optional[datetime] = None) -> bool:
        if self.layer == MemoryLayer.CANDIDATE:
            return False
        return self.is_active(now=now)

    def touch(self) -> None:
        self.last_accessed_at = utc_now()
        self.access_count += 1
        self.updated_at = utc_now()
