from __future__ import annotations

import json
import re
import threading
import unicodedata
from pathlib import Path
from typing import Optional

from backend.app.governance.policy_engine import PolicyEngine
from backend.app.schemas.core import (
    ActionType,
    DecisionContext,
    Envelope,
    MemoryKind,
    MemoryLayer,
    MemoryRecord,
    MemoryScope,
    MemoryStatus,
    PolicyDecision,
    utc_now,
)


class MemoryWriter:
    def __init__(self, memory_dir: str | Path, policy_engine: PolicyEngine) -> None:
        self.memory_dir = Path(memory_dir)
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.memory_dir / "memory_records.jsonl"
        self.policy_engine = policy_engine
        self._lock = threading.Lock()

    def build_record(
        self,
        envelope: Envelope,
        *,
        scope: MemoryScope,
        kind: MemoryKind,
        workspace_id: str,
        persona_id: str,
        write_reason: str,
        layer: MemoryLayer = MemoryLayer.LONG_TERM,
        source_event_id: Optional[str] = None,
        source_session_id: Optional[str] = None,
        confidence: float = 0.5,
        importance: int = 1,
        review_after_days: int = 0,
        classifier_version: Optional[str] = None,
        retention_class: Optional[str] = None,
        candidate_key: Optional[str] = None,
        candidate_hits: int = 1,
    ) -> MemoryRecord:
        if envelope.hash is None:
            envelope.ensure_hash()

        record = MemoryRecord(
            scope=scope,
            kind=kind,
            layer=layer,
            envelope=envelope,
            workspace_id=workspace_id,
            persona_id=persona_id,
            source_event_id=source_event_id,
            source_session_id=source_session_id,
            confidence=confidence,
            importance=importance,
            write_reason=write_reason,
            classifier_version=classifier_version,
            retention_class=retention_class,
            candidate_key=candidate_key,
            candidate_hits=candidate_hits,
        )
        record.expires_at = MemoryRecord.compute_expiry(envelope.governance.ttl_days)
        record.review_after = MemoryRecord.compute_review_after(review_after_days)
        return record

    def write(self, record: MemoryRecord, ctx: DecisionContext) -> tuple[PolicyDecision, Optional[MemoryRecord]]:
        decision = self.policy_engine.decide(
            action=ActionType.MEMORY_WRITE,
            envelope=record.envelope,
            ctx=ctx,
        )
        if decision.outcome.value == "DENY":
            return decision, None

        with self._lock:
            records = self._read_all_unlocked()
            records.append(record)
            self._write_all_unlocked(records)
        return decision, record

    def upsert(self, record: MemoryRecord, ctx: DecisionContext, threshold: float = 0.78) -> tuple[PolicyDecision, Optional[MemoryRecord]]:
        decision = self.policy_engine.decide(
            action=ActionType.MEMORY_WRITE,
            envelope=record.envelope,
            ctx=ctx,
        )
        if decision.outcome.value == "DENY":
            return decision, None

        with self._lock:
            records = self._read_all_unlocked()
            duplicates = self._find_duplicates(records, record, threshold=threshold)
            now = utc_now()
            if duplicates:
                record.supersedes = [item.memory_id for item in duplicates]
                record.candidate_hits = max(record.candidate_hits, max(item.candidate_hits for item in duplicates) + 1)
                for item in duplicates:
                    item.status = MemoryStatus.SUPERSEDED
                    item.superseded_by = record.memory_id
                    item.updated_at = now
            records.append(record)
            self._write_all_unlocked(records)
        return decision, record

    def list_records(self) -> list[MemoryRecord]:
        with self._lock:
            return list(self._read_all_unlocked())

    def replace_records(self, records: list[MemoryRecord]) -> None:
        with self._lock:
            self._write_all_unlocked(records)

    def next_candidate_hits(self, record: MemoryRecord, threshold: float = 0.86) -> int:
        records = self.list_records()
        matches = self._find_duplicates(records, record, threshold=threshold)
        if not matches:
            return 1
        return max(item.candidate_hits for item in matches) + 1

    def find_active_candidates(self, *, persona_id: str | None = None) -> list[MemoryRecord]:
        records = self.list_records()
        out: list[MemoryRecord] = []
        for rec in records:
            if rec.layer != MemoryLayer.CANDIDATE or rec.status != MemoryStatus.ACTIVE:
                continue
            if persona_id is not None and rec.persona_id != persona_id:
                continue
            out.append(rec)
        return out

    def _find_duplicates(self, records: list[MemoryRecord], record: MemoryRecord, threshold: float) -> list[MemoryRecord]:
        now = utc_now()
        duplicates: list[MemoryRecord] = []
        for existing in records:
            if not existing.is_active(now=now):
                continue
            if existing.kind != record.kind:
                continue
            if existing.scope != record.scope or existing.layer != record.layer:
                continue
            if existing.persona_id != record.persona_id or existing.workspace_id != record.workspace_id:
                continue
            if self._similarity(existing.envelope.content, record.envelope.content) >= threshold:
                duplicates.append(existing)
        return duplicates

    def _read_all_unlocked(self) -> list[MemoryRecord]:
        if not self.path.exists():
            return []
        records: list[MemoryRecord] = []
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                records.append(MemoryRecord(**json.loads(line)))
        return records

    def _write_all_unlocked(self, records: list[MemoryRecord]) -> None:
        with self.path.open("w", encoding="utf-8") as f:
            for record in records:
                f.write(json.dumps(record.model_dump(mode="json"), ensure_ascii=False) + "\n")

    def _normalize(self, text: str) -> str:
        text = unicodedata.normalize("NFKC", text).lower().strip()
        text = re.sub(r"\s+", "", text)
        text = re.sub(r"[，。！？,.!?;；:：()（）\[\]{}\-_/]", "", text)
        return text

    def _char_ngrams(self, text: str, n: int = 2) -> set[str]:
        if not text:
            return set()
        if len(text) < n:
            return {text}
        return {text[i:i + n] for i in range(len(text) - n + 1)}

    def _similarity(self, a: str, b: str) -> float:
        na = self._normalize(a)
        nb = self._normalize(b)
        if not na or not nb:
            return 0.0
        if na == nb or na in nb or nb in na:
            return 1.0
        ga = self._char_ngrams(na)
        gb = self._char_ngrams(nb)
        inter = len(ga & gb)
        union = max(len(ga | gb), 1)
        return inter / union
