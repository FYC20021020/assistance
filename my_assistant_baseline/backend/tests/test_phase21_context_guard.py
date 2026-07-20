from backend.app.control.turn_classifier import TurnClassifier
from backend.app.audio.confirmation import needs_confirmation_for_result, text_anomaly_score
from backend.app.audio.stt_adapter import STTResult


def test_turn_classifier_detects_reply_clarification():
    c = TurnClassifier()
    assert c.infer_response_mode("你刚才怎么说一半不说了") == "reply_clarification"


def test_turn_classifier_detects_user_correction():
    c = TurnClassifier()
    assert c.infer_response_mode("我没有说什么转发的事情吧") == "user_correction"


def test_confirmation_escalates_medium_anomaly_text():
    result = STTResult(text="请不吝点赞,订阅,转发,转发,转发!", engine="x", model_name="y", confidence=0.5647, metadata={"confidence_band": "medium", "needs_confirmation": False})
    assert text_anomaly_score(result.text) >= 2
    assert needs_confirmation_for_result(result) is True


def test_confirmation_respects_low_confidence_even_if_metadata_false():
    result = STTResult(text="再读。", engine="x", model_name="y", confidence=0.3667, metadata={"confidence_band": "low", "needs_confirmation": False})
    assert needs_confirmation_for_result(result) is True
