from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pydantic import BaseModel

from backend.app.schemas.core import MemoryLayer, MemoryRecord, MemoryStatus, utc_now


class CleanupReport(BaseModel):
    scanned: int = 0
    archived: int = 0
    marked_stale: int = 0
    pruned: int = 0
    rewritten: bool = False


class MemoryCleanup:
    def __init__(self, memory_dir: str | Path, prune_after_days: int = 180, inactive_short_term_days: int = 30) -> None:
        self.memory_dir = Path(memory_dir)
        self.path = self.memory_dir / "memory_records.jsonl"
        self.prune_after_days = prune_after_days
        self.inactive_short_term_days = inactive_short_term_days

    def run(self) -> CleanupReport:
        report = CleanupReport()
        if not self.path.exists():
            return report

        now = utc_now()
        prune_before = now - timedelta(days=self.prune_after_days)
        short_term_cutoff = now - timedelta(days=self.inactive_short_term_days)

        with self.path.open("r", encoding="utf-8") as f:
            records = [MemoryRecord(**json.loads(line)) for line in f if line.strip()]

        kept: list[MemoryRecord] = []
        for rec in records:
            report.scanned += 1

            if rec.status == MemoryStatus.ACTIVE and rec.is_expired(now=now):
                rec.status = MemoryStatus.ARCHIVED
                rec.updated_at = now
                report.archived += 1
            elif rec.status == MemoryStatus.ACTIVE and rec.is_review_due(now=now):
                rec.status = MemoryStatus.STALE
                rec.updated_at = now
                report.marked_stale += 1

            last_active_ts = rec.last_accessed_at or rec.updated_at or rec.created_at
            if (
                rec.layer == MemoryLayer.SHORT_TERM
                and rec.status == MemoryStatus.ACTIVE
                and last_active_ts <= short_term_cutoff
            ):
                rec.status = MemoryStatus.ARCHIVED
                rec.updated_at = now
                report.archived += 1

            if rec.status in {MemoryStatus.ARCHIVED, MemoryStatus.SUPERSEDED, MemoryStatus.DELETED}:
                terminal_ts = rec.updated_at or rec.created_at
                if terminal_ts <= prune_before:
                    report.pruned += 1
                    continue

            kept.append(rec)

        with self.path.open("w", encoding="utf-8") as f:
            for rec in kept:
                f.write(json.dumps(rec.model_dump(mode="json"), ensure_ascii=False) + "\n")

        report.rewritten = True
        return report
