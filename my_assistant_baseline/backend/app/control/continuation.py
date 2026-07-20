from __future__ import annotations

import re
from typing import Any

from backend.app.control.turn_contract import TurnContract


class StructuredContinuationController:
    EXPLICIT_FOLLOWUPS = {
        '好', '好的', '嗯', '行', '继续', '继续吧', '继续说', '继续讲', '接着', '接着说', '接着讲',
        '然后', '然后呢', '往下说', '往下讲', '展开', '展开一下', '细说', '细讲', '后面呢', '下一部分',
    }

    @staticmethod
    def _dialogue_state(session_state: Any | None) -> dict[str, Any]:
        return getattr(session_state, 'dialogue_state', {}) or {}

    @staticmethod
    def _structured_mode_from_state(session_state: Any | None) -> str | None:
        if session_state is None:
            return None
        dialogue_state = StructuredContinuationController._dialogue_state(session_state)
        metadata = getattr(session_state, 'metadata', {}) or {}
        task_anchor = dialogue_state.get('task_anchor') or metadata.get('task_anchor') or {}
        mode = task_anchor.get('response_mode') or metadata.get('response_mode') or dialogue_state.get('response_mode') or getattr(session_state, 'response_mode', None)
        return str(mode) if mode else None

    @staticmethod
    def _structured_contract_from_state(session_state: Any | None) -> list[str]:
        if session_state is None:
            return []
        dialogue_state = StructuredContinuationController._dialogue_state(session_state)
        metadata = getattr(session_state, 'metadata', {}) or {}
        task_anchor = dialogue_state.get('task_anchor') or metadata.get('task_anchor') or {}
        raw = task_anchor.get('task_contract') or metadata.get('task_contract') or dialogue_state.get('task_contract') or getattr(session_state, 'task_contract', None) or []
        return [str(item) for item in raw if str(item).strip()]

    @staticmethod
    def _task_anchor_from_state(session_state: Any | None) -> dict[str, Any]:
        if session_state is None:
            return {}
        dialogue_state = StructuredContinuationController._dialogue_state(session_state)
        metadata = getattr(session_state, 'metadata', {}) or {}
        return dict(dialogue_state.get('task_anchor') or metadata.get('task_anchor') or {})

    @staticmethod
    def looks_like_structured_followup(text: str) -> bool:
        compact = re.sub(r'\s+', '', text or '')
        if not compact or len(compact) > 18:
            return False
        if compact in StructuredContinuationController.EXPLICIT_FOLLOWUPS:
            return True
        return bool(re.fullmatch(r'(那)?(就)?(继续|接着|然后)(说|讲)?(吧|呀|呢)?', compact))

    def should_carry(self, text: str, *, session_state: Any | None) -> bool:
        if session_state is None:
            return False
        input_state = getattr(session_state, 'input_state', {}) or {}
        needs_confirmation = bool(input_state.get('last_turn_needs_confirmation', False)) or bool(getattr(session_state, 'last_turn_needs_confirmation', False))
        if needs_confirmation:
            return False
        dialogue_state = self._dialogue_state(session_state)
        metadata = getattr(session_state, 'metadata', {}) or {}
        mode = self._structured_mode_from_state(session_state)
        carryover_mode = dialogue_state.get('carryover_mode') or metadata.get('carryover_mode') or getattr(session_state, 'carryover_mode', 'none')
        if carryover_mode != 'task_only':
            should_be_structured = bool(dialogue_state.get('should_be_structured', False) or metadata.get('should_be_structured', False))
            has_contract = bool(self._structured_contract_from_state(session_state))
            if mode not in {None, '', 'chat'} and (should_be_structured or has_contract):
                carryover_mode = 'task_only'
        if carryover_mode != 'task_only':
            return False
        if mode in {None, '', 'chat', 'social_ack', 'phatic_short_reply', 'social_boundary_feedback'}:
            return False
        return self.looks_like_structured_followup(text)

    def carry_contract(self, *, session_state: Any | None, default_mode: str = 'analysis') -> TurnContract | None:
        mode = self._structured_mode_from_state(session_state)
        if mode in {None, '', 'chat'}:
            return None
        dialogue_state = self._dialogue_state(session_state)
        metadata = getattr(session_state, 'metadata', {}) or {}
        task_anchor = self._task_anchor_from_state(session_state)
        legacy_structured = bool(
            mode not in {None, '', 'chat'}
            and self._structured_contract_from_state(session_state)
        )

        dialogue_reasoning = dialogue_state.get('reasoning_tier')
        dialogue_scope = dialogue_state.get('persona_scope')

        metadata_reasoning = metadata.get('reasoning_tier')
        reasoning_tier = (
            task_anchor.get('reasoning_tier')
            or (metadata_reasoning if metadata_reasoning not in {None, '', 'lite'} or not legacy_structured else None)
            or (
                dialogue_reasoning
                if dialogue_reasoning not in {None, '', 'lite'} or not legacy_structured
                else None
            )
            or ('strong_local' if legacy_structured else 'lite')
        )

        metadata_scope = metadata.get('persona_scope')
        persona_scope = (
            task_anchor.get('persona_scope')
            or (metadata_scope if metadata_scope not in {None, '', 'full_social'} or not legacy_structured else None)
            or (
                dialogue_scope
                if dialogue_scope not in {None, '', 'full_social'} or not legacy_structured
                else None
            )
            or ('task_wrap_only' if legacy_structured else 'full_social')
        )

        grounding_required = bool(
            task_anchor.get('grounding_required')
            if 'grounding_required' in task_anchor
            else (metadata.get('grounding_required') if 'grounding_required' in metadata and not (legacy_structured and metadata.get('grounding_required') is False) else legacy_structured)
        )

        return TurnContract(
            response_mode=mode or default_mode,
            task_contract=self._structured_contract_from_state(session_state),
            should_use_glossary=True,
            should_be_structured=True,
            cognitive_persona_id=dialogue_state.get('cognitive_persona_id') or metadata.get('cognitive_persona_id'),
            reasoning_tier=reasoning_tier,
            grounding_required=grounding_required,
            persona_scope=persona_scope,
            carryover_mode='task_only',
        )
