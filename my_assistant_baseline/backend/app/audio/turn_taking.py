from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

from backend.app.core.session_state import SessionState


@dataclass
class VoiceInputState:
    session_state: SessionState
    normalized_text: str
    reliable: bool
    needs_confirmation: bool
    confidence_band: str
    confidence: float | None
    audio_input_ref: str | None
    gate_reason: str | None = None
    confirmation_mode: str = "pass"
    repeat_consensus_hit: bool = False
    repeat_consensus_count: int = 0


class VoiceTurnTakingManager:
    def __init__(
        self,
        *,
        load_session_state: Callable[..., SessionState],
        persist_session_state: Callable[[SessionState], None],
    ) -> None:
        self.load_session_state = load_session_state
        self.persist_session_state = persist_session_state

    def get_recent_voice_inputs(
        self,
        *,
        session_id: str,
        workspace_id: str,
        persona_id: str,
        resume_session: bool,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        state = self.load_session_state(
            session_id,
            workspace_id,
            persona_id,
            resume_session=resume_session,
            reset_session=False,
        )
        raw = list((state.input_state or {}).get("recent_voice_inputs") or [])
        return [dict(item) for item in raw[-limit:] if isinstance(item, dict)]

    def bind_voice_input(
        self,
        *,
        session_id: str,
        workspace_id: str,
        persona_id: str,
        raw_text: str,
        normalized_text: str,
        audio_input_ref: str | None,
        confidence: float | None,
        confidence_band: str,
        reliable: bool,
        needs_confirmation: bool,
        gate_reason: str | None,
        resume_session: bool,
        confirmation_mode: str = "pass",
        repeat_consensus_hit: bool = False,
        repeat_consensus_count: int = 0,
    ) -> VoiceInputState:
        state = self.load_session_state(
            session_id,
            workspace_id,
            persona_id,
            resume_session=resume_session,
            reset_session=False,
        )
        state.record_input_observation(
            input_mode="voice",
            raw_text=raw_text,
            normalized_text=normalized_text,
            reliable=reliable,
            needs_confirmation=needs_confirmation,
            confidence=confidence,
            confidence_band=confidence_band,
            gate_reason=gate_reason,
            audio_input_ref=audio_input_ref,
            confirmation_mode=confirmation_mode,
            repeat_consensus_hit=repeat_consensus_hit,
            repeat_consensus_count=repeat_consensus_count,
        )
        recent = list((state.input_state or {}).get("recent_voice_inputs") or [])
        recent.append(
            {
                "timestamp": time.time(),
                "raw_text": raw_text,
                "normalized_text": normalized_text,
                "confidence": confidence,
                "confidence_band": confidence_band,
                "needs_confirmation": needs_confirmation,
                "gate_reason": gate_reason,
                "confirmation_mode": confirmation_mode,
                "repeat_consensus_hit": repeat_consensus_hit,
            }
        )
        state.input_state["recent_voice_inputs"] = recent[-5:]
        self.persist_session_state(state)
        return VoiceInputState(
            session_state=state,
            normalized_text=normalized_text,
            reliable=reliable,
            needs_confirmation=needs_confirmation,
            confidence_band=confidence_band,
            confidence=confidence,
            audio_input_ref=audio_input_ref,
            gate_reason=gate_reason,
            confirmation_mode=confirmation_mode,
            repeat_consensus_hit=repeat_consensus_hit,
            repeat_consensus_count=repeat_consensus_count,
        )
