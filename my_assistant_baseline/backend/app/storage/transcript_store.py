from __future__ import annotations

import json
import re
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from backend.app.schemas.core import utc_now


def utc_now_iso() -> str:
    return utc_now().isoformat()


@dataclass
class TranscriptRecord:
    transcript_id: str
    session_id: str
    turn_index: int
    workspace_id: str
    persona_id: str
    persona_display_name: str | None
    model_alias: str | None
    model_name: str | None
    model_tier: str | None
    route_reason: str | None
    user_text: str
    assistant_text: str
    created_at: str
    audio_input_ref: str | None = None
    audio_output_ref: str | None = None
    metadata: dict[str, Any] | None = None

    @classmethod
    def create(
        cls,
        *,
        session_id: str,
        turn_index: int,
        workspace_id: str,
        persona_id: str,
        persona_display_name: str | None,
        model_alias: str | None,
        model_name: str | None,
        model_tier: str | None,
        route_reason: str | None,
        user_text: str,
        assistant_text: str,
        audio_input_ref: str | None = None,
        audio_output_ref: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> "TranscriptRecord":
        return cls(
            transcript_id=str(uuid4()),
            session_id=session_id,
            turn_index=turn_index,
            workspace_id=workspace_id,
            persona_id=persona_id,
            persona_display_name=persona_display_name,
            model_alias=model_alias,
            model_name=model_name,
            model_tier=model_tier,
            route_reason=route_reason,
            user_text=user_text,
            assistant_text=assistant_text,
            created_at=utc_now_iso(),
            audio_input_ref=audio_input_ref,
            audio_output_ref=audio_output_ref,
            metadata=metadata or {},
        )


class TranscriptStore:
    def __init__(self, transcript_dir: str | Path, filename: str = "transcripts.jsonl") -> None:
        self.transcript_dir = Path(transcript_dir)
        self.transcript_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.transcript_dir / filename
        self._lock = threading.Lock()

    def append(self, record: TranscriptRecord) -> Path:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")
        return self.path

    def append_turn(
        self,
        *,
        session_id: str,
        turn_index: int,
        workspace_id: str,
        persona_id: str,
        persona_display_name: str | None,
        model_alias: str | None,
        model_name: str | None,
        model_tier: str | None,
        route_reason: str | None,
        user_text: str,
        assistant_text: str,
        audio_input_ref: str | None = None,
        audio_output_ref: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> TranscriptRecord:
        record = TranscriptRecord.create(
            session_id=session_id,
            turn_index=turn_index,
            workspace_id=workspace_id,
            persona_id=persona_id,
            persona_display_name=persona_display_name,
            model_alias=model_alias,
            model_name=model_name,
            model_tier=model_tier,
            route_reason=route_reason,
            user_text=user_text,
            assistant_text=assistant_text,
            audio_input_ref=audio_input_ref,
            audio_output_ref=audio_output_ref,
            metadata=metadata,
        )
        self.append(record)
        return record

    def list_by_session(self, session_id: str, limit: int = 50) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows: list[dict[str, Any]] = []
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                item = json.loads(line)
                if item.get("session_id") == session_id:
                    rows.append(item)
        return rows[-limit:]

    def delete_by_session(self, session_id: str) -> int:
        if not self.path.exists():
            return 0
        kept: list[str] = []
        removed = 0
        with self._lock:
            with self.path.open("r", encoding="utf-8") as f:
                for raw in f:
                    line = raw.strip()
                    if not line:
                        continue
                    item = json.loads(line)
                    if item.get("session_id") == session_id:
                        removed += 1
                        continue
                    kept.append(json.dumps(item, ensure_ascii=False))
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("w", encoding="utf-8") as f:
                for line in kept:
                    f.write(line + "\n")
        return removed

    def count_by_session(self, session_id: str) -> int:
        return len(self.list_by_session(session_id=session_id, limit=10**9))

    def count(self) -> int:
        if not self.path.exists():
            return 0
        count = 0
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    count += 1
        return count

    @staticmethod
    def _normalize_text(text: str) -> str:
        return " ".join((text or "").split()).strip()

    @classmethod
    def _looks_meta_or_fallback(cls, text: str) -> bool:
        normalized = cls._normalize_text(text).lower()
        if not normalized:
            return False
        patterns = [
            r"^首先[，,]",
            r"^用户说",
            r"^作为本地优先",
            r"^最近会话",
            r"^风格规则",
            r"^语音模式规则",
            r"我需要(?:先)?(?:分析|根据)",
            r"根据角色设定",
            r"内部参考",

            # 只拦已知 fallback 模板，别误伤正常“我在……”安抚句
            r"^我在[，,。 ]直接跟我说你想聊什么",
            r"^我在[。 ]刚才那句确实别扭了",
            r"^收到[，,。 ]你接着说",
            r"没接住",
        ]
        return any(re.search(pattern, normalized) for pattern in patterns)

    @classmethod
    def _companion_reply_summary(cls, text: str) -> str:
        normalized = cls._normalize_text(text).lower()
        if not normalized:
            return ""
        if any(token in normalized for token in ["你好", "在呢", "听到了"]):
            return "你上一句已经自然回了招呼。"
        if any(token in normalized for token in ["刚才", "别扭", "怪", "重新", "别管"]):
            return "你上一句先承认了刚才那下不太对，再把话接了回来。"
        if any(token in normalized for token in ["慢慢说", "慢一点说", "别急", "一句一句", "最想说"]):
            return "你上一句先稳住了语气，让用户慢慢说。"
        if any(token in normalized for token in ["我在", "我听着", "我没走", "在这儿"]):
            return "你上一句先表明自己在，然后继续接住用户。"
        if any(token in normalized for token in ["在意", "放在心上", "记着", "敷衍"]):
            return "你上一句表达了你会在意用户的感受。"
        return "你上一句已经顺着关系把话接住了。"

    def _clean_recent_rows(self, session_id: str, *, limit: int) -> list[dict[str, Any]]:
        rows = self.list_by_session(session_id, limit=limit)
        cleaned: list[dict[str, Any]] = []
        for item in rows:
            assistant_raw = item.get("assistant_text", "")
            metadata = item.get("metadata") or {}
            persona_guard = metadata.get("persona_guard") or {}
            if persona_guard.get("severity") in {"high", "critical"}:
                continue
            if assistant_raw and self._looks_meta_or_fallback(assistant_raw):
                continue
            cleaned.append(item)
        return cleaned

    def recent_assistant_texts(self, session_id: str, *, limit: int = 3) -> list[str]:
        rows = self._clean_recent_rows(session_id, limit=limit)
        return [self._normalize_text(item.get("assistant_text", "")) for item in rows if self._normalize_text(item.get("assistant_text", ""))]

    def get_last_record(self) -> dict[str, Any] | None:
        if not self.path.exists():
            return None
        last: dict[str, Any] | None = None
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                last = json.loads(line)
        return last


    def render_recent_factual_context(
        self,
        session_id: str,
        *,
        limit: int = 2,
        max_chars: int = 500,
    ) -> tuple[str, int]:
        rows = self._clean_recent_rows(session_id, limit=limit)
        if not rows:
            return "", 0
        blocks: list[str] = []
        total = 0
        used = 0
        for item in rows:
            user_text = self._shorten(item.get('user_text', ''), per_item_limit=100)
            assistant_text = self._shorten(item.get('assistant_text', ''), per_item_limit=120)
            parts: list[str] = []
            if user_text:
                parts.append(f"上一轮用户原话：{user_text}")
            if assistant_text:
                parts.append(f"上一轮系统原回复：{assistant_text}")
            if not parts:
                continue
            block = "\n".join(parts)
            if total + len(block) > max_chars:
                break
            blocks.append(block)
            total += len(block)
            used += 1
        return "\n\n".join(blocks), used

    def render_recent_context(
        self,
        session_id: str,
        *,
        limit: int = 4,
        max_chars: int = 1200,
    ) -> tuple[str, int]:
        rows = self._clean_recent_rows(session_id, limit=limit)
        if not rows:
            return "", 0

        blocks: list[str] = []
        total_chars = 0
        used = 0
        for item in rows:
            user_text = self._shorten(item.get("user_text", ""), per_item_limit=120)
            assistant_raw = item.get("assistant_text", "")
            assistant_text = self._shorten(assistant_raw, per_item_limit=140) if assistant_raw else ""

            persona_id = (item.get("persona_id") or "").strip().lower()
            if persona_id == "companion_main":
                parts: list[str] = []
                if user_text:
                    parts.append(f"延续感提示：用户刚才更在意的是：{user_text}")
                if assistant_text:
                    summary = self._companion_reply_summary(assistant_text)
                    parts.append(summary or f"你上一句当时是这样接的：{assistant_text}")
                if not parts:
                    continue
                block = "\n".join(parts)
            else:
                parts = []
                if user_text:
                    parts.append(f"上一轮用户提到：{user_text}")
                if assistant_text:
                    parts.append(f"你当时回应的是：{assistant_text}")
                if not parts:
                    continue
                block = "\n".join(parts)
            if total_chars + len(block) > max_chars:
                break
            blocks.append(block)
            total_chars += len(block)
            used += 1

        return "\n\n".join(blocks), used

    @staticmethod
    def _shorten(text: str, *, per_item_limit: int) -> str:
        compact = " ".join((text or "").split())
        if len(compact) <= per_item_limit:
            return compact
        return compact[: per_item_limit - 1] + "…"
