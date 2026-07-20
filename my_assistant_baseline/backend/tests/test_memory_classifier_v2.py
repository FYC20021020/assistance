from backend.app.memory.classifier import MemoryClassifier
from backend.app.schemas.core import MemoryKind, MemoryLayer, MemoryScope


classifier = MemoryClassifier()


def test_classifier_preference():
    result = classifier.classify(
        "以后默认用中文回答，而且解释详细一点。",
        explicit_save=True,
        persona_id="core",
        workspace_id="default",
    )
    assert result.kind == MemoryKind.PREFERENCE
    assert result.scope == MemoryScope.USER_PROFILE
    assert result.layer == MemoryLayer.LONG_TERM


def test_classifier_task_state():
    result = classifier.classify(
        "这周先做 memory classifier，下周再做 compactor。",
        explicit_save=True,
        persona_id="core",
        workspace_id="proj",
    )
    assert result.kind == MemoryKind.TASK_STATE
    assert result.scope == MemoryScope.WORKSPACE
    assert result.layer == MemoryLayer.SHORT_TERM


def test_classifier_feedback_about_latency_is_not_captured_as_preference_candidate():
    classification, decision = classifier.classify_candidate(
        "感觉似乎你回复还是有点慢啊",
        persona_id="companion_main",
        workspace_id="default",
    )
    assert decision.should_capture is False
    assert classification.should_write is False
