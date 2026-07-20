from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from datetime import timezone, datetime
from pathlib import Path

from pydantic import BaseModel

from backend.app.schemas.core import MemoryKind, MemoryRecord, MemoryStatus, utc_now


class CompactionReport(BaseModel):
    scanned: int = 0
    groups_found: int = 0
    superseded: int = 0
    rewritten: bool = False


class MemoryCompactor:
    def __init__(self, memory_dir: str | Path, threshold: float = 0.82) -> None:
        self.memory_dir = Path(memory_dir)
        self.path = self.memory_dir / "memory_records.jsonl"
        self.threshold = threshold

    def run(self) -> CompactionReport:
        report = CompactionReport()
        if not self.path.exists():
            return report

        with self.path.open("r", encoding="utf-8") as f:
            records = [MemoryRecord(**json.loads(line)) for line in f if line.strip()]

        report.scanned = len(records)
        now = utc_now()
        buckets: dict[tuple[str, str, str, str, str], list[MemoryRecord]] = defaultdict(list)
        for rec in records:
            if rec.status != MemoryStatus.ACTIVE or not rec.is_retrievable(now=now):
                continue
            if rec.kind not in {MemoryKind.PREFERENCE, MemoryKind.FACT, MemoryKind.NOTE, MemoryKind.TASK_STATE}:
                continue
            key = (rec.kind.value, rec.scope.value, rec.persona_id, rec.workspace_id, rec.layer.value)
            buckets[key].append(rec)

        changed = False
        for bucket_records in buckets.values():
            clusters = self._cluster(bucket_records)
            for cluster in clusters:
                if len(cluster) <= 1:
                    continue
                report.groups_found += 1
                keeper = self._pick_keeper(cluster)
                superseded_ids: list[str] = []
                for rec in cluster:
                    if rec.memory_id == keeper.memory_id:
                        continue
                    rec.status = MemoryStatus.SUPERSEDED
                    rec.superseded_by = keeper.memory_id
                    rec.updated_at = now
                    superseded_ids.append(rec.memory_id)
                    report.superseded += 1
                    changed = True
                if superseded_ids:
                    keeper.supersedes = sorted(set(keeper.supersedes + superseded_ids))
                    keeper.updated_at = now

        if changed:
            with self.path.open("w", encoding="utf-8") as f:
                for rec in records:
                    f.write(json.dumps(rec.model_dump(mode="json"), ensure_ascii=False) + "\n")
            report.rewritten = True
        return report

    def preview_duplicate_count(self) -> int:
        if not self.path.exists():
            return 0
        with self.path.open("r", encoding="utf-8") as f:
            records = [MemoryRecord(**json.loads(line)) for line in f if line.strip()]

        now = utc_now()
        buckets: dict[tuple[str, str, str, str, str], list[MemoryRecord]] = defaultdict(list)
        for rec in records:
            if rec.status != MemoryStatus.ACTIVE or not rec.is_retrievable(now=now):
                continue
            if rec.kind not in {MemoryKind.PREFERENCE, MemoryKind.FACT, MemoryKind.NOTE, MemoryKind.TASK_STATE}:
                continue
            key = (rec.kind.value, rec.scope.value, rec.persona_id, rec.workspace_id, rec.layer.value)
            buckets[key].append(rec)

        total = 0
        for bucket_records in buckets.values():
            clusters = self._cluster(bucket_records)
            total += sum(max(len(cluster) - 1, 0) for cluster in clusters)
        return total

    def _cluster(self, records: list[MemoryRecord]) -> list[list[MemoryRecord]]:
        records = sorted(records, key=lambda rec: rec.created_at, reverse=True)
        clusters: list[list[MemoryRecord]] = []
        used: set[str] = set()
        for rec in records:
            if rec.memory_id in used:
                continue
            cluster = [rec]
            used.add(rec.memory_id)
            for other in records:
                if other.memory_id in used:
                    continue
                if self._similarity(rec.envelope.content, other.envelope.content) >= self.threshold:
                    cluster.append(other)
                    used.add(other.memory_id)
            clusters.append(cluster)
        return clusters

    def _pick_keeper(self, cluster: list[MemoryRecord]) -> MemoryRecord:
        return max(
            cluster,
            key=lambda rec: (
                rec.importance,
                rec.confidence,
                rec.access_count,
                rec.updated_at,
                rec.created_at,
            ),
        )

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
