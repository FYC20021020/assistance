from __future__ import annotations

from pydantic import BaseModel

from backend.app.schemas.core import MemoryKind, MemoryLayer, MemoryScope


class MemoryRetentionRule(BaseModel):
    kind: MemoryKind
    default_scope: MemoryScope
    default_layer: MemoryLayer
    ttl_days: int = 0
    review_after_days: int = 0
    default_importance: int = 1
    retention_class: str
    allow_upsert: bool = False


class CandidateCaptureRule(BaseModel):
    kind: MemoryKind
    min_confidence: float = 0.65
    auto_promote_hits: int = 2
    enabled: bool = True
    capture_scope: MemoryScope


DEFAULT_MEMORY_RULES: dict[MemoryKind, MemoryRetentionRule] = {
    MemoryKind.PREFERENCE: MemoryRetentionRule(
        kind=MemoryKind.PREFERENCE,
        default_scope=MemoryScope.USER_PROFILE,
        default_layer=MemoryLayer.LONG_TERM,
        ttl_days=0,
        review_after_days=180,
        default_importance=5,
        retention_class="profile_preference",
        allow_upsert=True,
    ),
    MemoryKind.FACT: MemoryRetentionRule(
        kind=MemoryKind.FACT,
        default_scope=MemoryScope.PERSONA_PRIVATE,
        default_layer=MemoryLayer.LONG_TERM,
        ttl_days=0,
        review_after_days=180,
        default_importance=4,
        retention_class="stable_fact",
        allow_upsert=False,
    ),
    MemoryKind.NOTE: MemoryRetentionRule(
        kind=MemoryKind.NOTE,
        default_scope=MemoryScope.PERSONA_PRIVATE,
        default_layer=MemoryLayer.LONG_TERM,
        ttl_days=0,
        review_after_days=90,
        default_importance=2,
        retention_class="review_note",
        allow_upsert=False,
    ),
    MemoryKind.TASK_STATE: MemoryRetentionRule(
        kind=MemoryKind.TASK_STATE,
        default_scope=MemoryScope.WORKSPACE,
        default_layer=MemoryLayer.SHORT_TERM,
        ttl_days=14,
        review_after_days=0,
        default_importance=3,
        retention_class="task_state",
        allow_upsert=True,
    ),
    MemoryKind.SKILL: MemoryRetentionRule(
        kind=MemoryKind.SKILL,
        default_scope=MemoryScope.USER_PROFILE,
        default_layer=MemoryLayer.LONG_TERM,
        ttl_days=0,
        review_after_days=180,
        default_importance=3,
        retention_class="skill",
        allow_upsert=False,
    ),
    MemoryKind.RELATION: MemoryRetentionRule(
        kind=MemoryKind.RELATION,
        default_scope=MemoryScope.RELATIONSHIP_TRACE,
        default_layer=MemoryLayer.LONG_TERM,
        ttl_days=0,
        review_after_days=120,
        default_importance=3,
        retention_class="relationship",
        allow_upsert=False,
    ),
    MemoryKind.AFFECT: MemoryRetentionRule(
        kind=MemoryKind.AFFECT,
        default_scope=MemoryScope.AFFECT_TRACE,
        default_layer=MemoryLayer.SHORT_TERM,
        ttl_days=14,
        review_after_days=0,
        default_importance=1,
        retention_class="affect_trace",
        allow_upsert=False,
    ),
    MemoryKind.REFLECTION: MemoryRetentionRule(
        kind=MemoryKind.REFLECTION,
        default_scope=MemoryScope.REFLECTION,
        default_layer=MemoryLayer.LONG_TERM,
        ttl_days=0,
        review_after_days=30,
        default_importance=2,
        retention_class="reflection",
        allow_upsert=False,
    ),
}


DEFAULT_CANDIDATE_RULES: dict[MemoryKind, CandidateCaptureRule] = {
    MemoryKind.PREFERENCE: CandidateCaptureRule(
        kind=MemoryKind.PREFERENCE,
        min_confidence=0.64,
        auto_promote_hits=2,
        enabled=True,
        capture_scope=MemoryScope.USER_PROFILE,
    ),
    MemoryKind.FACT: CandidateCaptureRule(
        kind=MemoryKind.FACT,
        min_confidence=0.72,
        auto_promote_hits=2,
        enabled=True,
        capture_scope=MemoryScope.PERSONA_PRIVATE,
    ),
    MemoryKind.NOTE: CandidateCaptureRule(
        kind=MemoryKind.NOTE,
        min_confidence=0.78,
        auto_promote_hits=3,
        enabled=False,
        capture_scope=MemoryScope.PERSONA_PRIVATE,
    ),
    MemoryKind.TASK_STATE: CandidateCaptureRule(
        kind=MemoryKind.TASK_STATE,
        min_confidence=0.82,
        auto_promote_hits=999,
        enabled=False,
        capture_scope=MemoryScope.WORKSPACE,
    ),
}


def get_retention_rule(kind: MemoryKind) -> MemoryRetentionRule:
    return DEFAULT_MEMORY_RULES.get(kind, DEFAULT_MEMORY_RULES[MemoryKind.NOTE])


def get_candidate_rule(kind: MemoryKind) -> CandidateCaptureRule:
    return DEFAULT_CANDIDATE_RULES.get(
        kind,
        CandidateCaptureRule(kind=kind, enabled=False, capture_scope=MemoryScope.PERSONA_PRIVATE),
    )
