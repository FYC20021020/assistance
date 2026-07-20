from __future__ import annotations

import json
import math
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from backend.app.governance.policy_engine import PolicyEngine
from backend.app.observability.redaction import SimplePrivacyClassifier
from backend.app.schemas.core import (
    ActionType,
    ContentForm,
    DecisionContext,
    MemoryRecord,
    MemoryScope,
    MemoryStatus,
)


class MemoryRetriever:
    def __init__(
        self,
        memory_dir: str | Path,
        policy_engine: PolicyEngine,
        classifier: SimplePrivacyClassifier,
    ) -> None:
        self.memory_dir = Path(memory_dir)
        self.path = self.memory_dir / "memory_records.jsonl"
        self.policy_engine = policy_engine
        self.classifier = classifier

    def search(self, query: str, ctx: DecisionContext, limit: int = 5) -> list[MemoryRecord]:
        if not self.path.exists():
            return []

        records: list[tuple[float, MemoryRecord]] = []
        now = datetime.now(timezone.utc)
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                rec = MemoryRecord(**json.loads(line))
                if rec.status != MemoryStatus.ACTIVE:
                    continue
                if not rec.is_retrievable(now=now):
                    continue
                if not self._scope_visible(rec, ctx):
                    continue
                score = self._score(query, rec)
                if score > 0:
                    records.append((score, rec))

        records.sort(key=lambda x: x[0], reverse=True)
        return [rec for _, rec in records[:limit]]

    def build_context(self, query: str, ctx: DecisionContext, limit: int = 5, max_chars: int = 1200) -> tuple[str, list[MemoryRecord]]:
        records = self.search(query, ctx, limit=max(limit * 2, limit + 2))
        parts: list[str] = []
        kept: list[MemoryRecord] = []
        total = 0
        scope_budget: dict[str, int] = {}
        seen_signatures: set[str] = set()

        for idx, rec in enumerate(records, start=1):
            if len(kept) >= limit:
                break
            decision = self.policy_engine.decide(action=ActionType.CONTEXT_INJECT, envelope=rec.envelope, ctx=ctx)
            if decision.allowed_form == ContentForm.NONE:
                continue

            text = rec.envelope.content
            if decision.allowed_form == ContentForm.SUMMARY:
                text = self.classifier.summarize_text(text, 200)
            elif decision.allowed_form == ContentForm.REDACTED:
                text = self.classifier.redact_text(text)

            scope_key = rec.scope.value
            if scope_budget.get(scope_key, 0) >= 2:
                continue
            signature = self._normalize_text(text)[:120]
            if signature in seen_signatures:
                continue

            chunk = f"[Memory {idx} | {rec.kind.value} | {rec.scope.value} | {rec.layer.value}] {text}"
            if total + len(chunk) > max_chars:
                break
            parts.append(chunk)
            kept.append(rec)
            total += len(chunk)
            seen_signatures.add(signature)
            scope_budget[scope_key] = scope_budget.get(scope_key, 0) + 1

        self._touch_records([rec.memory_id for rec in kept])
        return "\n".join(parts), kept

    def _scope_visible(self, rec: MemoryRecord, ctx: DecisionContext) -> bool:
        is_omniscient = bool(ctx.meta.get("is_omniscient", False))
        if rec.scope in {MemoryScope.SHARED, MemoryScope.WORLD_SHARED}:
            return True
        if rec.scope == MemoryScope.PERSONA_PRIVATE:
            return is_omniscient or rec.persona_id == ctx.persona_id
        if rec.scope == MemoryScope.WORKSPACE:
            return rec.workspace_id == ctx.workspace_id or is_omniscient
        if rec.scope == MemoryScope.USER_PROFILE:
            return True
        if rec.scope in {MemoryScope.REFLECTION, MemoryScope.AFFECT_TRACE, MemoryScope.RELATIONSHIP_TRACE}:
            return is_omniscient or rec.persona_id == ctx.persona_id
        return False

    def _normalize_text(self, text: str) -> str:
        text = unicodedata.normalize("NFKC", text).lower()
        text = re.sub(r"\s+", "", text)
        return text

    def _char_ngrams(self, text: str, n: int = 2) -> set[str]:
        if not text:
            return set()
        if len(text) < n:
            return {text}
        return {text[i:i + n] for i in range(len(text) - n + 1)}

    def _score(self, query: str, rec: MemoryRecord) -> float:
        q = self._normalize_text(query)
        t = self._normalize_text(rec.envelope.content)
        if not q or not t:
            return 0.0
        if q in t or t in q:
            return 0.99
        qg = self._char_ngrams(q)
        tg = self._char_ngrams(t)
        if not qg or not tg:
            return 0.0
        inter = len(qg & tg)
        denom = math.sqrt(max(len(qg), 1) * max(len(tg), 1))
        return inter / denom

    def _touch_records(self, ids: list[str]) -> None:
        if not ids or not self.path.exists():
            return
        records: list[MemoryRecord] = []
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                rec = MemoryRecord(**json.loads(line))
                if rec.memory_id in ids:
                    rec.touch()
                records.append(rec)
        with self.path.open("w", encoding="utf-8") as f:
            for rec in records:
                f.write(json.dumps(rec.model_dump(mode="json"), ensure_ascii=False) + "\n")
