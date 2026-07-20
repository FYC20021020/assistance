from __future__ import annotations

from pydantic import BaseModel, Field

from backend.app.control.state_reducer import StateReducer
from backend.app.core.session_state import SessionState
from backend.app.models.router import ModelRouteDecision, ModelRouter
from backend.app.persona.registry import PersonaRegistry


class RoutingDecision(BaseModel):
    resolved_persona_id: str
    resolved_persona_display_name: str
    selected_model_alias: str
    selected_model_name: str
    selected_model_tier: str
    should_handoff_to_main: bool = False
    response_mode: str = "chat"
    task_contract: list[str] = Field(default_factory=list)
    should_use_glossary: bool = False
    should_be_structured: bool = False
    cognitive_persona_id: str | None = None
    reasoning_tier: str = 'lite'
    grounding_required: bool = False
    persona_scope: str = 'full_social'
    carryover_mode: str = 'none'
    route_reason: str
    triggered_by: str = "auto"
    topic_hygiene_action: str = 'none'
    topic_hygiene_topic: str | None = None
    topic_hygiene_reason: str | None = None


class AssistantRouter:
    def __init__(self, *, persona_registry: PersonaRegistry, model_router: ModelRouter) -> None:
        self.persona_registry = persona_registry
        self.model_router = model_router
        self.state_reducer = StateReducer()

    def resolve(
        self,
        *,
        user_text: str,
        current_persona_id: str = "core",
        requested_model: str | None = None,
        session_state: SessionState | None = None,
        prefer_low_latency: bool = True,
    ) -> RoutingDecision:
        resolved_persona_id = self._resolve_persona_id(user_text=user_text, current_persona_id=current_persona_id)
        profile = self.persona_registry.get_profile(resolved_persona_id)
        model_decision = self.model_router.route(
            user_text=user_text,
            persona_id=resolved_persona_id,
            requested_model=requested_model,
            session_state=session_state,
            prefer_low_latency=prefer_low_latency,
        )
        return RoutingDecision(
            resolved_persona_id=resolved_persona_id,
            resolved_persona_display_name=profile.display_name,
            selected_model_alias=model_decision.selected_alias,
            selected_model_name=model_decision.selected_model_name,
            selected_model_tier=model_decision.selected_tier,
            should_handoff_to_main=model_decision.should_handoff_to_main,
            response_mode=model_decision.response_mode,
            task_contract=list(model_decision.task_contract),
            should_use_glossary=model_decision.should_use_glossary,
            should_be_structured=model_decision.should_be_structured,
            cognitive_persona_id=model_decision.cognitive_persona_id,
            reasoning_tier=model_decision.reasoning_tier,
            grounding_required=model_decision.grounding_required,
            persona_scope=model_decision.persona_scope,
            carryover_mode=model_decision.carryover_mode,
            route_reason=self._compose_reason(
                persona_id=resolved_persona_id,
                persona_display_name=profile.display_name,
                model_decision=model_decision,
            ),
            triggered_by=model_decision.triggered_by,
            topic_hygiene_action=getattr(model_decision, 'topic_hygiene_action', 'none'),
            topic_hygiene_topic=getattr(model_decision, 'topic_hygiene_topic', None),
            topic_hygiene_reason=getattr(model_decision, 'topic_hygiene_reason', None),
        )

    def apply_to_state(self, decision: RoutingDecision, session_state: SessionState) -> SessionState:
        self.state_reducer.apply_route(
            session_state=session_state,
            persona_id=decision.resolved_persona_id,
            model_alias=decision.selected_model_alias,
            model_name=decision.selected_model_name,
            model_tier=decision.selected_model_tier,
            route_reason=decision.route_reason,
            pending_handoff_to_main=decision.should_handoff_to_main,
        )
        contract = self.model_router.turn_classifier.build_contract(
            '',
            response_mode=decision.response_mode,
            cognitive_persona_id=decision.cognitive_persona_id,
        ).model_copy(update={
            'task_contract': list(decision.task_contract or []),
            'should_use_glossary': bool(decision.should_use_glossary),
            'should_be_structured': bool(decision.should_be_structured),
            'reasoning_tier': decision.reasoning_tier,
            'grounding_required': bool(decision.grounding_required),
            'persona_scope': decision.persona_scope,
            'carryover_mode': decision.carryover_mode,
        })
        self.state_reducer.apply_turn_contract(session_state=session_state, contract=contract)
        return session_state

    def _resolve_persona_id(self, *, user_text: str, current_persona_id: str) -> str:
        text = user_text.strip().lower()
        if self._match_trigger(text, ["切换全知者", "全知者来", "/omniscient"]):
            return "omniscient"
        if self._match_trigger(text, ["切换主助手", "主助手来", "/main", "/core"]):
            return "core"
        if self._match_trigger(text, ["切换陪伴", "陪伴模式", "/companion"]):
            return "companion_main"
        return current_persona_id or "core"

    @staticmethod
    def _compose_reason(*, persona_id: str, persona_display_name: str, model_decision: ModelRouteDecision) -> str:
        return (
            f"persona={persona_id}({persona_display_name}); "
            f"model_alias={model_decision.selected_alias}; "
            f"tier={model_decision.selected_tier}; "
            f"response_mode={model_decision.response_mode}; "
            f"reason={model_decision.reason}"
        )

    @staticmethod
    def _match_any(text: str, patterns: list[str]) -> bool:
        return any(pat.lower() in text for pat in patterns)

    @staticmethod
    def _match_trigger(text: str, patterns: list[str]) -> bool:
        import re

        lowered = (text or "").lower()
        for pat in patterns:
            pat_lower = pat.lower()
            if pat_lower.startswith("/"):
                if re.search(rf"(?<![\w/]){re.escape(pat_lower)}(?![\w/])", lowered):
                    return True
            else:
                if pat_lower in lowered:
                    return True
        return False
