from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class PersonaRuntimeState(BaseModel):
    persona_id: str
    session_id: str
    mode: str = "default"
    scene: Optional[str] = None
    affect_label: Optional[str] = None
    intensity: float = 0.0
    last_updated_at: datetime = Field(default_factory=utc_now)
    active_traits: list[str] = Field(default_factory=list)
