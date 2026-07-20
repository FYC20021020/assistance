from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from backend.app.audio.confirmation import confidence_band_for_result, determine_confirmation_decision
from backend.app.audio.normalizer import normalize_asr_text
from backend.app.audio.stt_adapter import STTAdapter, STTResult
from backend.app.audio.turn_taking import VoiceInputState, VoiceTurnTakingManager
from backend.app.audio.voice_ingress import VoiceGateDecision, VoiceIngressPolicy


@dataclass
class AudioTurnOutcome:
    stt_result: STTResult
    gate_decision: VoiceGateDecision
    normalized_text: str
    confidence_band: str
    needs_confirmation: bool
    reliable: bool
    audio_input_ref: str | None
    confirmation_mode: str = 'pass'
    repeat_consensus_hit: bool = False
    repeat_consensus_count: int = 0
    soft_confirmation_hint: str | None = None
    state_update: VoiceInputState | None = None


class AudioTurnPipeline:
    def __init__(
        self,
        *,
        stt_adapter: STTAdapter,
        voice_ingress: VoiceIngressPolicy,
        turn_taking: VoiceTurnTakingManager,
        session_is_active: Callable[[str], bool],
    ) -> None:
        self.stt = stt_adapter
        self.voice_ingress = voice_ingress
        self.turn_taking = turn_taking
        self.session_is_active = session_is_active

    def transcribe_only(
        self,
        *,
        audio_path: str | Path,
        language: str | None,
        prompt: str | None,
        anchor_topic: str | None = None,
    ) -> AudioTurnOutcome:
        stt_result = self.stt.transcribe(audio_path, language=language, prompt=prompt)
        normalized_text = normalize_asr_text(stt_result.text)
        confidence_band = confidence_band_for_result(
            stt_result,
            low_threshold=self.stt.config.low_confidence_threshold,
            medium_threshold=self.stt.config.medium_confidence_threshold,
        )
        decision = determine_confirmation_decision(
            stt_result,
            low_threshold=self.stt.config.low_confidence_threshold,
            medium_threshold=self.stt.config.medium_confidence_threshold,
            anchor_topic=anchor_topic,
        )
        needs_confirmation = decision.needs_confirmation
        gate_decision = VoiceGateDecision(
            should_auto_respond=False,
            normalized_text=normalized_text,
            gate_reason='manual_commit_only',
        )
        return AudioTurnOutcome(
            stt_result=stt_result,
            gate_decision=gate_decision,
            normalized_text=normalized_text,
            confidence_band=confidence_band,
            needs_confirmation=needs_confirmation,
            reliable=(confidence_band not in {'low', 'unknown'} and not needs_confirmation),
            audio_input_ref=stt_result.audio_ref or str(audio_path),
            confirmation_mode=decision.confirmation_mode,
            repeat_consensus_hit=decision.repeat_consensus_hit,
            repeat_consensus_count=decision.repeat_consensus_count,
            soft_confirmation_hint=decision.soft_confirmation_hint,
            state_update=None,
        )

    def transcribe_and_classify(
        self,
        *,
        audio_path: str | Path,
        session_id: str,
        workspace_id: str,
        persona_id: str,
        language: str | None,
        prompt: str | None,
        requested_auto_respond: bool,
        wake_word_override: str | None,
        owner_phrase_override: str | None,
        require_owner_phrase: bool,
        interaction_mode: str,
        resume_session: bool,
        record_state: bool = True,
        anchor_topic: str | None = None,
    ) -> AudioTurnOutcome:
        stt_result = self.stt.transcribe(audio_path, language=language, prompt=prompt)
        gate_decision = self.voice_ingress.evaluate_text(
            stt_result.text,
            requested_auto_respond=requested_auto_respond,
            wake_word_override=wake_word_override,
            owner_phrase_override=owner_phrase_override,
            require_owner_phrase=require_owner_phrase,
            session_is_active=self.session_is_active(session_id),
            stt_confidence=stt_result.confidence,
            interaction_mode=interaction_mode,
        )
        normalized_text = normalize_asr_text(gate_decision.normalized_text or stt_result.text)
        confidence_band = confidence_band_for_result(
            stt_result,
            low_threshold=self.stt.config.low_confidence_threshold,
            medium_threshold=self.stt.config.medium_confidence_threshold,
        )
        recent_samples = self.turn_taking.get_recent_voice_inputs(
            session_id=session_id,
            workspace_id=workspace_id,
            persona_id=persona_id,
            resume_session=resume_session,
        )
        decision = determine_confirmation_decision(
            stt_result,
            low_threshold=self.stt.config.low_confidence_threshold,
            medium_threshold=self.stt.config.medium_confidence_threshold,
            recent_samples=recent_samples,
            anchor_topic=anchor_topic,
        )
        needs_confirmation = decision.needs_confirmation
        reliable = confidence_band not in {'low', 'unknown'} and not needs_confirmation
        audio_input_ref = stt_result.audio_ref or str(audio_path)
        state_update = None
        if record_state:
            state_update = self.turn_taking.bind_voice_input(
                session_id=session_id,
                workspace_id=workspace_id,
                persona_id=persona_id,
                raw_text=stt_result.text,
                normalized_text=normalized_text,
                audio_input_ref=audio_input_ref,
                confidence=stt_result.confidence,
                confidence_band=confidence_band,
                reliable=reliable,
                needs_confirmation=needs_confirmation,
                gate_reason=gate_decision.gate_reason,
                resume_session=resume_session,
                confirmation_mode=decision.confirmation_mode,
                repeat_consensus_hit=decision.repeat_consensus_hit,
                repeat_consensus_count=decision.repeat_consensus_count,
            )
        gate_decision.normalized_text = normalized_text
        return AudioTurnOutcome(
            stt_result=stt_result,
            gate_decision=gate_decision,
            normalized_text=normalized_text,
            confidence_band=confidence_band,
            needs_confirmation=needs_confirmation,
            reliable=reliable,
            audio_input_ref=audio_input_ref,
            confirmation_mode=decision.confirmation_mode,
            repeat_consensus_hit=decision.repeat_consensus_hit,
            repeat_consensus_count=decision.repeat_consensus_count,
            soft_confirmation_hint=decision.soft_confirmation_hint,
            state_update=state_update,
        )
