from __future__ import annotations

from pydantic import BaseModel, Field


class TurnContract(BaseModel):
    response_mode: str = 'chat'
    task_contract: list[str] = Field(default_factory=list)
    should_use_glossary: bool = False
    should_be_structured: bool = False
    cognitive_persona_id: str | None = None
    reasoning_tier: str = 'lite'
    grounding_required: bool = False
    persona_scope: str = 'full_social'
    carryover_mode: str = 'none'

    def as_dialogue_kwargs(self) -> dict[str, object]:
        return {
            'response_mode': self.response_mode,
            'task_contract': list(self.task_contract or []),
            'should_use_glossary': bool(self.should_use_glossary),
            'should_be_structured': bool(self.should_be_structured),
            'cognitive_persona_id': self.cognitive_persona_id,
            'reasoning_tier': self.reasoning_tier,
            'grounding_required': bool(self.grounding_required),
            'persona_scope': self.persona_scope,
            'carryover_mode': self.carryover_mode,
        }
