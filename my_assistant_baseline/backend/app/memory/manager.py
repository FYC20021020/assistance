from __future__ import annotations

from collections import Counter
from typing import Optional

from backend.app.memory.classifier import CandidateCaptureDecision, MemoryClassificationResult, MemoryClassifier
from backend.app.memory.compactor import MemoryCompactor
from backend.app.memory.writer import MemoryWriter
from backend.app.schemas.core import (
    DecisionContext,
    EgressLevel,
    Envelope,
    MemoryLayer,
    MemoryRecord,
    MemoryStatus,
    PolicyDecision,
    utc_now,
)


class MemoryManager:
    def __init__(self, memory_writer: MemoryWriter, classifier: MemoryClassifier, compactor: Optional[MemoryCompactor] = None) -> None:
        self.memory_writer = memory_writer
        self.classifier = classifier
        self.compactor = compactor

    def save_explicit_memory(
        self,
        *,
        envelope: Envelope,
        session_id: str,
        workspace_id: str,
        persona_id: str,
        source_event_id: str,
    ) -> tuple[Optional[PolicyDecision], Optional[MemoryRecord], MemoryClassificationResult]:
        classification = self.classifier.classify(
            envelope.content,
            explicit_save=True,
            persona_id=persona_id,
            workspace_id=workspace_id,
        )
        if not classification.should_write:
            return None, None, classification

        envelope.governance.ttl_days = classification.ttl_days
        record = self.memory_writer.build_record(
            envelope,
            scope=classification.scope,
            kind=classification.kind,
            workspace_id=workspace_id,
            persona_id=persona_id,
            write_reason="explicit_user_memory_command",
            layer=classification.layer,
            source_event_id=source_event_id,
            source_session_id=session_id,
            confidence=classification.confidence,
            importance=classification.importance,
            review_after_days=classification.review_after_days,
            classifier_version=classification.classifier_version,
            retention_class=classification.retention_class,
        )
        ctx = DecisionContext(
            session_id=session_id,
            workspace_id=workspace_id,
            persona_id=persona_id,
            explicit_user_intent=True,
            destination_egress=EgressLevel.LOCAL_ONLY,
        )
        if classification.should_upsert:
            decision, written = self.memory_writer.upsert(record, ctx)
        else:
            decision, written = self.memory_writer.write(record, ctx)
        return decision, written, classification

    def capture_candidate_from_turn(
        self,
        *,
        envelope: Envelope,
        session_id: str,
        workspace_id: str,
        persona_id: str,
        source_event_id: str,
    ) -> tuple[Optional[PolicyDecision], Optional[MemoryRecord], MemoryClassificationResult, CandidateCaptureDecision]:
        classification, capture_decision = self.classifier.classify_candidate(
            envelope.content,
            persona_id=persona_id,
            workspace_id=workspace_id,
        )
        if not capture_decision.should_capture:
            return None, None, classification, capture_decision

        envelope.governance.ttl_days = 0
        candidate_key = self._candidate_key(classification.kind.value, classification.scope.value, persona_id, workspace_id, envelope.content)
        temp_record = self.memory_writer.build_record(
            envelope,
            scope=classification.scope,
            kind=classification.kind,
            workspace_id=workspace_id,
            persona_id=persona_id,
            write_reason="auto_candidate_from_turn",
            layer=MemoryLayer.CANDIDATE,
            source_event_id=source_event_id,
            source_session_id=session_id,
            confidence=classification.confidence,
            importance=classification.importance,
            review_after_days=classification.review_after_days,
            classifier_version=classification.classifier_version,
            retention_class=f"candidate::{classification.retention_class}",
            candidate_key=candidate_key,
            candidate_hits=1,
        )
        temp_record.candidate_hits = self.memory_writer.next_candidate_hits(temp_record)
        ctx = DecisionContext(
            session_id=session_id,
            workspace_id=workspace_id,
            persona_id=persona_id,
            explicit_user_intent=False,
            allow_automatic_low_risk=True,
            destination_egress=EgressLevel.LOCAL_ONLY,
        )
        decision, written = self.memory_writer.upsert(temp_record, ctx, threshold=0.86)
        if written is None:
            return decision, None, classification, capture_decision

        if written.candidate_hits >= capture_decision.auto_promote_hits:
            promoted = self._promote_candidate_record(written.memory_id, session_id=session_id)
            if promoted is not None:
                classification.layer = MemoryLayer.LONG_TERM
                return decision, promoted, classification, capture_decision
        return decision, written, classification, capture_decision

    def list_candidates(self, *, persona_id: Optional[str] = None) -> list[MemoryRecord]:
        candidates = self.memory_writer.find_active_candidates(persona_id=persona_id)
        return sorted(candidates, key=lambda rec: rec.updated_at, reverse=True)

    def promote_candidate(self, memory_id: str, *, session_id: str = "manual-review") -> Optional[MemoryRecord]:
        return self._promote_candidate_record(memory_id, session_id=session_id)

    def reject_candidate(self, memory_id: str, *, reason: str = "manual_reject") -> Optional[MemoryRecord]:
        records = self.memory_writer.list_records()
        target: Optional[MemoryRecord] = None
        for rec in records:
            if rec.memory_id == memory_id and rec.layer == MemoryLayer.CANDIDATE:
                rec.status = MemoryStatus.REJECTED
                rec.candidate_rejected_reason = reason
                rec.updated_at = utc_now()
                target = rec
                break
        if target is not None:
            self.memory_writer.replace_records(records)
        return target

    def status_summary(self) -> dict:
        records = self.memory_writer.list_records()
        now = utc_now()
        active_records = [rec for rec in records if rec.is_active(now=now)]
        active_non_candidates = [rec for rec in active_records if rec.layer != MemoryLayer.CANDIDATE]
        latest_ids = [rec.memory_id for rec in sorted(records, key=lambda rec: rec.created_at, reverse=True)[:10]]
        candidates = [rec for rec in records if rec.layer == MemoryLayer.CANDIDATE and rec.status == MemoryStatus.ACTIVE]

        by_kind = Counter(rec.kind.value for rec in active_non_candidates)
        by_scope = Counter(rec.scope.value for rec in active_non_candidates)
        by_layer = Counter(rec.layer.value for rec in active_records)
        by_status = Counter(rec.status.value for rec in records)

        expiring_soon = sum(1 for rec in active_non_candidates if rec.expires_at is not None and 0 <= (rec.expires_at - now).total_seconds() <= 7 * 86400)
        review_due = sum(1 for rec in active_non_candidates if rec.is_review_due(now=now))
        stale = sum(1 for rec in records if rec.status == MemoryStatus.STALE)
        cleanup_candidates = sum(1 for rec in records if rec.is_expired(now=now) or rec.status in {MemoryStatus.STALE, MemoryStatus.ARCHIVED, MemoryStatus.SUPERSEDED})
        compactable = self.compactor.preview_duplicate_count() if self.compactor else self._estimate_compactable(records)

        return {
            "total_memory_count": len(records),
            "active_memory_count": len(active_non_candidates),
            "candidate_count": len(candidates),
            "by_kind": dict(by_kind),
            "by_scope": dict(by_scope),
            "by_layer": dict(by_layer),
            "by_status": dict(by_status),
            "recent_memory_ids": latest_ids,
            "cleanup_candidates": cleanup_candidates,
            "compactable_candidates": compactable,
            "expired_count": sum(1 for rec in records if rec.is_expired(now=now)),
            "expiring_soon_count": expiring_soon,
            "review_due_count": review_due,
            "stale_count": stale,
            "candidate_promotable_count": sum(1 for rec in candidates if rec.candidate_hits >= 2),
        }

    def _promote_candidate_record(self, memory_id: str, *, session_id: str) -> Optional[MemoryRecord]:
        records = self.memory_writer.list_records()
        target: Optional[MemoryRecord] = None
        for rec in records:
            if rec.memory_id == memory_id and rec.layer == MemoryLayer.CANDIDATE and rec.status == MemoryStatus.ACTIVE:
                target = rec
                break
        if target is None:
            return None

        promoted_env = target.envelope.model_copy(deep=True)
        promoted_env.governance.ttl_days = 0
        promoted = self.memory_writer.build_record(
            promoted_env,
            scope=target.scope,
            kind=target.kind,
            workspace_id=target.workspace_id,
            persona_id=target.persona_id,
            write_reason="candidate_promoted",
            layer=self.classifier.classify(target.envelope.content, explicit_save=True, persona_id=target.persona_id, workspace_id=target.workspace_id).layer,
            source_event_id=target.source_event_id,
            source_session_id=session_id,
            confidence=max(target.confidence, 0.72),
            importance=min(target.importance + 1, 5),
            review_after_days=30,
            classifier_version=target.classifier_version,
            retention_class=(target.retention_class or "candidate").replace("candidate::", ""),
        )
        promoted.candidate_promoted = True
        promoted.summary_of = [target.memory_id]

        ctx = DecisionContext(
            session_id=session_id,
            workspace_id=target.workspace_id,
            persona_id=target.persona_id,
            explicit_user_intent=False,
            allow_automatic_low_risk=True,
            destination_egress=EgressLevel.LOCAL_ONLY,
        )
        _, written = self.memory_writer.upsert(promoted, ctx)
        if written is None:
            return None

        refreshed = self.memory_writer.list_records()
        for rec in refreshed:
            if rec.layer == MemoryLayer.CANDIDATE and rec.status == MemoryStatus.ACTIVE and rec.candidate_key == target.candidate_key:
                rec.status = MemoryStatus.ARCHIVED
                rec.updated_at = utc_now()
                rec.superseded_by = written.memory_id
        self.memory_writer.replace_records(refreshed)
        return written

    def _estimate_compactable(self, records) -> int:
        seen = set()
        duplicates = 0
        for rec in records:
            if rec.status != MemoryStatus.ACTIVE:
                continue
            key = (rec.kind.value, rec.scope.value, rec.persona_id, rec.workspace_id, self._normalize(rec.envelope.content), rec.layer.value)
            if key in seen:
                duplicates += 1
            seen.add(key)
        return duplicates

    def _normalize(self, text: str) -> str:
        return "".join(text.lower().split())

    def _candidate_key(self, kind: str, scope: str, persona_id: str, workspace_id: str, text: str) -> str:
        return f"{kind}|{scope}|{persona_id}|{workspace_id}|{self._normalize(text)}"
