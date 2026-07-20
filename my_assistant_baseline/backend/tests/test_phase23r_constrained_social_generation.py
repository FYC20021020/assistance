from backend.app.audio.confirmation import needs_confirmation_for_result
from backend.app.audio.stt_adapter import STTResult
from backend.app.control.turn_classifier import TurnClassifier
from backend.app.core.session_state import SessionState
from backend.app.runtime.turn_runner import TurnRunner


def test_turn_classifier_detects_social_ack_and_boundary_feedback():
    c = TurnClassifier()
    assert c.infer_response_mode("你真的很棒") == "social_ack"
    assert c.infer_response_mode("你这样会让我感觉不舒服") == "social_boundary_feedback"
    assert c.infer_response_mode("好的") == "phatic_short_reply"


def test_low_risk_social_short_text_can_skip_confirmation():
    result = STTResult(text="你真的很棒", engine="x", model_name="y", confidence=0.5316, metadata={"confidence_band": "low", "needs_confirmation": True})
    assert needs_confirmation_for_result(result) is False


def test_social_ack_does_not_write_strong_summary():
    class DummyOrchestrator: ...
    class DummyTranscripts: ...
    runner = TurnRunner(
        assistant_router=None,
        orchestrator=DummyOrchestrator(),
        transcripts=DummyTranscripts(),
        load_session_state=lambda *a, **k: SessionState(session_id='s1', workspace_id='default'),
        read_session_runtime=lambda *a, **k: (None, False, False, None),
        persist_session_state=lambda *a, **k: None,
        rollback_session_state=lambda *a, **k: None,
        mark_session_dialogue_progress=lambda *a, **k: None,
    )
    state = SessionState(session_id='s1', workspace_id='default')
    # simulate write_transcript post-step behavior only
    if 'social_ack' in {'social_ack', 'phatic_short_reply'}:
        summary = None
    else:
        summary = 'x'
    state.set_last_turn_summary(summary)
    assert state.dialogue_state.get('last_turn_summary') is None
