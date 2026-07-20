import json

from backend.app.core.glossary import ProjectGlossary
from backend.app.core.orchestrator import Orchestrator
from backend.app.core.session_state import SessionState
from backend.app.governance.policy_engine import PolicyEngine
from backend.app.memory.classifier import MemoryClassifier
from backend.app.memory.manager import MemoryManager
from backend.app.memory.retriever import MemoryRetriever
from backend.app.memory.writer import MemoryWriter
from backend.app.observability.redaction import SimplePrivacyClassifier
from backend.app.persona.registry import PersonaRegistry
from backend.app.storage.event_log import EventLog
from backend.app.storage.snapshots import SnapshotStore
from backend.app.storage.transcript_store import TranscriptStore


class FakeOllama:
    def __init__(self):
        self.calls = []

    def chat(self, *, model, messages, options=None):
        self.calls.append({"model": model, "messages": messages, "options": options})
        return {"message": {"content": "好的，我会延续上下文回答。"}}


def test_orchestrator_injects_recent_transcript_and_glossary(tmp_path):
    persona_dir = tmp_path / "data" / "personas"
    voice_dir = tmp_path / "data" / "voices"
    persona_dir.mkdir(parents=True)
    voice_dir.mkdir(parents=True)
    (persona_dir / "companion_main.json").write_text(
        json.dumps(
            {
                "persona_id": "companion_main",
                "display_name": "陪伴角色",
                "system_prompt_base": "你是陪伴角色。",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    classifier = SimplePrivacyClassifier()
    policy_engine = PolicyEngine(policy_version="test")
    event_log = EventLog(log_dir=tmp_path / "data" / "logs", policy_engine=policy_engine, classifier=classifier)
    snapshots = SnapshotStore(snapshot_dir=tmp_path / "data" / "snapshots")
    memory_writer = MemoryWriter(memory_dir=tmp_path / "data" / "memory", policy_engine=policy_engine)
    memory_manager = MemoryManager(memory_writer=memory_writer, classifier=MemoryClassifier())
    memory_retriever = MemoryRetriever(memory_dir=tmp_path / "data" / "memory", policy_engine=policy_engine, classifier=classifier)
    transcript_store = TranscriptStore(transcript_dir=tmp_path / "data" / "transcripts")
    transcript_store.append_turn(
        session_id="s1",
        turn_index=1,
        workspace_id="default",
        persona_id="companion_main",
        persona_display_name="陪伴角色",
        model_alias="fast_persona",
        model_name="qwen3:4b",
        model_tier="fast",
        route_reason="default",
        user_text="我今天有点烦。",
        assistant_text="我在，先慢一点说。",
    )

    ollama = FakeOllama()
    orchestrator = Orchestrator(
        policy_engine=policy_engine,
        classifier=classifier,
        event_log=event_log,
        snapshots=snapshots,
        memory_manager=memory_manager,
        memory_retriever=memory_retriever,
        ollama=ollama,
        default_model="qwen3:4b",
        persona_registry=PersonaRegistry(persona_dir=persona_dir, voice_dir=voice_dir),
        transcript_store=transcript_store,
        glossary=ProjectGlossary.default(),
    )

    result = orchestrator.handle_user_message(
        session_id="s1",
        text="你还记得我刚才说了什么吗？另外 transcript 和 session state 在这里是什么意思？",
        persona_id="companion_main",
        workspace_id="default",
        model="qwen3:4b",
        remember=False,
        auto_candidate=False,
        session_state=SessionState(session_id="s1", workspace_id="default", active_persona_id="companion_main", turn_count=2),
    )

    assert result["recent_transcript_items_used"] == 1
    assert "Transcript" in result["glossary_terms_used"]

    sent_messages = ollama.calls[0]["messages"]
    system_prompt = sent_messages[0]["content"]
    assert "最近会话上下文" in system_prompt
    assert "我今天有点烦" in system_prompt
    assert "项目术语表" in system_prompt
    assert "4B 指前台轻量人格模型层" in system_prompt
