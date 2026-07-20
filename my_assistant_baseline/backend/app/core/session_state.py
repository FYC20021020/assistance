from __future__ import annotations

import re
from typing import Any, Dict

from pydantic import BaseModel, Field


def _clean_textish(value: Any, *, max_len: int = 120) -> str | None:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if not text:
        return None
    return text[:max_len]


def _is_vague_short_followup(value: str | None) -> bool:
    compact = re.sub(r"\s+", "", str(value or ""))
    return compact in {"这个呢", "那个呢", "这个", "那个", "这块呢", "那块呢", "这一块呢", "那一块呢", "然后呢", "接下来呢", "后面那个", "前面那个"}


def _normalize_anchor_topic(topic: str | None, previous: dict[str, Any] | None = None, contract: list[str] | None = None) -> str | None:
    raw = _clean_textish(topic, max_len=48)
    previous = dict(previous or {})
    if raw and not _is_vague_short_followup(raw):
        return raw
    prior = _clean_textish(previous.get('current_topic'), max_len=48)
    if prior:
        return prior
    items = [str(item).strip() for item in (contract or []) if str(item).strip()]
    if items:
        return items[0]
    return raw


def _normalize_anchor_step(step: str | None, *, previous: dict[str, Any] | None = None, contract: list[str] | None = None) -> str | None:
    raw = _clean_textish(step, max_len=64)
    previous = dict(previous or {})
    if raw and not _is_vague_short_followup(raw):
        return raw
    prior = _clean_textish(previous.get('next_expected_step') or previous.get('pending_step'), max_len=64)
    if prior:
        return prior
    items = [str(item).strip() for item in (contract or []) if str(item).strip()]
    if len(items) >= 2:
        return items[1]
    if items:
        return items[0]
    return raw


