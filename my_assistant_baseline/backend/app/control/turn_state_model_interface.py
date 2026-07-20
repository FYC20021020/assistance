
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List

from backend.app import config


@dataclass(slots=True)
class TurnStateParserInterface:
    mode: str = config.TURN_STATE_PARSER_MODE
    preferred_model_alias: str = config.TURN_STATE_PARSER_MODEL_ALIAS

    def build_messages(self, user_text: str, session_context: Dict[str, Any] | None = None) -> List[Dict[str, str]]:
        context = session_context or {}
        system = (
            "You are a turn-state parser. Return compact JSON only. "
            "Extract: user_intent, user_need, affective_state, tone_request, user_target, "
            "interaction_directive(raw_phrase/action/style_hint/target/requested/source), "
            "task_anchor(task_summary/task_mode/priority/retain_until_done), evidence."
        )
        user = {
            "user_text": user_text,
            "session_context": context,
            "requirements": [
                "Prefer the user's requested interaction style over rigid canned modes.",
                "Keep persona freedom: produce guidance signals, not final wording.",
                "When the turn is a short acknowledgement, continue a pending directive if one exists.",
            ],
        }
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": str(user)},
        ]

    def metadata(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "preferred_model_alias": self.preferred_model_alias,
            "enabled": self.mode != "heuristic",
        }
