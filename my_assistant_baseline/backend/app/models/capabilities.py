from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ReasoningTier = Literal["light", "default", "strong", "external", "lite", "standard", "strong_local"]


class ModelCapabilityProfile(BaseModel):
    """Provider/model capability descriptor used by the control plane.

    Current phase goal:
    - decouple routing logic from hard-coded model names
    - keep the current runtime on a single strong local model
    - leave clean extension points for stronger local / external models later
    """

    model_id: str
    provider: str = 'ollama'
    supports_structured_output: bool = False
    supports_reasoning_mode: bool = False
    supports_streaming: bool = True
    supports_tool_calling: bool = False
    context_window_class: str = 'medium'
    latency_class: str = 'medium'
    cost_class: str = 'local'
    role_fit: list[str] = Field(default_factory=list)


def normalize_reasoning_tier(value: str | None) -> str:
    """Backward-compatible public reasoning tier normalization.

    Keep legacy outward values stable for existing runtime/tests while still
    allowing the capability layer to reason about stronger/future tiers.
    Internal expansion can happen later via capability profiles instead of
    changing the public transcript/routing contract right now.
    """

    raw = str(value or '').strip().lower()
    if raw in {'', 'lite', 'light'}:
        return 'lite'
    if raw in {'standard', 'default'}:
        return 'standard'
    if raw in {'strong', 'strong_local'}:
        return 'strong_local'
    if raw == 'external':
        return 'external'
    return raw or 'standard'



def supports_turn_state_refinement(mode: str) -> bool:
    return (mode or "").strip().lower() != "heuristic"