class SessionState(BaseModel):
    session_id: str
    workspace_id: str = "default"

    active_persona_id: str = "core"
    active_agent_id: str = "core_assistant"
    active_model_alias: str = "fast_persona"
    active_model_name: str = "qwen3:4b"
    active_model_tier: str = "fast"

    turn_count: int = 0
    transcript_enabled: bool = True
    stt_enabled: bool = False
    tts_enabled: bool = False
    streaming_enabled: bool = False

    pending_handoff_to_main: bool = False
    last_route_reason: str | None = None
    last_user_text: str | None = None
    last_reliable_user_text: str | None = None
    last_turn_was_low_confidence: bool = False
    last_turn_needs_confirmation: bool = False
    pending_audio_turn_ids: list[str] = Field(default_factory=list)
    last_transcript_id: str | None = None
    last_audio_input_ref: str | None = None
    last_audio_output_ref: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    input_state: dict[str, Any] = Field(default_factory=dict)
    dialogue_state: dict[str, Any] = Field(default_factory=dict)
    persona_state: dict[str, Any] = Field(default_factory=dict)

    def model_post_init(self, __context: Any) -> None:
        self._ensure_state_domains()

    def _ensure_state_domains(self) -> None:
        if not self.input_state:
            self.input_state = {
                'last_user_text': self.last_user_text,
                'last_reliable_user_text': self.last_reliable_user_text,
                'last_turn_was_low_confidence': self.last_turn_was_low_confidence,
                'last_turn_needs_confirmation': self.last_turn_needs_confirmation,
                'last_audio_input_ref': self.last_audio_input_ref,
                'pending_audio_turn_ids': list(self.pending_audio_turn_ids or []),
            }
        else:
            self.input_state.setdefault('last_user_text', self.last_user_text)
            self.input_state.setdefault('last_reliable_user_text', self.last_reliable_user_text)
            self.input_state.setdefault('last_turn_was_low_confidence', self.last_turn_was_low_confidence)
            self.input_state.setdefault('last_turn_needs_confirmation', self.last_turn_needs_confirmation)
            self.input_state.setdefault('last_audio_input_ref', self.last_audio_input_ref)
            self.input_state.setdefault('pending_audio_turn_ids', list(self.pending_audio_turn_ids or []))

        if not self.dialogue_state:
            self.dialogue_state = {
                'response_mode': self.metadata.get('response_mode', 'chat'),
                'task_contract': list(self.metadata.get('task_contract') or []),
                'should_use_glossary': bool(self.metadata.get('should_use_glossary', False)),
                'should_be_structured': bool(self.metadata.get('should_be_structured', False)),
                'cognitive_persona_id': self.metadata.get('cognitive_persona_id'),
                'correction_ledger': list(self.metadata.get('correction_ledger') or []),
                'last_turn_summary': self.metadata.get('last_turn_summary'),
                'reasoning_tier': self.metadata.get('reasoning_tier', 'lite'),
                'grounding_required': bool(self.metadata.get('grounding_required', False)),
                'persona_scope': self.metadata.get('persona_scope', 'full_social'),
                'carryover_mode': self.metadata.get('carryover_mode', 'none'),
                'task_anchor': dict(self.metadata.get('task_anchor') or {}),
                'social_residue': {
                    'active': False,
                    'thread_mode': None,
                    'last_need': None,
                    'last_assistant_act': None,
                    'response_mode': None,
                    'summary': None,
                    'updated_turn': None,
                    'carryover_strength': 0.0,
                    'turns_since_peak': 0,
                    'requested_assistant_act': None,
                    'bridge_hint': None,
                    **dict(self.metadata.get('social_residue') or {}),
                },
                'session_notes': list(self.metadata.get('session_notes') or []),
                'loop_guard': dict(self.metadata.get('loop_guard') or {}),
                'topic_registry': dict(self.metadata.get('topic_registry') or {'active': {}, 'dormant': []}),
                'action_plan_state': dict(self.metadata.get('action_plan_state') or {'steps': [], 'cursor': -1, 'kind': None, 'updated_turn': 0}),
                'referent_state': dict(self.metadata.get('referent_state') or {'recent': [], 'pending_offer': None, 'last_bound': None, 'last_assistant_reply': None, 'last_assistant_reply_mode': None, 'active_actor': None, 'active_target': None, 'active_subject_type': None, 'topic': None, 'bound_step': None, 'confidence': 0.0, 'updated_turn': 0}),
            }
        else:
            self.dialogue_state.setdefault('response_mode', self.metadata.get('response_mode', 'chat'))
            self.dialogue_state.setdefault('task_contract', list(self.metadata.get('task_contract') or []))
            self.dialogue_state.setdefault('should_use_glossary', bool(self.metadata.get('should_use_glossary', False)))
            self.dialogue_state.setdefault('should_be_structured', bool(self.metadata.get('should_be_structured', False)))
            self.dialogue_state.setdefault('cognitive_persona_id', self.metadata.get('cognitive_persona_id'))
            self.dialogue_state.setdefault('correction_ledger', list(self.metadata.get('correction_ledger') or []))
            self.dialogue_state.setdefault('last_turn_summary', self.metadata.get('last_turn_summary'))
            self.dialogue_state.setdefault('reasoning_tier', self.metadata.get('reasoning_tier', 'lite'))
            self.dialogue_state.setdefault('grounding_required', bool(self.metadata.get('grounding_required', False)))
            self.dialogue_state.setdefault('persona_scope', self.metadata.get('persona_scope', 'full_social'))
            self.dialogue_state.setdefault('carryover_mode', self.metadata.get('carryover_mode', 'none'))
            self.dialogue_state.setdefault('task_anchor', dict(self.metadata.get('task_anchor') or {}))
            self.dialogue_state.setdefault('social_residue', dict(self.metadata.get('social_residue') or {}))
            self.dialogue_state.setdefault('session_notes', list(self.metadata.get('session_notes') or []))
            self.dialogue_state.setdefault('loop_guard', dict(self.metadata.get('loop_guard') or {}))
            self.dialogue_state.setdefault('topic_registry', dict(self.metadata.get('topic_registry') or {'active': {}, 'dormant': []}))
            self.dialogue_state.setdefault('action_plan_state', dict(self.metadata.get('action_plan_state') or {'steps': [], 'cursor': -1, 'kind': None, 'updated_turn': 0}))
            self.dialogue_state.setdefault('referent_state', dict(self.metadata.get('referent_state') or {'recent': [], 'pending_offer': None, 'last_bound': None, 'last_assistant_reply': None, 'last_assistant_reply_mode': None, 'active_actor': None, 'active_target': None, 'active_subject_type': None, 'topic': None, 'bound_step': None, 'confidence': 0.0, 'updated_turn': 0}))
            self.dialogue_state.setdefault('latest_turn_state', dict(self.metadata.get('latest_turn_state') or {}))

        default_style_state = {
            'style_mode': 'strict',
            'style_intensity': 0.0,
            'last_playful_turn': -999,
            'recent_user_repair_count': 0,
            'recent_low_confidence_count': 0,
            'max_visible_playful_sentences': 0,
            'style_reason': 'init',
        }
        if not self.persona_state:
            self.persona_state = {
                'active_persona_id': self.active_persona_id,
                'active_agent_id': self.active_agent_id,
                'active_model_alias': self.active_model_alias,
                'active_model_name': self.active_model_name,
                'active_model_tier': self.active_model_tier,
                'last_route_reason': self.last_route_reason,
                'pending_handoff_to_main': self.pending_handoff_to_main,
                'style_state': dict(default_style_state),
            }
        else:
            self.persona_state.setdefault('active_persona_id', self.active_persona_id)
            self.persona_state.setdefault('active_agent_id', self.active_agent_id)
            self.persona_state.setdefault('active_model_alias', self.active_model_alias)
            self.persona_state.setdefault('active_model_name', self.active_model_name)
            self.persona_state.setdefault('active_model_tier', self.active_model_tier)
            self.persona_state.setdefault('last_route_reason', self.last_route_reason)
            self.persona_state.setdefault('pending_handoff_to_main', self.pending_handoff_to_main)
            style_state = dict(self.persona_state.get('style_state') or {})
            for key, value in default_style_state.items():
                style_state.setdefault(key, value)
            self.persona_state['style_state'] = style_state

        self._sync_metadata_from_dialogue_state()

    def _sync_metadata_from_dialogue_state(self) -> None:
        self.metadata['response_mode'] = self.dialogue_state.get('response_mode', 'chat')
        self.metadata['task_contract'] = list(self.dialogue_state.get('task_contract') or [])
        self.metadata['should_use_glossary'] = bool(self.dialogue_state.get('should_use_glossary', False))
        self.metadata['should_be_structured'] = bool(self.dialogue_state.get('should_be_structured', False))
        self.metadata['reasoning_tier'] = self.dialogue_state.get('reasoning_tier', 'lite')
        self.metadata['grounding_required'] = bool(self.dialogue_state.get('grounding_required', False))
        self.metadata['persona_scope'] = self.dialogue_state.get('persona_scope', 'full_social')
        self.metadata['carryover_mode'] = self.dialogue_state.get('carryover_mode', 'none')
        self.metadata['task_anchor'] = dict(self.dialogue_state.get('task_anchor') or {})
        self.metadata['social_residue'] = dict(self.dialogue_state.get('social_residue') or {})
        self.metadata['session_notes'] = list(self.dialogue_state.get('session_notes') or [])
        self.metadata['loop_guard'] = dict(self.dialogue_state.get('loop_guard') or {})
        self.metadata['topic_registry'] = dict(self.dialogue_state.get('topic_registry') or {'active': {}, 'dormant': []})
        self.metadata['action_plan_state'] = dict(self.dialogue_state.get('action_plan_state') or {'steps': [], 'cursor': -1, 'kind': None, 'updated_turn': 0})
        self.metadata['referent_state'] = dict(self.dialogue_state.get('referent_state') or {'recent': [], 'pending_offer': None, 'last_bound': None, 'last_assistant_reply': None, 'last_assistant_reply_mode': None, 'active_actor': None, 'active_target': None, 'active_subject_type': None, 'topic': None, 'bound_step': None, 'confidence': 0.0, 'updated_turn': 0})
        self.metadata['latest_turn_state'] = dict(self.dialogue_state.get('latest_turn_state') or {})
        cognitive_persona_id = self.dialogue_state.get('cognitive_persona_id')
        if cognitive_persona_id:
            self.metadata['cognitive_persona_id'] = cognitive_persona_id
        else:
            self.metadata.pop('cognitive_persona_id', None)
        self.metadata['correction_ledger'] = list(self.dialogue_state.get('correction_ledger') or [])
        last_turn_summary = self.dialogue_state.get('last_turn_summary')
        if last_turn_summary:
            self.metadata['last_turn_summary'] = last_turn_summary
        else:
            self.metadata.pop('last_turn_summary', None)

    @property
    def response_mode(self) -> str:
        return str(self.dialogue_state.get('response_mode') or self.metadata.get('response_mode') or 'chat')

    @property
    def task_contract(self) -> list[str]:
        raw = self.dialogue_state.get('task_contract') or self.metadata.get('task_contract') or []
        return [str(item) for item in raw if str(item).strip()]

    @property
    def reasoning_tier(self) -> str:
        return str(self.dialogue_state.get('reasoning_tier') or self.metadata.get('reasoning_tier') or 'lite')

    @property
    def grounding_required(self) -> bool:
        return bool(self.dialogue_state.get('grounding_required', self.metadata.get('grounding_required', False)))

    @property
    def persona_scope(self) -> str:
        return str(self.dialogue_state.get('persona_scope') or self.metadata.get('persona_scope') or 'full_social')

    @property
    def carryover_mode(self) -> str:
        return str(self.dialogue_state.get('carryover_mode') or self.metadata.get('carryover_mode') or 'none')

    @property
    def task_anchor(self) -> dict[str, Any]:
        return dict(self.dialogue_state.get('task_anchor') or self.metadata.get('task_anchor') or {})

    @property
    def social_residue(self) -> dict[str, Any]:
        residue = dict(self.dialogue_state.get('social_residue') or self.metadata.get('social_residue') or {})
        if not residue.get('active') and not residue.get('summary') and not residue.get('response_mode'):
            return {}
        return residue

    @property
    def session_notes(self) -> list[dict[str, Any]]:
        raw = self.dialogue_state.get('session_notes') or self.metadata.get('session_notes') or []
        return [dict(item) for item in raw if isinstance(item, dict)]

    @property
    def topic_registry(self) -> dict[str, Any]:
        raw = self.dialogue_state.get('topic_registry') or self.metadata.get('topic_registry') or {'active': {}, 'dormant': []}
        if isinstance(raw, dict):
            return {'active': dict(raw.get('active') or {}), 'dormant': [dict(item) for item in list(raw.get('dormant') or []) if isinstance(item, dict)]}
        return {'active': {}, 'dormant': []}


    @property
    def action_plan_state(self) -> dict[str, Any]:
        raw = self.dialogue_state.get('action_plan_state') or self.metadata.get('action_plan_state') or {'steps': [], 'cursor': -1, 'kind': None, 'focus_step': None, 'pending_step': None, 'updated_turn': 0}
        if isinstance(raw, dict):
            return {
                'steps': [str(item) for item in list(raw.get('steps') or []) if str(item).strip()],
                'cursor': int(-1 if raw.get('cursor') is None else raw.get('cursor')),
                'kind': raw.get('kind'),
                'focus_step': raw.get('focus_step'),
                'pending_step': raw.get('pending_step'),
                'updated_turn': int(raw.get('updated_turn') or 0),
            }
        return {'steps': [], 'cursor': -1, 'kind': None, 'focus_step': None, 'pending_step': None, 'updated_turn': 0}

    @property
    def referent_state(self) -> dict[str, Any]:
        raw = self.dialogue_state.get('referent_state') or self.metadata.get('referent_state') or {}
        return dict(raw) if isinstance(raw, dict) else {}

    @property
    def latest_turn_state(self) -> dict[str, Any]:
        raw = self.dialogue_state.get('latest_turn_state') or self.metadata.get('latest_turn_state') or {}
        return dict(raw) if isinstance(raw, dict) else {}

    @property
    def style_state(self) -> dict[str, Any]:
        self._ensure_state_domains()
        return dict(self.persona_state.get('style_state') or {})

    def set_last_assistant_reply(self, *, reply_text: str | None, response_mode: str | None = None) -> None:
        self._ensure_state_domains()
        referent = dict(self.dialogue_state.get('referent_state') or {})
        referent['last_assistant_reply'] = _clean_textish(reply_text, max_len=200)
        referent['last_assistant_reply_mode'] = str(response_mode or '') or None
        referent['updated_turn'] = self.turn_count
        self.dialogue_state['referent_state'] = referent
        self._sync_metadata_from_dialogue_state()

    def set_recent_referent(
        self,
        *,
        label: str,
        kind: str = 'topic',
        source: str = 'assistant',
        priority: float = 0.5,
        turn: int | None = None,
        pending: bool = False,
    ) -> None:
        self._ensure_state_domains()
        cleaned = _clean_textish(label, max_len=64)
        if not cleaned:
            return
        referent = dict(self.dialogue_state.get('referent_state') or {})
        recent = [dict(item) for item in list(referent.get('recent') or []) if isinstance(item, dict)]
        entry = {
            'label': cleaned,
            'kind': str(kind or 'topic'),
            'source': str(source or 'assistant'),
            'priority': float(priority or 0.0),
            'turn': int(self.turn_count if turn is None else turn),
        }
        deduped = []
        seen = False
        for item in recent:
            if str(item.get('label') or '') == cleaned and str(item.get('kind') or '') == entry['kind']:
                if not seen:
                    deduped.append(entry)
                    seen = True
                continue
            deduped.append(item)
        if not seen:
            deduped.insert(0, entry)
        deduped.sort(key=lambda item: (float(item.get('priority') or 0.0), int(item.get('turn') or 0)), reverse=True)
        referent['recent'] = deduped[:8]
        if pending:
            referent['pending_offer'] = dict(entry)
        elif referent.get('pending_offer') and str((referent.get('pending_offer') or {}).get('label') or '') == cleaned:
            referent['pending_offer'] = dict(entry)
        referent['updated_turn'] = self.turn_count
        self.dialogue_state['referent_state'] = referent
        self._sync_metadata_from_dialogue_state()

    def clear_pending_referent(self) -> None:
        self._ensure_state_domains()
        referent = dict(self.dialogue_state.get('referent_state') or {})
        referent['pending_offer'] = None
        self.dialogue_state['referent_state'] = referent
        self._sync_metadata_from_dialogue_state()

    def set_referent_state(
        self,
        *,
        active_actor: str | None = None,
        active_target: str | None = None,
        active_subject_type: str | None = None,
        topic: str | None = None,
        bound_step: str | None = None,
        confidence: float | None = None,
        updated_turn: int | None = None,
    ) -> None:
        self._ensure_state_domains()
        referent = dict(self.dialogue_state.get('referent_state') or {})
        referent.update({
            'active_actor': _clean_textish(active_actor, max_len=32) if active_actor is not None else referent.get('active_actor'),
            'active_target': _clean_textish(active_target, max_len=64) if active_target is not None else referent.get('active_target'),
            'active_subject_type': _clean_textish(active_subject_type, max_len=32) if active_subject_type is not None else referent.get('active_subject_type'),
            'topic': _clean_textish(topic, max_len=64) if topic is not None else referent.get('topic'),
            'bound_step': _clean_textish(bound_step, max_len=64) if bound_step is not None else referent.get('bound_step'),
            'confidence': float(confidence if confidence is not None else referent.get('confidence') or 0.0),
            'updated_turn': int(self.turn_count if updated_turn is None else updated_turn),
        })
        self.dialogue_state['referent_state'] = referent
        self._sync_metadata_from_dialogue_state()

    def recent_referent(self, *, max_turn_gap: int = 2, kinds: list[str] | None = None) -> dict[str, Any] | None:
        state = dict(self.dialogue_state.get('referent_state') or {})
        recent = []
        pending = state.get('pending_offer')
        if isinstance(pending, dict):
            recent.append(dict(pending))
        recent.extend(dict(item) for item in list(state.get('recent') or []) if isinstance(item, dict))
        allowed = {str(item) for item in list(kinds or []) if str(item).strip()}
        best = None
        for item in recent:
            label = _clean_textish(item.get('label') or item.get('text'), max_len=64)
            if not label:
                continue
            kind = str(item.get('kind') or '')
            if allowed and kind not in allowed:
                continue
            turn = item.get('turn')
            if isinstance(turn, int) and max(0, self.turn_count - turn) > max_turn_gap:
                continue
            candidate = dict(item)
            candidate['label'] = label
            if best is None:
                best = candidate
                continue
            if (float(candidate.get('priority') or 0.0), int(candidate.get('turn') or 0)) > (float(best.get('priority') or 0.0), int(best.get('turn') or 0)):
                best = candidate
        return best

    def set_latest_turn_state(self, payload: dict[str, Any] | None) -> None:
        self._ensure_state_domains()
        self.dialogue_state['latest_turn_state'] = dict(payload or {})
        self._sync_metadata_from_dialogue_state()

    def set_dialogue_context(
        self,
        *,
        response_mode: str,
        task_contract: list[str] | None = None,
        should_use_glossary: bool = False,
        should_be_structured: bool = False,
        cognitive_persona_id: str | None = None,
        reasoning_tier: str = 'lite',
        grounding_required: bool = False,
        persona_scope: str = 'full_social',
        carryover_mode: str = 'none',
    ) -> None:
        self._ensure_state_domains()
        self.dialogue_state['response_mode'] = response_mode or 'chat'
        self.dialogue_state['task_contract'] = list(task_contract or [])
        self.dialogue_state['should_use_glossary'] = bool(should_use_glossary)
        self.dialogue_state['should_be_structured'] = bool(should_be_structured)
        self.dialogue_state['cognitive_persona_id'] = cognitive_persona_id
        inferred_carryover = carryover_mode or 'none'
        if inferred_carryover == 'none' and response_mode != 'chat' and should_be_structured:
            inferred_carryover = 'task_only'
        self.dialogue_state['reasoning_tier'] = reasoning_tier or ('strong_local' if response_mode != 'chat' else 'lite')
        self.dialogue_state['grounding_required'] = bool(grounding_required or (response_mode != 'chat' and should_be_structured))
        self.dialogue_state['persona_scope'] = persona_scope or ('task_wrap_only' if response_mode != 'chat' and should_be_structured else 'full_social')
        self.dialogue_state['carryover_mode'] = inferred_carryover
        self._sync_metadata_from_dialogue_state()

    def set_task_anchor(
        self,
        *,
        response_mode: str,
        task_contract: list[str] | None = None,
        reasoning_tier: str = "lite",
        grounding_required: bool = False,
        persona_scope: str = "full_social",
        summary: str | None = None,
        current_topic: str | None = None,
        user_goal: str | None = None,
        last_answer_type: str | None = None,
        next_expected_step: str | None = None,
        unresolved_question: str | None = None,
        answer_depth: str | None = None,
        anchor_strength: int = 1,
        updated_turn: int | None = None,
        intent: str | None = None,
        entities: list[str] | None = None,
        open_loop: str | None = None,
    ) -> None:
        self._ensure_state_domains()
        previous = dict(self.dialogue_state.get('task_anchor') or {})
        contract = [str(item) for item in (task_contract or previous.get('task_contract') or []) if str(item).strip()]
        inferred_topic = _normalize_anchor_topic(current_topic, previous=previous, contract=contract)
        inferred_last_answer_type = last_answer_type or previous.get('last_answer_type') or response_mode
        inferred_next_step = _normalize_anchor_step(next_expected_step, previous=previous, contract=contract)
        created_turn = int(previous.get('created_turn') or (updated_turn if updated_turn is not None else self.turn_count))
        normalized_entities = [str(item) for item in (entities or previous.get('entities') or []) if str(item).strip()]
        normalized_user_goal = _clean_textish(user_goal, max_len=120) or _clean_textish(previous.get('last_user_goal'), max_len=120) or _clean_textish(previous.get('user_goal'), max_len=120)
        normalized_unresolved = _clean_textish(unresolved_question, max_len=120)
        normalized_open_loop = _clean_textish(open_loop, max_len=120) or normalized_unresolved or _clean_textish(previous.get('open_loop'), max_len=120)
        normalized_answer_depth = _clean_textish(answer_depth, max_len=32) or _clean_textish(previous.get('answer_depth'), max_len=32)
        self.dialogue_state['task_anchor'] = {
            'response_mode': response_mode,
            'task_contract': contract,
            'reasoning_tier': reasoning_tier,
            'grounding_required': bool(grounding_required),
            'persona_scope': persona_scope,
            'summary': summary or previous.get('summary'),
            'current_topic': inferred_topic,
            'user_goal': normalized_user_goal,
            'last_user_goal': normalized_user_goal,
            'last_answer_type': inferred_last_answer_type,
            'next_expected_step': inferred_next_step,
            'pending_step': inferred_next_step,
            'unresolved_question': normalized_unresolved or previous.get('unresolved_question'),
            'answer_depth': normalized_answer_depth,
            'anchor_strength': int(anchor_strength),
            'updated_turn': int(updated_turn) if updated_turn is not None else self.turn_count,
            'intent': intent or previous.get('intent') or response_mode,
            'entities': normalized_entities[:6],
            'open_loop': normalized_open_loop,
            'resume_count': 0,
            'non_task_turns': 0,
            'created_turn': created_turn,
        }
        loop_guard = dict(self.dialogue_state.get('loop_guard') or {})
        loop_guard['active_until_turn'] = 0
        loop_guard['repeat_count'] = 0
        self.dialogue_state['loop_guard'] = loop_guard
        self._sync_metadata_from_dialogue_state()

    def clear_task_anchor(self) -> None:
        self._ensure_state_domains()
        self.dialogue_state['task_anchor'] = {}
        self._sync_metadata_from_dialogue_state()

    def set_interaction_directive(self, directive: dict[str, Any]) -> None:
        self._ensure_state_domains()
        self.dialogue_state['interaction_directive'] = dict(directive or {})
        self._sync_metadata_from_dialogue_state()

    def get_interaction_directive(self) -> dict[str, Any]:
        self._ensure_state_domains()
        return dict(self.dialogue_state.get('interaction_directive') or {})

    def clear_interaction_directive(self) -> None:
        self._ensure_state_domains()
        self.dialogue_state['interaction_directive'] = {}
        self._sync_metadata_from_dialogue_state()

    def set_social_residue(
        self,
        *,
        response_mode: str,
        summary: str | None = None,
        thread_mode: str | None = None,
        bid_active: bool = False,
        affective_need: str | None = None,
        last_assistant_act: str | None = None,
        updated_turn: int | None = None,
        carryover_strength: float | None = None,
        turns_since_peak: int | None = None,
        requested_assistant_act: str | None = None,
        bridge_hint: str | None = None,
    ) -> None:
        self._ensure_state_domains()
        previous = dict(self.dialogue_state.get('social_residue') or {})
        strength = float(carryover_strength if carryover_strength is not None else (1.0 if bid_active else 0.0))
        strength = max(0.0, min(1.0, strength))
        self.dialogue_state['social_residue'] = {
            'response_mode': response_mode,
            'summary': summary or previous.get('summary'),
            'thread_mode': thread_mode or previous.get('thread_mode'),
            'active': bool(bid_active) and strength > 0.0,
            'last_need': affective_need or previous.get('last_need'),
            'last_assistant_act': last_assistant_act or previous.get('last_assistant_act'),
            'updated_turn': updated_turn,
            'carryover_strength': strength if bid_active else 0.0,
            'turns_since_peak': int(turns_since_peak or 0),
            'requested_assistant_act': requested_assistant_act or previous.get('requested_assistant_act'),
            'bridge_hint': bridge_hint or previous.get('bridge_hint'),
        }
        self._sync_metadata_from_dialogue_state()

    def decay_social_residue(
        self,
        *,
        factor: float = 0.58,
        floor: float = 0.18,
        bridge_hint: str | None = None,
    ) -> None:
        self._ensure_state_domains()
        previous = dict(self.dialogue_state.get('social_residue') or {})
        if not previous.get('active'):
            return
        strength = max(0.0, min(1.0, float(previous.get('carryover_strength') or 0.0) * float(factor)))
        turns_since_peak = int(previous.get('turns_since_peak') or 0) + 1
        if strength < floor or turns_since_peak >= 3:
            self.clear_social_residue()
            return
        self.dialogue_state['social_residue'] = {
            **previous,
            'active': True,
            'carryover_strength': strength,
            'turns_since_peak': turns_since_peak,
            'bridge_hint': bridge_hint or previous.get('bridge_hint'),
        }
        self._sync_metadata_from_dialogue_state()

    def clear_social_residue(self) -> None:
        self._ensure_state_domains()
        self.dialogue_state['social_residue'] = {
            'active': False,
            'thread_mode': None,
            'last_need': None,
            'last_assistant_act': None,
            'response_mode': None,
            'summary': None,
            'updated_turn': None,
            'carryover_strength': 0.0,
            'turns_since_peak': 0,
            'requested_assistant_act': None,
            'bridge_hint': None,
        }
        self._sync_metadata_from_dialogue_state()

    def append_session_note(
        self,
        *,
        topic: str | None,
        response_mode: str,
        user_goal: str | None = None,
        open_loop: str | None = None,
        entities: list[str] | None = None,
        note: str | None = None,
        updated_turn: int | None = None,
        topic_class: str | None = None,
        resolved_items: list[str] | None = None,
        ttl: int | None = None,
        priority: float | None = None,
        pending_step: str | None = None,
        **_: Any,
    ) -> None:
        self._ensure_state_domains()
        previous_anchor = dict(self.dialogue_state.get('task_anchor') or {})
        normalized_topic = _normalize_anchor_topic(topic, previous=previous_anchor)
        normalized_goal = _clean_textish(user_goal, max_len=120)
        normalized_open_loop = _clean_textish(open_loop, max_len=120)
        normalized_note = _clean_textish(note, max_len=120)
        normalized_pending_step = _normalize_anchor_step(pending_step, previous=previous_anchor, contract=[normalized_topic] if normalized_topic else [])
        if not any([normalized_topic, normalized_goal, normalized_open_loop, normalized_note, normalized_pending_step]):
            return
        notes = [dict(item) for item in (self.dialogue_state.get('session_notes') or []) if isinstance(item, dict)]
        entry_turn = int(updated_turn) if updated_turn is not None else self.turn_count
        entry_ttl = int(ttl) if ttl is not None else 6
        entry_priority = float(priority) if priority is not None else 1.0
        entry = {
            'topic': normalized_topic,
            'topic_class': topic_class or 'general',
            'response_mode': response_mode,
            'user_goal': normalized_goal,
            'open_loop': normalized_open_loop,
            'pending_step': normalized_pending_step,
            'entities': [str(item) for item in (entities or []) if str(item).strip()][:6],
            'note': normalized_note,
            'resolved_items': [str(item) for item in (resolved_items or []) if str(item).strip()][:6],
            'ttl': entry_ttl,
            'priority': entry_priority,
            'updated_turn': entry_turn,
            'expires_after_turn': entry_turn + entry_ttl,
        }
        merged: list[dict[str, Any]] = []
        combined = None
        for item in notes:
            try:
                updated = int(item.get('updated_turn') or 0)
                ttl_value = int(item.get('ttl') or 0)
            except (TypeError, ValueError):
                updated = 0
                ttl_value = 0
            if ttl_value > 0 and (self.turn_count - updated) > ttl_value:
                continue
            same_topic = str(item.get('topic') or '').strip() == str(entry.get('topic') or '').strip()
            same_mode = str(item.get('response_mode') or '').strip() == str(entry.get('response_mode') or '').strip()
            if same_topic and same_mode and entry.get('topic'):
                combined = dict(item)
                combined.update({k: v for k, v in entry.items() if v not in (None, '', [], {})})
                existing_resolved = [str(x) for x in (item.get('resolved_items') or []) if str(x).strip()]
                fresh_resolved = [str(x) for x in (entry.get('resolved_items') or []) if str(x).strip()]
                combined['resolved_items'] = list(dict.fromkeys(existing_resolved + fresh_resolved))[:8]
                if entry.get('open_loop'):
                    combined['open_loop'] = entry.get('open_loop')
                if entry.get('pending_step'):
                    combined['pending_step'] = entry.get('pending_step')
                combined['priority'] = max(float(item.get('priority') or 0.0), entry_priority)
                combined['updated_turn'] = max(int(item.get('updated_turn') or 0), entry_turn)
                combined['ttl'] = max(int(item.get('ttl') or 0), entry_ttl)
                combined['expires_after_turn'] = int(combined['updated_turn']) + int(combined['ttl'])
                continue
            merged.append(item)
        if combined is None:
            combined = entry
        merged.append(combined)
        merged.sort(key=lambda item: (float(item.get('priority') or 0.0), int(item.get('updated_turn') or 0)), reverse=True)
        self.dialogue_state['session_notes'] = merged[:6]
        self._sync_metadata_from_dialogue_state()


    def set_action_plan(self, *, steps: list[str], kind: str | None = None, cursor: int = 0) -> None:
        self._ensure_state_domains()
        cleaned_steps = [str(item).strip() for item in (steps or []) if str(item).strip()]
        if not cleaned_steps:
            self.dialogue_state['action_plan_state'] = {'steps': [], 'cursor': -1, 'kind': kind, 'focus_step': None, 'pending_step': None, 'updated_turn': self.turn_count}
            self._sync_metadata_from_dialogue_state()
            return
        bounded_cursor = max(0, min(int(cursor), len(cleaned_steps) - 1))
        focus_step = cleaned_steps[bounded_cursor]
        pending_step = cleaned_steps[bounded_cursor + 1] if bounded_cursor + 1 < len(cleaned_steps) else None
        self.dialogue_state['action_plan_state'] = {
            'steps': cleaned_steps,
            'cursor': bounded_cursor,
            'kind': kind,
            'focus_step': focus_step,
            'pending_step': pending_step,
            'updated_turn': self.turn_count,
        }
        anchor = dict(self.dialogue_state.get('task_anchor') or {})
        if anchor:
            anchor['pending_step'] = focus_step
            anchor['next_expected_step'] = focus_step
            anchor['updated_turn'] = self.turn_count
            self.dialogue_state['task_anchor'] = anchor
        self._sync_metadata_from_dialogue_state()

    def advance_action_plan(self) -> str | None:
        self._ensure_state_domains()
        plan = dict(self.dialogue_state.get('action_plan_state') or {})
        steps = [str(item).strip() for item in list(plan.get('steps') or []) if str(item).strip()]
        if not steps:
            return None
        raw_cursor = plan.get('cursor')
        cursor = max(-1, min(int(-1 if raw_cursor is None else raw_cursor), len(steps) - 1))
        if cursor < len(steps) - 1:
            cursor += 1
        plan['steps'] = steps
        plan['cursor'] = cursor
        plan['focus_step'] = steps[cursor] if 0 <= cursor < len(steps) else None
        plan['pending_step'] = steps[cursor + 1] if cursor + 1 < len(steps) else None
        plan['updated_turn'] = self.turn_count
        self.dialogue_state['action_plan_state'] = plan
        current = steps[cursor]
        anchor = dict(self.dialogue_state.get('task_anchor') or {})
        if anchor:
            anchor['pending_step'] = current
            anchor['next_expected_step'] = current
            anchor['updated_turn'] = self.turn_count
            self.dialogue_state['task_anchor'] = anchor
        self._sync_metadata_from_dialogue_state()
        return current

    def clear_action_plan(self) -> None:
        self._ensure_state_domains()
        self.dialogue_state['action_plan_state'] = {'steps': [], 'cursor': -1, 'kind': None, 'focus_step': None, 'pending_step': None, 'updated_turn': self.turn_count}
        self._sync_metadata_from_dialogue_state()

    def current_action_step(self) -> str | None:
        plan = self.action_plan_state
        steps = plan.get('steps') or []
        cursor = int(-1 if plan.get('cursor') is None else plan.get('cursor'))
        if 0 <= cursor < len(steps):
            return str(steps[cursor])
        return None

    def next_action_step(self) -> str | None:
        plan = self.action_plan_state
        steps = plan.get('steps') or []
        cursor = int(-1 if plan.get('cursor') is None else plan.get('cursor'))
        nxt = cursor + 1
        if 0 <= nxt < len(steps):
            return str(steps[nxt])
        return None

    def set_active_topic(
        self,
        *,
        topic: str | None,
        topic_class: str | None = None,
        entities: list[str] | None = None,
        priority: float = 0.82,
        source: str | None = None,
    ) -> None:
        self._ensure_state_domains()
        topic = str(topic or '').strip()
        registry = dict(self.dialogue_state.get('topic_registry') or {'active': {}, 'dormant': []})
        active = dict(registry.get('active') or {})
        dormant = [dict(item) for item in list(registry.get('dormant') or []) if isinstance(item, dict)]
        if topic:
            old_topic = str(active.get('topic') or '').strip()
            if old_topic and old_topic != topic:
                dormant.insert(0, {
                    'topic': old_topic,
                    'topic_class': active.get('topic_class'),
                    'entities': list(active.get('entities') or []),
                    'priority': float(active.get('priority') or 0.35),
                    'last_turn': int(active.get('last_turn') or self.turn_count),
                    'status': 'dormant',
                })
            active = {
                'topic': topic,
                'topic_class': topic_class or active.get('topic_class') or 'general',
                'entities': [str(item) for item in (entities or active.get('entities') or []) if str(item).strip()][:6],
                'priority': float(priority),
                'last_turn': self.turn_count,
                'status': 'active',
                'source': source or active.get('source') or 'runtime',
            }
        else:
            active = {}
        normalized_dormant = []
        seen = {str(active.get('topic') or '').strip()} if active else set()
        for item in dormant:
            t = str(item.get('topic') or '').strip()
            if not t or t in seen:
                continue
            seen.add(t)
            normalized_dormant.append(item)
        registry['active'] = active
        registry['dormant'] = normalized_dormant[:4]
        self.dialogue_state['topic_registry'] = registry
        self._sync_metadata_from_dialogue_state()

    def get_active_topic(self) -> Dict[str, Any]:
        current = self.metadata.get("current_active_topic", {})
        return current if isinstance(current, dict) else {}

    def clear_active_topic(self) -> None:
        self._ensure_state_domains()
        registry = dict(self.dialogue_state.get('topic_registry') or {'active': {}, 'dormant': []})
        registry['active'] = {}
        self.dialogue_state['topic_registry'] = registry
        self._sync_metadata_from_dialogue_state()

    def reset_thread_context(self) -> None:
        self._ensure_state_domains()
        self.dialogue_state['task_anchor'] = {}
        self.dialogue_state['social_residue'] = {}
        self.dialogue_state['session_notes'] = []
        self.dialogue_state['topic_registry'] = {'active': {}, 'dormant': []}
        self._sync_metadata_from_dialogue_state()

    def recent_session_notes(self, limit: int = 2) -> list[dict[str, Any]]:
        self._ensure_state_domains()
        notes = [dict(item) for item in (self.dialogue_state.get('session_notes') or []) if isinstance(item, dict)]
        current_turn = self.turn_count
        filtered: list[dict[str, Any]] = []
        for item in notes:
            try:
                updated_turn = int(item.get('updated_turn') or 0)
                ttl = int(item.get('ttl') or 0)
            except (TypeError, ValueError):
                updated_turn = 0
                ttl = 0
            if ttl > 0 and (current_turn - updated_turn) > ttl:
                continue
            filtered.append(item)
        filtered.sort(key=lambda item: (float(item.get('priority') or 0.0), int(item.get('updated_turn') or 0)), reverse=True)
        return filtered[: max(1, limit)]

    def has_recent_task_anchor(self, *, max_turn_gap: int = 8) -> bool:
        anchor = self.task_anchor
        if not anchor:
            return False
        try:
            updated_turn = int(anchor.get('updated_turn') or 0)
            anchor_strength = int(anchor.get('anchor_strength') or 0)
        except (TypeError, ValueError):
            updated_turn = 0
            anchor_strength = 0
        return anchor_strength >= 2 and (self.turn_count - updated_turn) <= max_turn_gap

    def weaken_task_anchor(self, *, clear_after: int = 2) -> None:
        self._ensure_state_domains()
        anchor = dict(self.dialogue_state.get('task_anchor') or {})
        if not anchor:
            return
        try:
            non_task_turns = int(anchor.get('non_task_turns') or 0) + 1
        except (TypeError, ValueError):
            non_task_turns = 1
        try:
            anchor_strength = max(0, int(anchor.get('anchor_strength') or 0) - 1)
        except (TypeError, ValueError):
            anchor_strength = 0
        if non_task_turns >= max(1, clear_after) or anchor_strength <= 0:
            self.clear_task_anchor()
            return
        anchor['non_task_turns'] = non_task_turns
        anchor['anchor_strength'] = anchor_strength
        self.dialogue_state['task_anchor'] = anchor
        self._sync_metadata_from_dialogue_state()

    def note_anchor_resume(self) -> None:
        self._ensure_state_domains()
        anchor = dict(self.dialogue_state.get('task_anchor') or {})
        if not anchor:
            return
        try:
            resume_count = int(anchor.get('resume_count') or 0) + 1
        except (TypeError, ValueError):
            resume_count = 1
        anchor['resume_count'] = resume_count
        anchor['updated_turn'] = self.turn_count
        self.dialogue_state['task_anchor'] = anchor
        self._sync_metadata_from_dialogue_state()

    def should_block_anchor_resume(self) -> bool:
        self._ensure_state_domains()
        guard = dict(self.dialogue_state.get('loop_guard') or {})
        try:
            active_until = int(guard.get('active_until_turn') or 0)
        except (TypeError, ValueError):
            active_until = 0
        if active_until > 0 and active_until >= self.turn_count:
            return True
        anchor = dict(self.dialogue_state.get('task_anchor') or {})
        if not anchor:
            return False
        try:
            resume_count = int(anchor.get('resume_count') or 0)
            non_task_turns = int(anchor.get('non_task_turns') or 0)
        except (TypeError, ValueError):
            resume_count = 0
            non_task_turns = 0
        # 2026-04-08 mixed rollback baseline 修正：避免刚建立线程时过早阻断 resume。
        if non_task_turns >= 3:
            return True
        return resume_count >= 3 and non_task_turns >= 1

    def note_reply_pattern(self, reply_text: str, *, response_mode: str) -> None:
        self._ensure_state_domains()
        normalized = re.sub(r'\s+', '', (reply_text or '').strip())[:160]
        guard = dict(self.dialogue_state.get('loop_guard') or {})
        last_sig = str(guard.get('last_reply_signature') or '')
        last_mode = str(guard.get('last_response_mode') or '')
        repeat_count = int(guard.get('repeat_count') or 0)
        if normalized and normalized == last_sig and response_mode == last_mode:
            repeat_count += 1
        else:
            repeat_count = 1 if normalized else 0
        guard.update({
            'last_reply_signature': normalized,
            'last_response_mode': response_mode,
            'repeat_count': repeat_count,
            'active_until_turn': self.turn_count + 1 if repeat_count >= 2 else 0,
            'reason': 'repeated_reply_pattern' if repeat_count >= 2 else '',
        })
        self.dialogue_state['loop_guard'] = guard
        if repeat_count >= 2:
            self.dialogue_state['task_anchor'] = {}
            self.dialogue_state['social_residue'] = {}
        self._sync_metadata_from_dialogue_state()

    def set_style_state(
        self,
        *,
        style_mode: str,
        intensity: float,
        reason: str,
        allow_playful_sentence: bool = False,
        max_visible_playful_sentences: int = 0,
        user_repair_increment: int = 0,
        low_confidence_increment: int = 0,
    ) -> None:
        self._ensure_state_domains()
        style_state = dict(self.persona_state.get('style_state') or {})
        style_state['style_mode'] = style_mode or 'strict'
        style_state['style_intensity'] = round(max(0.0, min(1.0, float(intensity or 0.0))), 2)
        style_state['style_reason'] = reason or 'unknown'
        style_state['max_visible_playful_sentences'] = int(max(0, max_visible_playful_sentences or 0))
        if allow_playful_sentence:
            style_state['last_playful_turn'] = self.turn_count
        style_state['recent_user_repair_count'] = max(0, int(style_state.get('recent_user_repair_count') or 0) + int(user_repair_increment or 0))
        style_state['recent_low_confidence_count'] = max(0, int(style_state.get('recent_low_confidence_count') or 0) + int(low_confidence_increment or 0))
        self.persona_state['style_state'] = style_state

    def decay_style_counters(self) -> None:
        self._ensure_state_domains()
        style_state = dict(self.persona_state.get('style_state') or {})
        style_state['recent_user_repair_count'] = max(0, int(style_state.get('recent_user_repair_count') or 0) - 1)
        style_state['recent_low_confidence_count'] = max(0, int(style_state.get('recent_low_confidence_count') or 0) - 1)
        self.persona_state['style_state'] = style_state

    def set_last_turn_summary(self, summary: str | None) -> None:
        self._ensure_state_domains()
        if summary:
            self.dialogue_state['last_turn_summary'] = summary
        else:
            self.dialogue_state['last_turn_summary'] = None
        self._sync_metadata_from_dialogue_state()

    def bump_turn(self, user_text: str | None = None, *, reliable: bool = True, needs_confirmation: bool = False) -> None:
        self.turn_count += 1
        self._ensure_state_domains()
        if user_text is not None:
            self.last_user_text = user_text
            self.input_state['last_user_text'] = user_text
        if reliable and user_text:
            self.last_reliable_user_text = user_text
            self.input_state['last_reliable_user_text'] = user_text
        self.last_turn_was_low_confidence = not reliable
        self.last_turn_needs_confirmation = bool(needs_confirmation)
        self.input_state['last_turn_was_low_confidence'] = self.last_turn_was_low_confidence
        self.input_state['last_turn_needs_confirmation'] = self.last_turn_needs_confirmation
        if not reliable or needs_confirmation:
            self.set_style_state(
                style_mode='strict',
                intensity=0.0,
                reason='bump_turn_low_confidence_guard',
                allow_playful_sentence=False,
                max_visible_playful_sentences=0,
                low_confidence_increment=1,
            )
        else:
            self.decay_style_counters()


    def apply_route(
        self,
        *,
        persona_id: str,
        model_alias: str,
        model_name: str,
        model_tier: str,
        route_reason: str,
        pending_handoff_to_main: bool,
    ) -> None:
        self._ensure_state_domains()
        self.active_persona_id = persona_id or self.active_persona_id
        self.active_model_alias = model_alias or self.active_model_alias
        self.active_model_name = model_name or self.active_model_name
        self.active_model_tier = model_tier or self.active_model_tier
        self.last_route_reason = route_reason
        self.pending_handoff_to_main = bool(pending_handoff_to_main)
        self.persona_state.update({
            'active_persona_id': self.active_persona_id,
            'active_model_alias': self.active_model_alias,
            'active_model_name': self.active_model_name,
            'active_model_tier': self.active_model_tier,
            'last_route_reason': self.last_route_reason,
            'pending_handoff_to_main': self.pending_handoff_to_main,
        })

    def bind_transcript(self, transcript_id: str | None) -> None:
        if transcript_id:
            self.last_transcript_id = transcript_id

    def bind_audio_input(self, audio_input_ref: str | None) -> None:
        if audio_input_ref:
            self.last_audio_input_ref = audio_input_ref
            self.input_state['last_audio_input_ref'] = audio_input_ref

    def bind_audio_output(self, audio_output_ref: str | None) -> None:
        if audio_output_ref:
            self.last_audio_output_ref = audio_output_ref

    def note_user_correction(self, user_text: str) -> None:
        self._ensure_state_domains()
        ledger = list(self.dialogue_state.get('correction_ledger') or [])
        text = (user_text or '').strip()
        if text:
            ledger.append(text[:160])
        self.dialogue_state['correction_ledger'] = ledger[-6:]
        self._sync_metadata_from_dialogue_state()
        self.set_style_state(
            style_mode='strict',
            intensity=0.0,
            reason='user_correction_noted',
            allow_playful_sentence=False,
            max_visible_playful_sentences=0,
            user_repair_increment=1,
        )

    def record_input_observation(
        self,
        *,
        input_mode: str,
        raw_text: str | None,
        normalized_text: str | None,
        reliable: bool,
        needs_confirmation: bool,
        audio_input_ref: str | None = None,
        confidence: float | None = None,
        confidence_band: str | None = None,
        gate_reason: str | None = None,
        confirmation_mode: str | None = None,
        repeat_consensus_hit: bool | None = None,
        repeat_consensus_count: int | None = None,
    ) -> None:
        self._ensure_state_domains()
        if raw_text is not None:
            self.last_user_text = raw_text
            self.input_state['last_user_text'] = raw_text
            self.input_state['raw_text'] = raw_text
        if normalized_text is not None:
            self.input_state['normalized_text'] = normalized_text
        if reliable and normalized_text:
            self.last_reliable_user_text = normalized_text
            self.input_state['last_reliable_user_text'] = normalized_text
        self.last_turn_was_low_confidence = not reliable
        self.last_turn_needs_confirmation = bool(needs_confirmation)
        self.input_state['last_turn_was_low_confidence'] = self.last_turn_was_low_confidence
        self.input_state['last_turn_needs_confirmation'] = self.last_turn_needs_confirmation
        self.input_state['last_input_mode'] = input_mode
        if confidence is not None:
            self.input_state['last_confidence'] = float(confidence)
        if confidence_band:
            self.input_state['last_confidence_band'] = confidence_band
        if gate_reason is not None:
            self.input_state['last_gate_reason'] = gate_reason
            self.metadata['last_voice_gate_reason'] = gate_reason
        if confirmation_mode is not None:
            self.input_state['last_confirmation_mode'] = confirmation_mode
        if repeat_consensus_hit is not None:
            self.input_state['last_repeat_consensus_hit'] = bool(repeat_consensus_hit)
        if repeat_consensus_count is not None:
            self.input_state['last_repeat_consensus_count'] = int(repeat_consensus_count)
        if audio_input_ref:
            self.bind_audio_input(audio_input_ref)
        if needs_confirmation:
            self.set_style_state(
                style_mode='strict',
                intensity=0.0,
                reason='awaiting_confirmation',
                allow_playful_sentence=False,
                max_visible_playful_sentences=0,
                low_confidence_increment=1,
            )
        else:
            self.decay_style_counters()

    def start_audio_turn(self, audio_turn_id: str | None) -> None:
        if not audio_turn_id:
            return
        pending = list(self.pending_audio_turn_ids or [])
        pending.append(audio_turn_id)
        self.pending_audio_turn_ids = pending[-8:]
        self.input_state['pending_audio_turn_ids'] = list(self.pending_audio_turn_ids)

    def to_snapshot_state(self) -> dict[str, Any]:
        self._ensure_state_domains()
        return self.model_dump(mode='json')

    @classmethod
    def from_snapshot_state(cls, raw: dict[str, Any] | None) -> 'SessionState' | None:
        if not raw:
            return None
        return cls(**raw)
