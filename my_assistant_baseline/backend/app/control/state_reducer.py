from __future__ import annotations

from backend.app.control.turn_contract import TurnContract
from backend.app.core.session_state import SessionState


class StateReducer:
    def apply_turn_contract(self, *, session_state: SessionState, contract: TurnContract) -> SessionState:
        session_state.set_dialogue_context(**contract.as_dialogue_kwargs())
        return session_state

    def apply_route(
        self,
        *,
        session_state: SessionState,
        persona_id: str,
        model_alias: str,
        model_name: str,
        model_tier: str,
        route_reason: str,
        pending_handoff_to_main: bool,
    ) -> SessionState:
        session_state.apply_route(
            persona_id=persona_id,
            model_alias=model_alias,
            model_name=model_name,
            model_tier=model_tier,
            route_reason=route_reason,
            pending_handoff_to_main=pending_handoff_to_main,
        )
        return session_state
