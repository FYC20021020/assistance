from __future__ import annotations

import asyncio
from collections import deque
import base64
import inspect
import json
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from fastapi import FastAPI, HTTPException, Path as ApiPath, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from pydantic import ValidationError

from backend.app.audio.asr_pipeline import AudioTurnPipeline
from backend.app.audio.confirmation import (
    confirmation_reply_for as _confirmation_reply_for_impl,
    confirmation_reply_from_action as _confirmation_reply_from_action_impl,
    confidence_band_for_result as _asr_confidence_band_impl,
    looks_like_confirmation_resolution as _looks_like_confirmation_resolution_impl,
    needs_confirmation_for_result as _asr_needs_confirmation_impl,
)
from backend.app.audio.stt_adapter import STTAdapter, STTResult
from backend.app.audio.tts_adapter import TTSAdapter
from backend.app.audio.turn_taking import VoiceTurnTakingManager
from backend.app.audio.voice_ingress import VoiceIngressPolicy
from backend.app.bootstrap import bootstrap_dirs
from backend.app.config import (
    APP_NAME,
    APP_VERSION,
    AUDIO_INPUT_DIR,
    AUDIO_OUTPUT_DIR,
    DATA_DIR,
    GLOSSARY_CONFIG_PATH,
    LOG_DIR,
    MEMORY_DIR,
    MODELS_CONFIG_PATH,
    OLLAMA_BASE_URL,
    OLLAMA_KEEP_ALIVE,
    OLLAMA_MODEL,
    PERSONA_DIR,
    SNAPSHOT_DIR,
    TRANSCRIPT_DIR,
    VOICE_CONFIG_PATH,
    VOICE_DIR,
    VOICE_INGRESS_CONFIG_PATH,
)
from backend.app.core.glossary import ProjectGlossary
from backend.app.core.orchestrator import Orchestrator
from backend.app.core.router import AssistantRouter, RoutingDecision
from backend.app.core.session_state import SessionState
from backend.app.governance.policy_engine import PolicyEngine
from backend.app.memory.classifier import MemoryClassifier
from backend.app.memory.cleanup import MemoryCleanup
from backend.app.memory.compactor import MemoryCompactor
from backend.app.memory.manager import MemoryManager
from backend.app.memory.retriever import MemoryRetriever
from backend.app.memory.writer import MemoryWriter
from backend.app.models.ollama_adapter import OllamaAdapter
from backend.app.models.router import ModelRouter
from backend.app.observability.redaction import SimplePrivacyClassifier
from backend.app.persona.registry import PersonaRegistry
from backend.app.schemas.chat import (
    AudioWsChunkAckEvent,
    AudioWsChunkPayload,
    AudioWsCommitPayload,
    AudioWsStartPayload,
    AudioWsStateEvent,
    AudioWsSttFinalEvent,
    ChatRequest,
    ChatResponse,
    SpeechStyle,
    ChatWsBeginTurnPayload,
    ChatWsControlPayload,
    ChatWsFinalEvent,
    ChatWsRouteEvent,
    ChatWsStartTurnPayload,
    ChatWsStateEvent,
    ChatWsTextInputPayload,
    ChatWsTtsChunkEvent,
    ChatWsTtsEndEvent,
    ChatWsTtsStartEvent,
    ChatWsTurnReadyEvent,
    HealthResponse,
)
from backend.app.schemas.core import SnapshotRecord
from backend.app.schemas.system import (
    CandidateListResponse,
    CandidateRecordResponse,
    CandidateReviewRequest,
    CandidateReviewResponse,
    DoctorResponse,
    MaintenanceRequest,
    MaintenanceResponse,
    MemoryStatusResponse,
    PersonaDetailResponse,
    PersonaListResponse,
    PersonaSummary,
    SessionResetResponse,
    SessionStateResponse,
    StatusResponse,
    TranscriptDeleteResponse,
    TranscriptListResponse,
    TranscriptRecordResponse,
)
from backend.app.runtime.turn_runner import TurnRunner
from backend.app.schemas.voice import VoiceChatRequest, VoiceChatResponse, VoiceTranscribeRequest, VoiceTranscribeResponse
from backend.app.storage.event_log import EventLog
from backend.app.storage.snapshots import SnapshotStore
from backend.app.storage.transcript_store import TranscriptStore
from backend.app.utils.system_checks import (
    check_dir_writable,
    check_jsonl_parseable,
    check_ollama_available,
    count_jsonl_records,
    get_latest_session_snapshot_info,
    read_last_jsonl_record,
)

bootstrap_dirs()

classifier = SimplePrivacyClassifier()
policy_engine = PolicyEngine(policy_version="v3.0")
event_log = EventLog(log_dir=LOG_DIR, policy_engine=policy_engine, classifier=classifier)
snapshots = SnapshotStore(snapshot_dir=SNAPSHOT_DIR)
transcripts = TranscriptStore(transcript_dir=TRANSCRIPT_DIR)
memory_writer = MemoryWriter(memory_dir=MEMORY_DIR, policy_engine=policy_engine)
memory_classifier = MemoryClassifier()
memory_compactor = MemoryCompactor(memory_dir=MEMORY_DIR)
memory_manager = MemoryManager(memory_writer=memory_writer, classifier=memory_classifier, compactor=memory_compactor)
memory_cleanup = MemoryCleanup(memory_dir=MEMORY_DIR)
memory_retriever = MemoryRetriever(memory_dir=MEMORY_DIR, policy_engine=policy_engine, classifier=classifier)
persona_registry = PersonaRegistry(persona_dir=PERSONA_DIR, voice_dir=VOICE_DIR)
model_router = ModelRouter.from_yaml(MODELS_CONFIG_PATH)
glossary = ProjectGlossary.from_yaml(GLOSSARY_CONFIG_PATH)
assistant_router = AssistantRouter(persona_registry=persona_registry, model_router=model_router)
ollama = OllamaAdapter(base_url=OLLAMA_BASE_URL, timeout=120, keep_alive=OLLAMA_KEEP_ALIVE)
stt = STTAdapter.from_yaml(VOICE_CONFIG_PATH)
tts = TTSAdapter.from_yaml(VOICE_CONFIG_PATH)
voice_ingress = VoiceIngressPolicy.from_yaml(VOICE_INGRESS_CONFIG_PATH)

orchestrator = Orchestrator(
    policy_engine=policy_engine,
    classifier=classifier,
    event_log=event_log,
    snapshots=snapshots,
    memory_manager=memory_manager,
    memory_retriever=memory_retriever,
    ollama=ollama,
    default_model=OLLAMA_MODEL,
    persona_registry=persona_registry,
    transcript_store=transcripts,
    glossary=glossary,
)

OPENAPI_TAGS = [
    {"name": "system", "description": "服务健康、运行诊断与总体状态。"},
    {"name": "memory", "description": "记忆状态、candidate memory 列表与人工审核。"},
    {"name": "personas", "description": "人格配置与 voice profile 元数据。"},
    {"name": "sessions", "description": "会话运行状态查看与重置。"},
    {"name": "transcripts", "description": "会话 transcript 查询与清理。"},
    {"name": "maintenance", "description": "记忆清理与压缩维护任务。"},
    {"name": "chat", "description": "文本对话与文本流式输出入口。"},
    {"name": "voice", "description": "语音转写与语音对话桥接入口。"},
]

app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description=(
        "面向本地私人助手的最小可运行后端。当前版本包含：文本/语音入口、"
        "人格与模型路由、session runtime state、transcript 落盘、"
        "memory governance、维护接口、文本 SSE 流式输出，以及 WebSocket 文本实时总线。"
    ),
    openapi_tags=OPENAPI_TAGS,
)
_session_states: dict[str, SessionState] = {}


turn_runner = TurnRunner(
    assistant_router=assistant_router,
    orchestrator=orchestrator,
    transcripts=transcripts,
    load_session_state=lambda session_id, workspace_id, persona_id, resume_session=True, reset_session=False: _load_session_state(
        session_id,
        workspace_id,
        persona_id,
        resume_session=resume_session,
        reset_session=reset_session,
    ),
    read_session_runtime=lambda session_id: _read_session_runtime(session_id),
    persist_session_state=lambda state: _persist_session_state(state),
    rollback_session_state=lambda *, session_id, previous_state, remove_on_rollback: _rollback_session_state(
        session_id=session_id,
        previous_state=previous_state,
        remove_on_rollback=remove_on_rollback,
    ),
    mark_session_dialogue_progress=lambda state, input_mode='text': _mark_session_dialogue_progress(state, input_mode=input_mode),
)

voice_turn_taking = VoiceTurnTakingManager(
    load_session_state=lambda session_id, workspace_id, persona_id, resume_session=True, reset_session=False: _load_session_state(
        session_id,
        workspace_id,
        persona_id,
        resume_session=resume_session,
        reset_session=reset_session,
    ),
    persist_session_state=lambda state: _persist_session_state(state),
)
voice_pipeline = AudioTurnPipeline(
    stt_adapter=stt,
    voice_ingress=voice_ingress,
    turn_taking=voice_turn_taking,
    session_is_active=lambda session_id: _session_is_voice_active(session_id),
)


def _sync_voice_pipeline_dependencies() -> None:
    voice_pipeline.stt = stt
    voice_pipeline.voice_ingress = voice_ingress


@dataclass
class AudioIngressBuffer:
    session_id: str
    audio_format: str = "wav"
    mime_type: str | None = None
    sample_rate: int | None = None
    channels: int | None = None
    chunk_count: int = 0
    bytes_received: int = 0
    chunks: list[bytes] = field(default_factory=list)

    def append_chunk(self, data: bytes) -> None:
        self.chunks.append(data)
        self.chunk_count += 1
        self.bytes_received += len(data)

    def merged_bytes(self) -> bytes:
        return b"".join(self.chunks)


@dataclass
class PendingWsTurnConfig:
    session_id: str
    persona_id: str = "core"
    workspace_id: str = "default"
    model: str | None = None
    remember: bool = False
    auto_candidate: bool = True
    enable_transcript: bool = True
    prefer_low_latency: bool = True
    tts_enabled: bool = False
    voice_profile_id: str | None = None
    reset_session: bool = False
    resume_session: bool = True
    agent_preference: str | None = None
    audio_input_ref: str | None = None

    def as_partial_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "persona_id": self.persona_id,
            "workspace_id": self.workspace_id,
            "model": self.model,
            "remember": self.remember,
            "auto_candidate": self.auto_candidate,
            "enable_transcript": self.enable_transcript,
            "prefer_low_latency": self.prefer_low_latency,
            "tts_enabled": self.tts_enabled,
            "voice_profile_id": self.voice_profile_id,
            "reset_session": self.reset_session,
            "resume_session": self.resume_session,
            "agent_preference": self.agent_preference,
            "audio_input_ref": self.audio_input_ref,
        }


def _snapshot_path_for_session(session_id: str) -> Path:
    return snapshots.snapshot_dir / "session_runtime" / f"{session_id}.json"


def _delete_session_snapshot(session_id: str) -> bool:
    path = _snapshot_path_for_session(session_id)
    if not path.exists():
        return False
    path.unlink()
    return True


def _reset_session_runtime(session_id: str) -> tuple[bool, bool]:
    cleared_in_memory = _session_states.pop(session_id, None) is not None
    cleared_snapshot = _delete_session_snapshot(session_id)
    return cleared_in_memory, cleared_snapshot


def _read_session_runtime(session_id: str) -> tuple[str, bool, bool, SessionState | None]:
    in_memory = _session_states.get(session_id)
    exists_in_memory = in_memory is not None
    snap = snapshots.load(scope="session_runtime", key=session_id)
    loaded = SessionState.from_snapshot_state(snap.state if snap else None)
    exists_in_snapshot = loaded is not None
    if exists_in_memory:
        return "in_memory", True, exists_in_snapshot, in_memory
    if exists_in_snapshot:
        return "snapshot", False, True, loaded
    return "absent", False, False, None


def _load_session_state(
    session_id: str,
    workspace_id: str,
    persona_id: str,
    *,
    resume_session: bool = True,
    reset_session: bool = False,
) -> SessionState:
    if reset_session:
        _reset_session_runtime(session_id)

    existing = _session_states.get(session_id)
    if existing is not None:
        return existing

    if resume_session:
        snap = snapshots.load(scope="session_runtime", key=session_id)
        loaded = SessionState.from_snapshot_state(snap.state if snap else None)
        if loaded is not None:
            _session_states[session_id] = loaded
            return loaded

    state = SessionState(session_id=session_id, workspace_id=workspace_id, active_persona_id=persona_id)
    _session_states[session_id] = state
    return state


def _persist_session_state(state: SessionState) -> None:
    snapshots.save(
        SnapshotRecord(
            scope="session_runtime",
            key=state.session_id,
            state=state.to_snapshot_state(),
        )
    )
    _session_states[state.session_id] = state


def _mark_session_dialogue_progress(state: SessionState, *, input_mode: str) -> None:
    now_ts = time.time()
    state.metadata["last_dialogue_ts"] = now_ts
    if input_mode in {"audio", "voice"}:
        state.metadata["voice_gate_open_until_ts"] = now_ts + 90
    state.metadata.pop("pending_voice_context_items", None)


def _session_is_voice_active(session_id: str) -> bool:
    _, _, _, state = _read_session_runtime(session_id)
    if state is None:
        return False
    now_ts = time.time()
    open_until = float(state.metadata.get("voice_gate_open_until_ts") or 0.0)
    if open_until > now_ts:
        return True
    last_dialogue_ts = float(state.metadata.get("last_dialogue_ts") or 0.0)
    return last_dialogue_ts > 0 and (now_ts - last_dialogue_ts) <= 75


def _remember_pending_voice_context(
    *,
    session_id: str,
    workspace_id: str,
    persona_id: str,
    text: str,
    gate_reason: str,
    audio_input_ref: str | None,
    resume_session: bool,
) -> None:
    normalized = " ".join((text or "").split()).strip()
    if not normalized:
        return
    state = _load_session_state(
        session_id,
        workspace_id,
        persona_id,
        resume_session=resume_session,
        reset_session=False,
    )
    items = list(state.metadata.get("pending_voice_context_items") or [])
    items.append(
        {
            "text": normalized[:160],
            "gate_reason": gate_reason,
            "audio_input_ref": audio_input_ref,
            "created_at": int(time.time()),
        }
    )
    state.metadata["pending_voice_context_items"] = items[-2:]
    state.metadata["last_voice_gate_reason"] = gate_reason
    if audio_input_ref:
        state.bind_audio_input(audio_input_ref)
    _persist_session_state(state)


def _rollback_session_state(
    *,
    session_id: str,
    previous_state: SessionState | None,
    remove_on_rollback: bool,
) -> None:
    if remove_on_rollback or previous_state is None:
        _session_states.pop(session_id, None)
        return
    _session_states[session_id] = previous_state


def _prepare_routed_turn(
    *,
    user_text: str,
    session_id: str,
    persona_id: str,
    workspace_id: str,
    requested_model: str | None,
    enable_transcript: bool,
    prefer_low_latency: bool,
    reset_session: bool,
    resume_session: bool,
    streaming_enabled: bool,
    input_mode: str = "text",
    audio_input_ref: str | None = None,
) -> tuple[SessionState, RoutingDecision, SessionState | None, bool]:
    return turn_runner.prepare_routed_turn(
        user_text=user_text,
        session_id=session_id,
        persona_id=persona_id,
        workspace_id=workspace_id,
        requested_model=requested_model,
        enable_transcript=enable_transcript,
        prefer_low_latency=prefer_low_latency,
        reset_session=reset_session,
        resume_session=resume_session,
        streaming_enabled=streaming_enabled,
        input_mode=input_mode,
        audio_input_ref=audio_input_ref,
    )


def _write_transcript_for_turn(
    *,
    state: SessionState,
    session_id: str,
    workspace_id: str,
    user_text: str,
    reply_text: str,
    routing_decision: RoutingDecision,
    persona_display_name: str | None,
    audio_input_ref: str | None = None,
    audio_output_ref: str | None = None,
    transcript_metadata: dict | None = None,
) -> tuple[bool, str | None]:
    return turn_runner.write_transcript_for_turn(
        state=state,
        session_id=session_id,
        workspace_id=workspace_id,
        user_text=user_text,
        reply_text=reply_text,
        routing_decision=routing_decision,
        persona_display_name=persona_display_name,
        audio_input_ref=audio_input_ref,
        audio_output_ref=audio_output_ref,
        transcript_metadata=transcript_metadata,
    )


def _augment_result_with_route(
    *,
    result: dict,
    routing_decision: RoutingDecision,
    state: SessionState,
    transcript_written: bool,
    transcript_id: str | None,
) -> dict:
    return turn_runner.augment_result_with_route(
        result=result,
        routing_decision=routing_decision,
        state=state,
        transcript_written=transcript_written,
        transcript_id=transcript_id,
    )


def _execute_chat_turn(
    *,
    user_text: str,
    session_id: str,
    persona_id: str,
    workspace_id: str,
    requested_model: str | None,
    remember: bool,
    auto_candidate: bool,
    enable_transcript: bool,
    prefer_low_latency: bool,
    audio_input_ref: str | None = None,
    transcript_metadata: dict | None = None,
    reset_session: bool = False,
    resume_session: bool = True,
) -> dict:
    return turn_runner.execute_chat_turn(
        user_text=user_text,
        session_id=session_id,
        persona_id=persona_id,
        workspace_id=workspace_id,
        requested_model=requested_model,
        remember=remember,
        auto_candidate=auto_candidate,
        enable_transcript=enable_transcript,
        prefer_low_latency=prefer_low_latency,
        audio_input_ref=audio_input_ref,
        transcript_metadata=transcript_metadata,
        reset_session=reset_session,
        resume_session=resume_session
    )


def _sse_event(event_name: str, data: dict) -> str:
    return f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _ws_event(event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {"type": event_type, "payload": payload}


def _normalize_agent_id(agent_preference: str | None) -> str:
    raw = (agent_preference or "").strip().lower()
    if raw in {"", "core", "assistant", "chat", "main"}:
        return "core_assistant"
    if raw in {"work", "task", "workflow", "productivity"}:
        return "work_agent"
    if raw in {"vision", "image", "multimodal", "visual"}:
        return "vision_agent"
    safe = "_".join(part for part in raw.replace("-", " ").split() if part)
    return safe or "core_assistant"


def _resolve_voice_profile_id(persona_id: str, explicit_voice_profile_id: str | None) -> str | None:
    if explicit_voice_profile_id:
        return explicit_voice_profile_id
    try:
        profile = persona_registry.get_profile(persona_id)
    except Exception:
        return None
    if profile.voice_profile is None:
        return None
    return profile.voice_profile.voice_profile_id


def _publish_ws_event(loop: asyncio.AbstractEventLoop, queue: asyncio.Queue[dict[str, Any]], event_type: str, payload: dict[str, Any]) -> None:
    future = asyncio.run_coroutine_threadsafe(queue.put(_ws_event(event_type, payload)), loop)
    future.result()


def _new_audio_turn_id() -> str:
    return uuid.uuid4().hex[:12]


def _audio_turn_is_current(active_audio_turns: dict[str, str] | None, session_id: str, audio_turn_id: str | None) -> bool:
    if active_audio_turns is None or not audio_turn_id:
        return True
    return active_audio_turns.get(session_id) == audio_turn_id


def _publish_ws_event_guarded(
    loop: asyncio.AbstractEventLoop,
    queue: asyncio.Queue[dict[str, Any]],
    event_type: str,
    payload: dict[str, Any],
    *,
    active_audio_turns: dict[str, str] | None = None,
    session_id: str | None = None,
    audio_turn_id: str | None = None,
) -> bool:
    sid = session_id or str(payload.get("session_id") or "")
    if sid and not _audio_turn_is_current(active_audio_turns, sid, audio_turn_id):
        return False
    _publish_ws_event(loop, queue, event_type, payload)
    return True


def _start_slow_notice_worker(
    *,
    loop: asyncio.AbstractEventLoop,
    queue: asyncio.Queue[dict[str, Any]],
    session_id: str,
    audio_format: str | None,
    bytes_received: int,
    phase: str,
    notices: list[tuple[float, str]],
    active_audio_turns: dict[str, str] | None = None,
    audio_turn_id: str | None = None,
) -> threading.Event:
    stop_event = threading.Event()

    def _worker() -> None:
        started = time.perf_counter()
        for delay_sec, detail in notices:
            remaining = max(0.0, delay_sec - (time.perf_counter() - started))
            if stop_event.wait(remaining):
                return
            if not _audio_turn_is_current(active_audio_turns, session_id, audio_turn_id):
                return
            _publish_ws_event(
                loop,
                queue,
                "audio_state",
                AudioWsStateEvent(
                    session_id=session_id,
                    phase=phase,
                    bytes_received=bytes_received,
                    audio_format=audio_format,
                    detail=detail,
                ).model_dump(mode="json"),
            )

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    return stop_event


def _looks_like_confirmation_resolution(text: str) -> str | None:
    return _looks_like_confirmation_resolution_impl(text)


def _confirmation_reply_from_action(action: str) -> str:
    return _confirmation_reply_from_action_impl(action)


def _elapsed_ms(start: float, end: float | None = None) -> int:
    end_value = time.perf_counter() if end is None else end
    return max(0, int((end_value - start) * 1000))


def _build_timing_payload(**values: int | None) -> dict[str, int]:
    return {key: int(value) for key, value in values.items() if value is not None}


def _llm_options_for_turn(*, model_name: str, prefer_low_latency: bool, input_mode: str = "text") -> dict[str, Any] | None:
    lowered = (model_name or "").lower()
    mode = (input_mode or "text").strip().lower()
    is_voice_like = mode in {"voice", "audio"}
    if not prefer_low_latency:
        return None
    options: dict[str, Any] = {
        "temperature": 0.65,
        "top_p": 0.88,
    }
    if "4b" in lowered:
        options.update({
            "num_predict": 96 if is_voice_like else 128,
            "num_ctx": 2048,
        })
    elif is_voice_like:
        options.update({"num_predict": 128})
    return options


def _audio_extension(audio_format: str | None) -> str:
    raw = (audio_format or "wav").strip().lower()
    safe = "".join(ch for ch in raw if ch.isalnum())
    return safe or "wav"


def _audio_path_for_ws(session_id: str, chunk_count: int, audio_format: str | None) -> Path:
    ext = _audio_extension(audio_format)
    target_dir = AUDIO_INPUT_DIR / "ws" / session_id
    target_dir.mkdir(parents=True, exist_ok=True)
    return target_dir / f"turn_{chunk_count:04d}.{ext}"


def _persist_audio_buffer(buffer: AudioIngressBuffer) -> Path:
    path = _audio_path_for_ws(buffer.session_id, buffer.chunk_count, buffer.audio_format)
    path.write_bytes(buffer.merged_bytes())
    return path


def _audio_output_url_from_ref(audio_output_ref: str | None) -> str | None:
    if not audio_output_ref:
        return None
    try:
        ref_path = Path(audio_output_ref).resolve()
        base = AUDIO_OUTPUT_DIR.resolve()
        rel = ref_path.relative_to(base)
    except Exception:
        return None
    return "/media/audio/" + "/".join(rel.parts)


def _should_suppress_stream_delta_preview(text: str) -> bool:
    normalized = " ".join((text or "").split()).strip().lower()
    if not normalized:
        return False
    bad_prefixes = (
        "首先，",
        "首先,",
        "首先，用户说",
        "首先,用户说",
        "用户说",
        "这个请求很简单",
        "根据角色设定",
        "我需要先",
        "作为前台",
        "回顾角色设定",
    )
    return normalized.startswith(bad_prefixes)


def _should_suppress_stream_for_route(*, persona_id: str | None, response_mode: str | None, persona_scope: str | None) -> bool:
    mode = str(response_mode or '').strip().lower()
    pid = str(persona_id or '').strip().lower()
    scope = str(persona_scope or '').strip().lower()
    if scope == 'task_wrap_only':
        return True
    if pid == 'companion_main' and mode in {'chat', 'social_ack', 'phatic_short_reply', 'social_boundary_feedback'}:
        return True
    return False


def _should_use_raw_stream_reply(*, raw_reply: str, finalized_reply: str, persona_id: str | None, response_mode: str | None, persona_scope: str | None) -> bool:
    raw = (raw_reply or '').strip()
    final = (finalized_reply or '').strip()
    if not raw or not final or raw == final:
        return False
    if not _should_suppress_stream_for_route(persona_id=persona_id, response_mode=response_mode, persona_scope=persona_scope):
        return False
    # Only correct the obvious truncation case: raw stream already emitted a longer reply and
    # finalize/render shrank it to a prefix-like shorter answer.
    if len(final) >= len(raw):
        return False
    if raw.startswith(final):
        return True
    if len(final) >= 8 and raw[: len(final)].rstrip('。！？…,.!~～') == final.rstrip('。！？…,.!~～'):
        return True
    return False


def _publish_tts_events(
    *,
    loop: asyncio.AbstractEventLoop,
    queue: asyncio.Queue[dict[str, Any]],
    session_id: str,
    text: str,
    turn_index: int,
    persona_id: str,
    voice_profile_id: str | None,
    speech_style: dict[str, Any] | None = None,
    cancel_event: threading.Event | None = None,
    active_audio_turns: dict[str, str] | None = None,
    audio_turn_id: str | None = None,
) -> tuple[str | None, dict[str, Any] | None]:
    if cancel_event is not None and cancel_event.is_set():
        return None, None
    resolved_voice = _resolve_voice_profile_id(persona_id, voice_profile_id)
    synth_kwargs = {
        "audio_output_dir": AUDIO_OUTPUT_DIR / "ws" / session_id,
        "session_id": session_id,
        "turn_index": turn_index,
        "voice_profile_id": resolved_voice,
    }
    try:
        signature = inspect.signature(tts.synthesize)
        if "speech_style" in signature.parameters:
            synth_kwargs["speech_style"] = speech_style
    except (TypeError, ValueError):
        synth_kwargs["speech_style"] = speech_style
    try:
        tts_result = tts.synthesize(text, **synth_kwargs)
    except TypeError as exc:
        if "speech_style" in synth_kwargs and "speech_style" in str(exc):
            synth_kwargs.pop("speech_style", None)
            tts_result = tts.synthesize(text, **synth_kwargs)
        else:
            raise
    audio_bytes = tts_result.audio_bytes
    if not audio_bytes:
        return None, None
    if cancel_event is not None and cancel_event.is_set():
        return None, None
    if not _audio_turn_is_current(active_audio_turns, session_id, audio_turn_id):
        return None, None
    audio_output_url = _audio_output_url_from_ref(tts_result.audio_ref)
    chunks = tts.chunk_audio(audio_bytes, chunk_bytes=tts.config.chunk_bytes)
    _publish_ws_event_guarded(
        loop,
        queue,
        "tts_start",
        ChatWsTtsStartEvent(
            session_id=session_id,
            audio_output_ref=tts_result.audio_ref,
            audio_output_url=audio_output_url,
            engine=tts_result.engine,
            mime_type=tts_result.mime_type,
            voice_profile_id=tts_result.voice_profile_id,
            chunk_count=len(chunks),
            total_bytes=len(audio_bytes),
        ).model_dump(mode="json"),
        active_audio_turns=active_audio_turns,
        session_id=session_id,
        audio_turn_id=audio_turn_id,
    )
    for idx, chunk in enumerate(chunks, start=1):
        if cancel_event is not None and cancel_event.is_set():
            break
        if not _audio_turn_is_current(active_audio_turns, session_id, audio_turn_id):
            break
        _publish_ws_event_guarded(
            loop,
            queue,
            "tts_chunk",
            ChatWsTtsChunkEvent(
                session_id=session_id,
                audio_output_ref=tts_result.audio_ref,
                audio_output_url=audio_output_url,
                chunk_index=idx,
                audio_b64=base64.b64encode(chunk).decode("ascii"),
                mime_type=tts_result.mime_type,
                is_last=idx == len(chunks),
            ).model_dump(mode="json"),
            active_audio_turns=active_audio_turns,
            session_id=session_id,
            audio_turn_id=audio_turn_id,
        )
    if cancel_event is None or not cancel_event.is_set():
        _publish_ws_event_guarded(
            loop,
            queue,
            "tts_end",
            ChatWsTtsEndEvent(
                session_id=session_id,
                audio_output_ref=tts_result.audio_ref,
                audio_output_url=audio_output_url,
                engine=tts_result.engine,
                mime_type=tts_result.mime_type,
                voice_profile_id=tts_result.voice_profile_id,
                chunk_count=len(chunks),
                total_bytes=len(audio_bytes),
                duration_ms=tts_result.duration_ms,
            ).model_dump(mode="json"),
            active_audio_turns=active_audio_turns,
            session_id=session_id,
            audio_turn_id=audio_turn_id,
        )
    return tts_result.audio_ref, {
        "audio_output_url": audio_output_url,
        "engine": tts_result.engine,
        "mime_type": tts_result.mime_type,
        "voice_profile_id": tts_result.voice_profile_id,
        "chunk_count": len(chunks),
        "duration_ms": tts_result.duration_ms,
        "speech_style": speech_style,
    }


def _asr_confidence_band(result: STTResult) -> str:
    return _asr_confidence_band_impl(
        result,
        low_threshold=stt.config.low_confidence_threshold,
        medium_threshold=stt.config.medium_confidence_threshold,
    )


def _asr_needs_confirmation(result: STTResult) -> bool:
    return _asr_needs_confirmation_impl(
        result,
        low_threshold=stt.config.low_confidence_threshold,
        medium_threshold=stt.config.medium_confidence_threshold,
    )


def _remember_asr_status(
    session_id: str,
    *,
    text: str,
    normalized_text: str | None = None,
    reliable: bool,
    needs_confirmation: bool,
    confidence: float | None = None,
    confidence_band: str | None = None,
    audio_turn_id: str | None = None,
) -> None:
    state = _session_states.get(session_id)
    if state is None:
        state = SessionState(session_id=session_id)
        _session_states[session_id] = state
    state.record_input_observation(
        input_mode='voice',
        raw_text=text,
        normalized_text=normalized_text,
        reliable=reliable,
        needs_confirmation=needs_confirmation,
        confidence=confidence,
        confidence_band=confidence_band,
    )
    if audio_turn_id:
        state.start_audio_turn(audio_turn_id)
    _persist_session_state(state)


def _confirmation_reply_for(text: str, *, confidence_band: str, confirmation_mode: str = "hard_confirm") -> str:
    return _confirmation_reply_for_impl(text, confidence_band=confidence_band, confirmation_mode=confirmation_mode)


def _run_ws_audio_commit_sync(
    *,
    loop: asyncio.AbstractEventLoop,
    queue: asyncio.Queue[dict[str, Any]],
    req: AudioWsCommitPayload,
    audio_buffer: AudioIngressBuffer,
    cancel_event: threading.Event | None = None,
) -> None:
    commit_started_at = time.perf_counter()
    slow_notice_stop = _start_slow_notice_worker(
        loop=loop,
        queue=queue,
        session_id=req.session_id,
        audio_format=audio_buffer.audio_format,
        bytes_received=audio_buffer.bytes_received,
        phase="transcribing",
        notices=[
            (1.2, "这句比平时慢一点，我还在识别。"),
            (2.8, "我还在处理这句。你可以等一下，也可以重说。"),
        ],
    )
    try:
        _publish_ws_event(
            loop,
            queue,
            "audio_state",
            AudioWsStateEvent(
                session_id=req.session_id,
                phase="transcribing",
                bytes_received=audio_buffer.bytes_received,
                audio_format=audio_buffer.audio_format,
                detail="正在语音识别",
            ).model_dump(mode="json"),
        )
        audio_path = _persist_audio_buffer(audio_buffer)
        prior_state = _session_states.get(req.session_id)
        prior_pending_confirmation = bool(getattr(prior_state, "last_turn_needs_confirmation", False)) if prior_state is not None else False
        _sync_voice_pipeline_dependencies()
        audio_outcome = voice_pipeline.transcribe_and_classify(
            audio_path=audio_path,
            session_id=req.session_id,
            workspace_id=req.workspace_id,
            persona_id=req.persona_id,
            language=req.language,
            prompt=req.prompt,
            requested_auto_respond=req.auto_respond,
            wake_word_override=req.wake_word,
            owner_phrase_override=req.owner_phrase,
            require_owner_phrase=req.require_owner_phrase,
            interaction_mode=req.interaction_mode,
            resume_session=req.resume_session,
            record_state=True,
            anchor_topic=(prior_state.task_anchor.get('current_topic') if prior_state is not None else None),
        )
        slow_notice_stop.set()
        stt_finished_at = time.perf_counter()
        stt_processing_ms = _elapsed_ms(commit_started_at, stt_finished_at)
        stt_timing = _build_timing_payload(audio_commit_to_stt_final_ms=stt_processing_ms)
        stt_result = audio_outcome.stt_result
        gate_decision = audio_outcome.gate_decision
        confidence_band = audio_outcome.confidence_band
        needs_confirmation = audio_outcome.needs_confirmation
        recognized_text = audio_outcome.normalized_text.strip()
        state = audio_outcome.state_update.session_state if audio_outcome.state_update is not None else _session_states.get(req.session_id)
        _publish_ws_event(
            loop,
            queue,
            "stt_final",
            AudioWsSttFinalEvent(
                session_id=req.session_id,
                text=stt_result.text,
                engine=stt_result.engine,
                model_name=stt_result.model_name,
                confidence=stt_result.confidence,
                confidence_band=confidence_band,
                needs_confirmation=needs_confirmation,
                confirmation_mode=audio_outcome.confirmation_mode,
                repeat_consensus_hit=audio_outcome.repeat_consensus_hit,
                repeat_consensus_count=audio_outcome.repeat_consensus_count,
                soft_confirmation_hint=audio_outcome.soft_confirmation_hint,
                language=stt_result.language,
                duration_ms=stt_result.duration_ms,
                audio_input_ref=audio_outcome.audio_input_ref,
                auto_respond=req.auto_respond,
                auto_respond_effective=gate_decision.should_auto_respond and not needs_confirmation,
                gate_reason=gate_decision.gate_reason,
                normalized_text=recognized_text,
                matched_wake_word=gate_decision.matched_wake_word,
                matched_owner_phrase=gate_decision.matched_owner_phrase,
                processing_ms=stt_processing_ms,
                timing_ms=stt_timing,
            ).model_dump(mode="json"),
        )
        if cancel_event is not None and cancel_event.is_set():
            _publish_ws_event(
                loop,
                queue,
                "audio_state",
                AudioWsStateEvent(
                    session_id=req.session_id,
                    phase="idle",
                    bytes_received=audio_buffer.bytes_received,
                    audio_format=audio_buffer.audio_format,
                    detail="本轮已取消",
                ).model_dump(mode="json"),
            )
            return

        if req.auto_respond and prior_pending_confirmation and recognized_text and not needs_confirmation:
            action = _looks_like_confirmation_resolution(recognized_text)
            if action is not None:
                if state is not None:
                    state.last_turn_needs_confirmation = False
                    state.last_turn_was_low_confidence = False
                    state.input_state["last_turn_needs_confirmation"] = False
                    state.input_state["last_turn_was_low_confidence"] = False
                    _persist_session_state(state)
                _publish_ws_event(
                    loop,
                    queue,
                    "final",
                    ChatWsFinalEvent(
                        status="completed",
                        response=ChatResponse(
                            reply=_confirmation_reply_from_action(action),
                            session_id=req.session_id,
                            persona_id=req.persona_id,
                            workspace_id=req.workspace_id,
                            response_mode="low_confidence_confirm",
                            task_contract=["确认当前语音输入"],
                            user_privacy_level="SHAREABLE",
                            reply_privacy_level="SHAREABLE",
                            memory_items_used=0,
                            persona_display_name=None,
                        ),
                        session_id=req.session_id,
                        turn_index=None,
                        agent_id=_normalize_agent_id(req.agent_preference),
                        transcript_written=False,
                        transcript_id=None,
                        busy=False,
                        cancelling=False,
                        turn_active=False,
                        delta_count=0,
                    ).model_dump(mode="json"),
                )
                _publish_ws_event(
                    loop,
                    queue,
                    "state",
                    ChatWsStateEvent(session_id=req.session_id, busy=False, cancelling=False, turn_active=False, agent_id=_normalize_agent_id(req.agent_preference)).model_dump(mode="json"),
                )
                return

        if req.auto_respond and needs_confirmation:
            confirmation_reply = _confirmation_reply_for(
                recognized_text,
                confidence_band=confidence_band,
                confirmation_mode=audio_outcome.confirmation_mode,
            )
            _publish_ws_event(
                loop,
                queue,
                "audio_state",
                AudioWsStateEvent(
                    session_id=req.session_id,
                    phase="awaiting_confirmation",
                    bytes_received=audio_buffer.bytes_received,
                    audio_format=audio_buffer.audio_format,
                    detail="识别置信度偏低，等待确认" if audio_outcome.confirmation_mode != "soft_confirm" else "识别大致有了，等你轻确认",
                ).model_dump(mode="json"),
            )
            _publish_tts_events(
                loop=loop,
                queue=queue,
                session_id=req.session_id,
                text=confirmation_reply,
                turn_index=(state.turn_count + 1) if state is not None else 1,
                persona_id=req.persona_id,
                voice_profile_id=req.voice_profile_id,
                speech_style=None,
                cancel_event=cancel_event,
            )
            _publish_ws_event(
                loop,
                queue,
                "final",
                ChatWsFinalEvent(
                    status="completed",
                    response=ChatResponse(
                        reply=confirmation_reply,
                        session_id=req.session_id,
                        persona_id=req.persona_id,
                        workspace_id=req.workspace_id,
                        response_mode="low_confidence_confirm",
                        task_contract=["确认当前语音输入"],
                        user_privacy_level="SHAREABLE",
                        reply_privacy_level="SHAREABLE",
                        memory_items_used=0,
                        persona_display_name=None,
                    ),
                    session_id=req.session_id,
                    turn_index=None,
                    agent_id=_normalize_agent_id(req.agent_preference),
                    transcript_written=False,
                    transcript_id=None,
                    busy=False,
                    cancelling=False,
                    turn_active=False,
                    delta_count=0,
                ).model_dump(mode="json"),
            )
            _publish_ws_event(
                loop,
                queue,
                "state",
                ChatWsStateEvent(session_id=req.session_id, busy=False, cancelling=False, turn_active=False, agent_id=_normalize_agent_id(req.agent_preference)).model_dump(mode="json"),
            )
            return
        if req.auto_respond and not gate_decision.should_auto_respond and recognized_text:
            _remember_pending_voice_context(
                session_id=req.session_id,
                workspace_id=req.workspace_id,
                persona_id=req.persona_id,
                text=recognized_text,
                gate_reason=gate_decision.gate_reason,
                audio_input_ref=audio_outcome.audio_input_ref,
                resume_session=req.resume_session,
            )
        if req.auto_respond and gate_decision.should_auto_respond and recognized_text:
            _publish_ws_event(
                loop,
                queue,
                "audio_state",
                AudioWsStateEvent(
                    session_id=req.session_id,
                    phase="preparing_reply",
                    bytes_received=audio_buffer.bytes_received,
                    audio_format=audio_buffer.audio_format,
                    detail="识别完成，准备回复",
                ).model_dump(mode="json"),
            )
            _run_ws_turn_sync(
                loop=loop,
                queue=queue,
                req=ChatWsStartTurnPayload(
                    message=recognized_text,
                    session_id=req.session_id,
                    persona_id=req.persona_id,
                    workspace_id=req.workspace_id,
                    model=req.model,
                    remember=req.remember,
                    auto_candidate=req.auto_candidate,
                    enable_transcript=req.enable_transcript,
                    prefer_low_latency=req.prefer_low_latency,
                    tts_enabled=req.tts_enabled,
                    voice_profile_id=req.voice_profile_id,
                    reset_session=req.reset_session,
                    resume_session=req.resume_session,
                    agent_preference=req.agent_preference,
                    audio_input_ref=audio_outcome.audio_input_ref,
                ),
                cancel_event=cancel_event or threading.Event(),
                cancel_context={"reason": None},
                perf_context={
                    "audio_commit_started_at": commit_started_at,
                    "stt_finished_at": stt_finished_at,
                    "stt_processing_ms": stt_processing_ms,
                },
            )
            return

        if req.auto_respond and gate_decision.should_auto_respond and not recognized_text:
            _publish_ws_event(
                loop,
                queue,
                "error",
                {
                    "session_id": req.session_id,
                    "message": f"STT returned empty text after voice gate normalization (engine={stt_result.engine})",
                    "audio_input_ref": stt_result.audio_ref or str(audio_path),
                    "stt_engine": stt_result.engine,
                    "timing_ms": stt_timing,
                },
            )

        _publish_ws_event(
            loop,
            queue,
            "audio_state",
            AudioWsStateEvent(
                session_id=req.session_id,
                phase="idle",
                bytes_received=audio_buffer.bytes_received,
                audio_format=audio_buffer.audio_format,
                detail="本轮结束",
            ).model_dump(mode="json"),
        )
    except Exception as e:
        slow_notice_stop.set()
        _publish_ws_event(loop, queue, "error", {"message": str(e), "session_id": req.session_id})
        _publish_ws_event(
            loop,
            queue,
            "audio_state",
            AudioWsStateEvent(
                session_id=req.session_id,
                phase="idle",
                bytes_received=audio_buffer.bytes_received,
                audio_format=audio_buffer.audio_format,
                detail="发生错误，回到空闲",
            ).model_dump(mode="json"),
        )
    finally:
        slow_notice_stop.set()


async def _run_ws_audio_commit_task(
    *,
    loop: asyncio.AbstractEventLoop,
    queue: asyncio.Queue[dict[str, Any]],
    req: AudioWsCommitPayload,
    audio_buffer: AudioIngressBuffer,
    cancel_event: threading.Event | None = None,
) -> None:
    await asyncio.to_thread(
        _run_ws_audio_commit_sync,
        loop=loop,
        queue=queue,
        req=req,
        audio_buffer=audio_buffer,
        cancel_event=cancel_event,
    )


def _build_ws_turn_request(
    *,
    pending_turn: PendingWsTurnConfig | None,
    text_input: ChatWsTextInputPayload,
) -> ChatWsStartTurnPayload:
    merged: dict[str, Any] = {}
    if pending_turn is not None and pending_turn.session_id == text_input.session_id:
        merged.update(pending_turn.as_partial_dict())

    merged.update(text_input.model_dump(mode="python", exclude_none=True))
    merged["message"] = text_input.message
    merged["session_id"] = text_input.session_id
    return ChatWsStartTurnPayload.model_validate(merged)


def _run_ws_turn_sync(
    *,
    loop: asyncio.AbstractEventLoop,
    queue: asyncio.Queue[dict[str, Any]],
    req: ChatWsStartTurnPayload,
    cancel_event: threading.Event,
    cancel_context: dict[str, Any] | None = None,
    perf_context: dict[str, Any] | None = None,
) -> None:
    state: SessionState | None = None
    previous_state: SessionState | None = None
    remove_on_rollback = True
    agent_id = _normalize_agent_id(req.agent_preference)
    try:
        state, routing_decision, previous_state, remove_on_rollback = _prepare_routed_turn(
            user_text=req.message,
            session_id=req.session_id,
            persona_id=req.persona_id,
            workspace_id=req.workspace_id,
            requested_model=req.model,
            enable_transcript=req.enable_transcript,
            prefer_low_latency=req.prefer_low_latency,
            reset_session=req.reset_session,
            resume_session=req.resume_session,
            streaming_enabled=True,
            input_mode='voice' if req.audio_input_ref else 'text',
            audio_input_ref=req.audio_input_ref,
        )
        state.active_agent_id = agent_id

        prepared = orchestrator.prepare_turn(
            session_id=req.session_id,
            text=req.message,
            persona_id=routing_decision.resolved_persona_id,
            workspace_id=req.workspace_id,
            model=routing_decision.selected_model_name,
            session_state=state,
            prefer_low_latency=req.prefer_low_latency,
            input_mode="audio" if req.audio_input_ref else "text",
        )
        event_log.append(
            kind="response_ws_started",
            session_id=req.session_id,
            workspace_id=req.workspace_id,
            persona_id=routing_decision.resolved_persona_id,
            payload={
                "agent_id": agent_id,
                "model": routing_decision.selected_model_name,
                "model_alias": routing_decision.selected_model_alias,
                "turn_index": state.turn_count,
                "response_mode": routing_decision.response_mode,
                "task_contract": list(routing_decision.task_contract or []),
            },
        )

        _publish_ws_event(
            loop,
            queue,
            "route",
            ChatWsRouteEvent(
                session_id=req.session_id,
                turn_index=state.turn_count,
                agent_id=agent_id,
                persona_id=routing_decision.resolved_persona_id,
                persona_display_name=routing_decision.resolved_persona_display_name,
                model_alias=routing_decision.selected_model_alias,
                model_name=routing_decision.selected_model_name,
                model_tier=routing_decision.selected_model_tier,
                response_mode=routing_decision.response_mode,
                task_contract=list(routing_decision.task_contract or []),
                reasoning_tier=routing_decision.reasoning_tier,
                grounding_required=routing_decision.grounding_required,
                persona_scope=routing_decision.persona_scope,
                carryover_mode=routing_decision.carryover_mode,
                route_reason=routing_decision.route_reason,
                triggered_by=routing_decision.triggered_by,
                transcript_enabled=state.transcript_enabled,
            ).model_dump(mode="json"),
        )

        reply_slow_notice_stop = None
        if req.audio_input_ref:
            reply_slow_notice_stop = _start_slow_notice_worker(
                loop=loop,
                queue=queue,
                session_id=req.session_id,
                audio_format=None,
                bytes_received=0,
                phase="preparing_reply",
                notices=[
                    (1.5, "这轮比平时慢一点，我还在组织回复。"),
                    (3.2, "我还在处理上一句。你可以等我一下，也可以重说。"),
                ],
            )
        llm_started_at = time.perf_counter()
        audio_commit_started_at = None if perf_context is None else perf_context.get("audio_commit_started_at")
        stt_processing_ms = None if perf_context is None else perf_context.get("stt_processing_ms")
        first_delta_at: float | None = None
        chunks: list[str] = []
        chunk_index = 0
        emitted_chunk_count = 0
        suppress_stream_deltas = False
        stream_decision_made = False
        for chunk in ollama.stream_chat(
            model=prepared.model_name,
            messages=prepared.messages,
            options=_llm_options_for_turn(
                model_name=prepared.model_name,
                prefer_low_latency=req.prefer_low_latency,
                input_mode="audio" if req.audio_input_ref else "text",
            ),
        ):
            if cancel_event.is_set():
                break
            if not chunk:
                continue
            now = time.perf_counter()
            if first_delta_at is None:
                first_delta_at = now
                if reply_slow_notice_stop is not None:
                    reply_slow_notice_stop.set()
                first_delta_timing = _build_timing_payload(
                    llm_first_token_ms=_elapsed_ms(llm_started_at, first_delta_at),
                    audio_commit_to_first_token_ms=_elapsed_ms(audio_commit_started_at, first_delta_at) if audio_commit_started_at is not None else None,
                    stt_ms=stt_processing_ms,
                )
            chunk_index += 1
            chunks.append(chunk)
            if not stream_decision_made:
                suppress_stream_deltas = _should_suppress_stream_delta_preview(chunk)
                stream_decision_made = True
            if suppress_stream_deltas:
                continue
            if cancel_event.is_set():
                break
            emitted_chunk_count += 1
            _publish_ws_event(loop, queue, "delta", {"chunk_index": emitted_chunk_count, "delta": chunk, "session_id": req.session_id})

        if cancel_event.is_set():
            if reply_slow_notice_stop is not None:
                reply_slow_notice_stop.set()
            partial_reply = "".join(chunks).strip()
            cancel_reason = (cancel_context or {}).get("reason")
            _rollback_session_state(session_id=req.session_id, previous_state=previous_state, remove_on_rollback=remove_on_rollback)
            event_log.append(
                kind="response_ws_cancelled",
                session_id=req.session_id,
                workspace_id=req.workspace_id,
                persona_id=routing_decision.resolved_persona_id,
                payload={
                    "agent_id": agent_id,
                    "chunk_count": emitted_chunk_count,
                    "partial_reply_chars": len(partial_reply),
                    "cancel_reason": cancel_reason,
                },
            )
            _publish_ws_event(
                loop,
                queue,
                "final",
                ChatWsFinalEvent(
                    status="cancelled",
                    session_id=req.session_id,
                    turn_index=state.turn_count,
                    agent_id=agent_id,
                    partial_reply=partial_reply or None,
                    transcript_written=False,
                    transcript_id=None,
                    busy=False,
                    cancelling=False,
                    turn_active=False,
                    delta_count=emitted_chunk_count,
                    cancel_reason=cancel_reason,
                ).model_dump(mode="json"),
            )
            _publish_ws_event(
                loop,
                queue,
                "state",
                ChatWsStateEvent(session_id=req.session_id, busy=False, cancelling=False, turn_active=False, agent_id=agent_id).model_dump(mode="json"),
            )
            return

        if reply_slow_notice_stop is not None:
            reply_slow_notice_stop.set()
        llm_finished_at = time.perf_counter()
        timing_ms = _build_timing_payload(
            stt_ms=stt_processing_ms,
            llm_first_token_ms=_elapsed_ms(llm_started_at, first_delta_at) if first_delta_at is not None else None,
            llm_decode_ms=_elapsed_ms(first_delta_at, llm_finished_at) if first_delta_at is not None else None,
            llm_total_ms=_elapsed_ms(llm_started_at, llm_finished_at),
            end_to_end_ms=_elapsed_ms(audio_commit_started_at, llm_finished_at) if audio_commit_started_at is not None else None,
        )
        final_reply = "".join(chunks).strip() or "[empty_llm_output]"
        result = orchestrator.finalize_turn(
            prepared=prepared,
            reply_text=final_reply,
            remember=req.remember,
            auto_candidate=req.auto_candidate,
        )
        if _should_use_raw_stream_reply(
            raw_reply=final_reply,
            finalized_reply=str(result.get('reply', '')),
            persona_id=routing_decision.resolved_persona_id,
            response_mode=routing_decision.response_mode,
            persona_scope=routing_decision.persona_scope,
        ):
            result['reply'] = final_reply
        audio_output_ref = None
        tts_metadata: dict[str, Any] | None = None
        if req.tts_enabled:
            audio_output_ref, tts_metadata = _publish_tts_events(
                loop=loop,
                queue=queue,
                session_id=req.session_id,
                text=result.get("reply", ""),
                turn_index=state.turn_count,
                persona_id=routing_decision.resolved_persona_id,
                voice_profile_id=req.voice_profile_id,
                speech_style=result.get("speech_style"),
                cancel_event=cancel_event,
            )
        transcript_written, transcript_id = _write_transcript_for_turn(
            state=state,
            session_id=req.session_id,
            workspace_id=req.workspace_id,
            user_text=req.message,
            reply_text=result.get("reply", ""),
            routing_decision=routing_decision,
            persona_display_name=result.get("persona_display_name"),
            audio_input_ref=req.audio_input_ref,
            audio_output_ref=audio_output_ref,
            transcript_metadata={
                "streaming": True,
                "transport": "websocket",
                "chunk_count": emitted_chunk_count,
                "agent_id": agent_id,
                "input_mode": "audio" if req.audio_input_ref else "text",
                "tts_enabled": req.tts_enabled,
                "tts": tts_metadata,
                "timing_ms": timing_ms,
                "speech_style": result.get("speech_style"),
            },
        )
        _persist_session_state(state)
        event_log.append(
            kind="response_ws_completed",
            session_id=req.session_id,
            workspace_id=req.workspace_id,
            persona_id=routing_decision.resolved_persona_id,
            payload={
                "agent_id": agent_id,
                "chunk_count": emitted_chunk_count,
                "reply_chars": len(result.get("reply", "")),
                "timing_ms": timing_ms,
            },
        )
        final_payload = _augment_result_with_route(
            result=result,
            routing_decision=routing_decision,
            state=state,
            transcript_written=transcript_written,
            transcript_id=transcript_id,
        )
        final_payload["audio_output_ref"] = audio_output_ref
        final_payload["audio_output_url"] = _audio_output_url_from_ref(audio_output_ref)
        if req.voice_profile_id:
            final_payload["voice_profile_id"] = req.voice_profile_id
        if isinstance(final_payload.get("speech_style"), dict):
            final_payload["speech_style"] = SpeechStyle(**final_payload["speech_style"])
        _publish_ws_event(
            loop,
            queue,
            "final",
            ChatWsFinalEvent(
                status="completed",
                response=ChatResponse(**final_payload),
                session_id=req.session_id,
                turn_index=state.turn_count,
                agent_id=agent_id,
                transcript_written=transcript_written,
                transcript_id=transcript_id,
                busy=False,
                cancelling=False,
                turn_active=False,
                delta_count=emitted_chunk_count,
                timing_ms=timing_ms,
            ).model_dump(mode="json"),
        )
        _publish_ws_event(
            loop,
            queue,
            "state",
            ChatWsStateEvent(session_id=req.session_id, busy=False, cancelling=False, turn_active=False, agent_id=agent_id).model_dump(mode="json"),
        )
    except Exception as e:
        if 'reply_slow_notice_stop' in locals() and reply_slow_notice_stop is not None:
            reply_slow_notice_stop.set()
        if state is not None:
            _rollback_session_state(session_id=req.session_id, previous_state=previous_state, remove_on_rollback=remove_on_rollback)
        event_log.append(
            kind="response_ws_failed",
            session_id=req.session_id,
            workspace_id=req.workspace_id,
            persona_id=req.persona_id,
            payload={"agent_id": agent_id, "error": str(e)},
        )
        _publish_ws_event(loop, queue, "error", {"message": str(e), "session_id": req.session_id, "agent_id": agent_id})
        _publish_ws_event(
            loop,
            queue,
            "state",
            ChatWsStateEvent(session_id=req.session_id, busy=False, cancelling=False, turn_active=False, agent_id=agent_id).model_dump(mode="json"),
        )


async def _run_ws_turn_task(
    *,
    loop: asyncio.AbstractEventLoop,
    queue: asyncio.Queue[dict[str, Any]],
    req: ChatWsStartTurnPayload,
    cancel_event: threading.Event,
    cancel_context: dict[str, Any] | None = None,
    perf_context: dict[str, Any] | None = None,
) -> None:
    await asyncio.to_thread(
        _run_ws_turn_sync,
        loop=loop,
        queue=queue,
        req=req,
        cancel_event=cancel_event,
        cancel_context=cancel_context,
        perf_context=perf_context,
    )


@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["system"],
    summary="服务健康检查",
    description="返回服务版本、Ollama 地址与默认模型，不触发昂贵诊断。",
)
def health() -> HealthResponse:
    return HealthResponse(app=APP_NAME, version=APP_VERSION, status="ok", ollama_base_url=OLLAMA_BASE_URL, default_model=OLLAMA_MODEL)


@app.get(
    "/doctor",
    response_model=DoctorResponse,
    tags=["system"],
    summary="运行诊断",
    description="检查 Ollama、runtime data、日志、snapshot、transcript、STT / TTS / voice ingress 配置状态。",
)
def doctor() -> DoctorResponse:
    ollama_ok, ollama_detail = check_ollama_available(OLLAMA_BASE_URL)
    runtime_data_ok, runtime_data_detail = check_dir_writable(DATA_DIR)
    logs_ok, logs_detail = check_dir_writable(LOG_DIR)
    memory_ok, memory_detail = check_dir_writable(MEMORY_DIR)
    snapshots_ok, snapshots_detail = check_dir_writable(SNAPSHOT_DIR)
    transcripts_ok, transcripts_detail = check_dir_writable(TRANSCRIPT_DIR)
    event_log_ok, event_log_detail = check_jsonl_parseable(event_log.path)
    memory_store_ok, memory_store_detail = check_jsonl_parseable(memory_writer.path)
    transcript_store_ok, transcript_store_detail = check_jsonl_parseable(transcripts.path)
    stt_status = stt.runtime_status()
    tts_status = tts.runtime_status()
    voice_ingress_status = voice_ingress.runtime_status()
    voice_config_exists = VOICE_CONFIG_PATH.exists()
    voice_ingress_config_exists = VOICE_INGRESS_CONFIG_PATH.exists()
    stt_effective_available = bool(stt_status.get("engine_ready"))
    stt_realtime_ready = bool(stt_status.get("realtime_ready"))
    tts_engine = str(tts_status.get("effective_engine"))
    tts_effective_available = bool(tts_status.get("effective_engine_available", tts_engine in {"pyttsx3", "tone_stub", "none"}))
    tts_configured_ready = bool(tts_status.get("configured_engine_available", tts_effective_available))
    checks = {
        "ollama_reachable": ollama_ok,
        "runtime_data_dir_writable": runtime_data_ok,
        "logs_dir_writable": logs_ok,
        "memory_dir_writable": memory_ok,
        "snapshots_dir_writable": snapshots_ok,
        "transcripts_dir_writable": transcripts_ok,
        "event_log_parseable": event_log_ok,
        "memory_store_parseable": memory_store_ok,
        "transcript_store_parseable": transcript_store_ok,
        "stt_config_exists": voice_config_exists,
        "voice_ingress_config_exists": voice_ingress_config_exists,
        "stt_effective_engine_available": stt_effective_available,
        "stt_realtime_ready": stt_realtime_ready,
        "tts_effective_engine_available": tts_effective_available,
        "tts_configured_engine_ready": tts_configured_ready,
    }
    details = {
        "runtime_data_dir": runtime_data_detail,
        "ollama": ollama_detail,
        "logs_dir": logs_detail,
        "memory_dir": memory_detail,
        "snapshots_dir": snapshots_detail,
        "transcripts_dir": transcripts_detail,
        "event_log": event_log_detail,
        "memory_store": memory_store_detail,
        "transcript_store": transcript_store_detail,
        "stt": str(stt_status),
        "tts": str(tts_status),
        "voice_config_path": str(VOICE_CONFIG_PATH),
        "voice_ingress": str(voice_ingress_status),
        "voice_ingress_config_path": str(VOICE_INGRESS_CONFIG_PATH),
    }
    return DoctorResponse(
        app=APP_NAME,
        version=APP_VERSION,
        status="ok" if all(checks.values()) else "degraded",
        default_model=OLLAMA_MODEL,
        policy_version=policy_engine.policy_version,
        checks=checks,
        details=details,
    )


@app.get(
    "/status",
    response_model=StatusResponse,
    tags=["system"],
    summary="运行状态汇总",
    description="返回日志、memory、snapshot 与 transcript 的存在性和最近记录。",
)
def status() -> StatusResponse:
    latest_event = read_last_jsonl_record(event_log.path)
    latest_snapshot_info = get_latest_session_snapshot_info(snapshots.snapshot_dir)
    latest_transcript = transcripts.get_last_record()
    return StatusResponse(
        app=APP_NAME,
        version=APP_VERSION,
        status="ok",
        default_model=OLLAMA_MODEL,
        policy_version=policy_engine.policy_version,
        event_log_exists=event_log.path.exists(),
        memory_records_exists=memory_writer.path.exists(),
        snapshot_root_exists=snapshots.snapshot_dir.exists(),
        transcript_store_exists=transcripts.path.exists(),
        total_events=count_jsonl_records(event_log.path),
        total_memory_records=count_jsonl_records(memory_writer.path),
        total_transcript_records=transcripts.count(),
        latest_event_id=latest_event.get("event_id") if latest_event else None,
        latest_event_kind=latest_event.get("kind") if latest_event else None,
        latest_session_id=latest_event.get("session_id") if latest_event else None,
        latest_snapshot_session_id=latest_snapshot_info.get("latest_snapshot_session_id"),
        latest_snapshot_base_event_id=latest_snapshot_info.get("latest_snapshot_base_event_id"),
        latest_memory_write_id=latest_snapshot_info.get("latest_memory_write_id"),
        latest_transcript_id=latest_transcript.get("transcript_id") if latest_transcript else None,
    )


@app.get(
    "/memory/status",
    response_model=MemoryStatusResponse,
    tags=["memory"],
    summary="记忆状态汇总",
    description="返回当前 memory store 的总体计数、候选数与可清理/可压缩统计。",
)
def memory_status() -> MemoryStatusResponse:
    summary = memory_manager.status_summary()
    return MemoryStatusResponse(app=APP_NAME, version=APP_VERSION, status="ok", policy_version=policy_engine.policy_version, **summary)


@app.get(
    "/memory/candidates",
    response_model=CandidateListResponse,
    tags=["memory"],
    summary="列出 candidate memory",
    description="可按 persona_id 过滤尚未人工处理的 candidate memory。",
)
def list_candidates(persona_id: str | None = Query(default=None, description="可选。按 persona_id 过滤。")) -> CandidateListResponse:
    candidates = memory_manager.list_candidates(persona_id=persona_id)
    return CandidateListResponse(
        app=APP_NAME,
        version=APP_VERSION,
        status="ok",
        candidates=[
            CandidateRecordResponse(
                memory_id=rec.memory_id,
                kind=rec.kind.value,
                scope=rec.scope.value,
                persona_id=rec.persona_id,
                workspace_id=rec.workspace_id,
                confidence=rec.confidence,
                candidate_hits=rec.candidate_hits,
                content=rec.envelope.content,
                created_at=rec.created_at.isoformat(),
                updated_at=rec.updated_at.isoformat(),
            )
            for rec in candidates
        ],
    )


@app.post(
    "/memory/candidates/review",
    response_model=CandidateReviewResponse,
    tags=["memory"],
    summary="审核 candidate memory",
    description="对 candidate memory 执行 promote 或 reject。",
)
def review_candidate(req: CandidateReviewRequest) -> CandidateReviewResponse:
    if req.action == "promote":
        promoted = memory_manager.promote_candidate(req.memory_id)
        if promoted is None:
            raise HTTPException(status_code=404, detail="candidate not found")
        return CandidateReviewResponse(
            app=APP_NAME,
            version=APP_VERSION,
            status="ok",
            action="promote",
            memory_id=req.memory_id,
            result_status=promoted.status.value,
            promoted_memory_id=promoted.memory_id,
        )
    rejected = memory_manager.reject_candidate(req.memory_id, reason=req.reason or "manual_reject")
    if rejected is None:
        raise HTTPException(status_code=404, detail="candidate not found")
    return CandidateReviewResponse(
        app=APP_NAME,
        version=APP_VERSION,
        status="ok",
        action="reject",
        memory_id=req.memory_id,
        result_status=rejected.status.value,
    )


@app.get(
    "/personas",
    response_model=PersonaListResponse,
    tags=["personas"],
    summary="列出人格",
    description="返回当前可用 persona 列表及绑定 voice profile。",
)
def list_personas() -> PersonaListResponse:
    profiles = persona_registry.list_profiles()
    return PersonaListResponse(
        app=APP_NAME,
        version=APP_VERSION,
        status="ok",
        personas=[
            PersonaSummary(
                persona_id=p.persona_id,
                display_name=p.display_name,
                is_omniscient=p.is_omniscient,
                voice_profile_id=p.voice_profile.voice_profile_id if p.voice_profile else None,
            )
            for p in profiles
        ],
    )


@app.get(
    "/personas/{persona_id}",
    response_model=PersonaDetailResponse,
    tags=["personas"],
    summary="读取单个人格",
    description="返回指定 persona 的完整配置内容。",
)
def get_persona(persona_id: str = ApiPath(..., description="人格 ID。")) -> PersonaDetailResponse:
    profile = persona_registry.get_profile(persona_id)
    return PersonaDetailResponse(app=APP_NAME, version=APP_VERSION, status="ok", persona=profile.model_dump(mode="json"))


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)


@app.get(
    "/media/audio/{audio_path:path}",
    tags=["chat"],
    summary="读取运行期生成的音频文件",
    description="为 transcript / websocket TTS 事件提供可访问的音频 URL。",
)
def media_audio(audio_path: str = ApiPath(..., description="相对于 runtime audio output 目录的路径。")) -> Response:
    target = (AUDIO_OUTPUT_DIR / audio_path).resolve()
    base = AUDIO_OUTPUT_DIR.resolve()
    try:
        target.relative_to(base)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="audio not found") from exc
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="audio not found")
    media_type = "audio/wav" if target.suffix.lower() == ".wav" else "application/octet-stream"
    return Response(content=target.read_bytes(), media_type=media_type)


@app.get(
    "/dev/realtime",
    tags=["chat"],
    summary="开发实时调试页",
    description="提供一个最小浏览器调试页，用来测试 WebSocket 文本、音频文件输入与 TTS 返回。",
    response_class=HTMLResponse,
)
def dev_realtime() -> HTMLResponse:
    page = (Path(__file__).resolve().parent / "static" / "dev_realtime.html").read_text(encoding="utf-8")
    return HTMLResponse(content=page)


@app.get(
    "/sessions/{session_id}",
    response_model=SessionStateResponse,
    tags=["sessions"],
    summary="读取会话运行状态",
    description="查看指定 session 当前是否存在于内存或 snapshot 中，以及关键路由状态字段。",
)
def get_session_runtime(session_id: str = ApiPath(..., description="会话 ID。")) -> SessionStateResponse:
    source, exists_in_memory, exists_in_snapshot, state = _read_session_runtime(session_id)
    payload = {
        "app": APP_NAME,
        "version": APP_VERSION,
        "status": "ok",
        "session_id": session_id,
        "source": source,
        "exists_in_memory": exists_in_memory,
        "exists_in_snapshot": exists_in_snapshot,
    }
    if state is not None:
        payload.update(
            {
                "workspace_id": state.workspace_id,
                "active_persona_id": state.active_persona_id,
                "active_agent_id": state.active_agent_id,
                "active_model_alias": state.active_model_alias,
                "active_model_name": state.active_model_name,
                "active_model_tier": state.active_model_tier,
                "turn_count": state.turn_count,
                "transcript_enabled": state.transcript_enabled,
                "streaming_enabled": state.streaming_enabled,
                "pending_handoff_to_main": state.pending_handoff_to_main,
                "last_route_reason": state.last_route_reason,
                "last_user_text": state.last_user_text,
                "last_transcript_id": state.last_transcript_id,
                "last_audio_input_ref": state.last_audio_input_ref,
                "last_audio_output_ref": state.last_audio_output_ref,
                "last_audio_output_url": _audio_output_url_from_ref(state.last_audio_output_ref),
            }
        )
    return SessionStateResponse(**payload)


@app.get(
    "/transcripts/{session_id}",
    response_model=TranscriptListResponse,
    tags=["transcripts"],
    summary="列出会话 transcript",
    description="按 session_id 返回最近 transcript 记录。默认返回最近 50 条。",
)
def list_transcripts(
    session_id: str = ApiPath(..., description="会话 ID。"),
    limit: int = Query(default=50, ge=1, le=200, description="返回记录上限，范围 1 到 200。"),
) -> TranscriptListResponse:
    rows = transcripts.list_by_session(session_id=session_id, limit=limit)
    return TranscriptListResponse(
        app=APP_NAME,
        version=APP_VERSION,
        status="ok",
        session_id=session_id,
        total=len(rows),
        items=[TranscriptRecordResponse(**{**row, "audio_output_url": _audio_output_url_from_ref(row.get("audio_output_ref"))}) for row in rows],
    )


@app.delete(
    "/transcripts/{session_id}",
    response_model=TranscriptDeleteResponse,
    tags=["transcripts"],
    summary="删除会话 transcript",
    description="仅删除 transcript 记录，不删除 session runtime snapshot。",
)
def delete_transcripts(session_id: str = ApiPath(..., description="会话 ID。")) -> TranscriptDeleteResponse:
    deleted_count = transcripts.delete_by_session(session_id)
    return TranscriptDeleteResponse(
        app=APP_NAME,
        version=APP_VERSION,
        status="ok",
        session_id=session_id,
        deleted_count=deleted_count,
    )


@app.delete(
    "/sessions/{session_id}",
    response_model=SessionResetResponse,
    tags=["sessions"],
    summary="重置会话运行状态",
    description="删除该 session 的内存态与持久化 snapshot，不影响 transcript。",
)
def reset_session(session_id: str = ApiPath(..., description="会话 ID。")) -> SessionResetResponse:
    cleared_in_memory, cleared_snapshot = _reset_session_runtime(session_id)
    return SessionResetResponse(
        app=APP_NAME,
        version=APP_VERSION,
        status="ok",
        session_id=session_id,
        cleared_in_memory=cleared_in_memory,
        cleared_snapshot=cleared_snapshot,
    )


@app.post(
    "/maintenance/run",
    response_model=MaintenanceResponse,
    tags=["maintenance"],
    summary="执行维护任务",
    description="运行 memory cleanup 或 compaction。",
)
def maintenance_run(req: MaintenanceRequest) -> MaintenanceResponse:
    cleanup_report = None
    compaction_report = None
    if req.cleanup_memory:
        cleanup_report = memory_cleanup.run().model_dump(mode="json")
    if req.compact_memory:
        compaction_report = memory_compactor.run().model_dump(mode="json")
    return MaintenanceResponse(app=APP_NAME, version=APP_VERSION, status="ok", cleanup_report=cleanup_report, compaction_report=compaction_report)


@app.post(
    "/chat",
    response_model=ChatResponse,
    tags=["chat"],
    summary="文本对话",
    description="执行一次文本对话，支持路由、记忆治理、session reset/resume 与 transcript 落盘。",
)
def chat(req: ChatRequest) -> ChatResponse:
    try:
        result = _execute_chat_turn(
            user_text=req.message,
            session_id=req.session_id,
            persona_id=req.persona_id,
            workspace_id=req.workspace_id,
            requested_model=req.model,
            remember=req.remember,
            auto_candidate=req.auto_candidate,
            enable_transcript=req.enable_transcript,
            prefer_low_latency=req.prefer_low_latency,
            reset_session=req.reset_session,
            resume_session=req.resume_session,
        )
        return ChatResponse(**result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post(
    "/chat/stream",
    tags=["chat"],
    summary="文本流式对话",
    description="使用 Server-Sent Events 返回 meta、delta、final、error 四类事件；仅在流结束后写 transcript 与 session snapshot。",
)
def chat_stream(req: ChatRequest) -> StreamingResponse:
    def event_stream() -> Iterator[str]:
        state: SessionState | None = None
        previous_state: SessionState | None = None
        remove_on_rollback = True
        try:
            state, routing_decision, previous_state, remove_on_rollback = _prepare_routed_turn(
                user_text=req.message,
                session_id=req.session_id,
                persona_id=req.persona_id,
                workspace_id=req.workspace_id,
                requested_model=req.model,
                enable_transcript=req.enable_transcript,
                prefer_low_latency=req.prefer_low_latency,
                reset_session=req.reset_session,
                resume_session=req.resume_session,
                streaming_enabled=True,
            )

            prepared = orchestrator.prepare_turn(
                session_id=req.session_id,
                text=req.message,
                persona_id=routing_decision.resolved_persona_id,
                workspace_id=req.workspace_id,
                model=routing_decision.selected_model_name,
                session_state=state,
                prefer_low_latency=req.prefer_low_latency,
                input_mode="audio" if req.audio_input_ref else "text",
            )
            event_log.append(
                kind="response_stream_started",
                session_id=req.session_id,
                workspace_id=req.workspace_id,
                persona_id=routing_decision.resolved_persona_id,
                payload={
                    "model": routing_decision.selected_model_name,
                    "model_alias": routing_decision.selected_model_alias,
                    "turn_index": state.turn_count,
                },
            )

            yield _sse_event(
                "meta",
                {
                    "session_id": req.session_id,
                    "turn_index": state.turn_count,
                    "persona_id": routing_decision.resolved_persona_id,
                    "persona_display_name": routing_decision.resolved_persona_display_name,
                    "model_alias": routing_decision.selected_model_alias,
                    "model_name": routing_decision.selected_model_name,
                    "model_tier": routing_decision.selected_model_tier,
                    "route_reason": routing_decision.route_reason,
                    "triggered_by": routing_decision.triggered_by,
                    "reasoning_tier": routing_decision.reasoning_tier,
                    "grounding_required": routing_decision.grounding_required,
                    "persona_scope": routing_decision.persona_scope,
                    "carryover_mode": routing_decision.carryover_mode,
                    "transcript_enabled": state.transcript_enabled,
                },
            )

            chunks: list[str] = []
            chunk_index = 0
            # SSE /chat/stream keeps raw deltas for compatibility with existing clients and tests.
            # Only the websocket realtime bus suppresses risky preview deltas when final shaping may shrink text.
            suppress_stream_deltas = False
            for chunk in ollama.stream_chat(
                model=prepared.model_name,
                messages=prepared.messages,
                options=_llm_options_for_turn(
                    model_name=prepared.model_name,
                    prefer_low_latency=req.prefer_low_latency,
                    input_mode="audio" if req.audio_input_ref else "text",
                ),
            ):
                if not chunk:
                    continue
                chunk_index += 1
                chunks.append(chunk)
                if suppress_stream_deltas:
                    continue
                yield _sse_event(
                    "delta",
                    {
                        "chunk_index": chunk_index,
                        "delta": chunk,
                    },
                )

            final_reply = "".join(chunks).strip() or "[empty_llm_output]"
            result = orchestrator.finalize_turn(
                prepared=prepared,
                reply_text=final_reply,
                remember=req.remember,
                auto_candidate=req.auto_candidate,
            )
            if _should_use_raw_stream_reply(
                raw_reply=final_reply,
                finalized_reply=str(result.get('reply', '')),
                persona_id=routing_decision.resolved_persona_id,
                response_mode=routing_decision.response_mode,
                persona_scope=routing_decision.persona_scope,
            ):
                result['reply'] = final_reply
            transcript_written, transcript_id = _write_transcript_for_turn(
                state=state,
                session_id=req.session_id,
                workspace_id=req.workspace_id,
                user_text=req.message,
                reply_text=result.get("reply", ""),
                routing_decision=routing_decision,
                persona_display_name=result.get("persona_display_name"),
                transcript_metadata={
                    "streaming": True,
                    "chunk_count": chunk_index,
                },
            )
            _persist_session_state(state)
            event_log.append(
                kind="response_stream_completed",
                session_id=req.session_id,
                workspace_id=req.workspace_id,
                persona_id=routing_decision.resolved_persona_id,
                payload={
                    "chunk_count": chunk_index,
                    "reply_chars": len(result.get("reply", "")),
                },
            )
            final_payload = _augment_result_with_route(
                result=result,
                routing_decision=routing_decision,
                state=state,
                transcript_written=transcript_written,
                transcript_id=transcript_id,
            )
            yield _sse_event("final", final_payload)
        except Exception as e:
            if state is not None:
                _rollback_session_state(session_id=req.session_id, previous_state=previous_state, remove_on_rollback=remove_on_rollback)
            event_log.append(
                kind="response_stream_failed",
                session_id=req.session_id,
                workspace_id=req.workspace_id,
                persona_id=req.persona_id,
                payload={"error": str(e)},
            )
            yield _sse_event("error", {"message": str(e), "session_id": req.session_id})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket) -> None:
    await websocket.accept()
    loop = asyncio.get_running_loop()
    outbound_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
    current_task: asyncio.Task[None] | None = None
    current_cancel_event: threading.Event | None = None
    current_cancel_context: dict[str, Any] | None = None
    current_session_id: str | None = None
    current_agent_id: str | None = None
    pending_turn: PendingWsTurnConfig | None = None
    audio_buffers: dict[str, AudioIngressBuffer] = {}
    pending_audio_commits: deque[tuple[AudioWsCommitPayload, AudioIngressBuffer]] = deque()

    def _launch_audio_commit(req: AudioWsCommitPayload, buffer: AudioIngressBuffer) -> tuple[asyncio.Task[None], threading.Event, dict[str, Any], str | None]:
        cancel_event = threading.Event()
        cancel_context = {"reason": None}
        task = asyncio.create_task(
            _run_ws_audio_commit_task(
                loop=loop,
                queue=outbound_queue,
                req=req,
                audio_buffer=buffer,
                cancel_event=cancel_event,
            )
        )
        agent_id = _normalize_agent_id(req.agent_preference)
        return task, cancel_event, cancel_context, agent_id

    await websocket.send_json(
        _ws_event(
            "ack",
            {
                "transport": "websocket",
                "app": APP_NAME,
                "version": APP_VERSION,
                "mode": "text_audio_realtime_bus",
            },
        )
    )

    try:
        while True:
            receive_task = asyncio.create_task(websocket.receive_json())
            queue_task = asyncio.create_task(outbound_queue.get())
            done, pending = await asyncio.wait({receive_task, queue_task}, return_when=asyncio.FIRST_COMPLETED)

            if receive_task in done:
                try:
                    message = receive_task.result()
                except WebSocketDisconnect:
                    break
                except Exception as e:
                    await websocket.send_json(_ws_event("error", {"message": f"invalid websocket message: {e}"}))
                    message = None

                if queue_task not in done:
                    queue_task.cancel()

                if message is None:
                    continue

                msg_type = message.get("type")
                payload = message.get("payload", {})

                if msg_type == "start_turn":
                    if current_task is not None and not current_task.done():
                        await websocket.send_json(
                            _ws_event(
                                "state",
                                ChatWsStateEvent(
                                    session_id=current_session_id,
                                    busy=True,
                                    cancelling=False,
                                    turn_active=True,
                                    agent_id=current_agent_id,
                                ).model_dump(mode="json"),
                            )
                        )
                        await websocket.send_json(_ws_event("error", {"message": "turn already active", "session_id": current_session_id}))
                        continue
                    try:
                        req = ChatWsBeginTurnPayload.model_validate(payload)
                    except ValidationError as e:
                        await websocket.send_json(_ws_event("error", {"message": e.errors(), "session_id": payload.get("session_id")}))
                        continue
                    pending_turn = PendingWsTurnConfig(**req.model_dump(mode="python"))
                    current_session_id = req.session_id
                    current_agent_id = _normalize_agent_id(req.agent_preference)
                    await websocket.send_json(
                        _ws_event(
                            "turn_ready",
                            ChatWsTurnReadyEvent(
                                session_id=req.session_id,
                                agent_id=current_agent_id,
                                persona_id=req.persona_id,
                                workspace_id=req.workspace_id,
                                transcript_enabled=req.enable_transcript,
                                prefer_low_latency=req.prefer_low_latency,
                            ).model_dump(mode="json"),
                        )
                    )
                elif msg_type == "text_input":
                    if current_task is not None and not current_task.done():
                        await websocket.send_json(
                            _ws_event(
                                "state",
                                ChatWsStateEvent(
                                    session_id=current_session_id,
                                    busy=True,
                                    cancelling=False,
                                    turn_active=True,
                                    agent_id=current_agent_id,
                                ).model_dump(mode="json"),
                            )
                        )
                        await websocket.send_json(_ws_event("error", {"message": "turn already active", "session_id": current_session_id}))
                        continue
                    try:
                        text_req = ChatWsTextInputPayload.model_validate(payload)
                        req = _build_ws_turn_request(pending_turn=pending_turn, text_input=text_req)
                    except ValidationError as e:
                        await websocket.send_json(_ws_event("error", {"message": e.errors(), "session_id": payload.get("session_id")}))
                        continue
                    current_session_id = req.session_id
                    current_agent_id = _normalize_agent_id(req.agent_preference)
                    current_cancel_event = threading.Event()
                    current_cancel_context = {"reason": None}
                    pending_turn = None
                    await websocket.send_json(
                        _ws_event(
                            "state",
                            ChatWsStateEvent(
                                session_id=req.session_id,
                                busy=True,
                                cancelling=False,
                                turn_active=True,
                                agent_id=current_agent_id,
                            ).model_dump(mode="json"),
                        )
                    )
                    current_task = asyncio.create_task(
                        _run_ws_turn_task(
                            loop=loop,
                            queue=outbound_queue,
                            req=req,
                            cancel_event=current_cancel_event,
                            cancel_context=current_cancel_context,
                        )
                    )
                elif msg_type == "audio_input_start":
                    try:
                        req = AudioWsStartPayload.model_validate(payload)
                    except ValidationError as e:
                        await websocket.send_json(_ws_event("error", {"message": e.errors(), "session_id": payload.get("session_id")}))
                        continue
                    if req.reset_buffer or req.session_id not in audio_buffers:
                        audio_buffers[req.session_id] = AudioIngressBuffer(
                            session_id=req.session_id,
                            audio_format=req.audio_format,
                            mime_type=req.mime_type,
                            sample_rate=req.sample_rate,
                            channels=req.channels,
                        )
                    await websocket.send_json(
                        _ws_event(
                            "audio_state",
                            AudioWsStateEvent(
                                session_id=req.session_id,
                                phase="receiving",
                                bytes_received=audio_buffers[req.session_id].bytes_received,
                                audio_format=audio_buffers[req.session_id].audio_format,
                                detail="正在接收音频",
                            ).model_dump(mode="json"),
                        )
                    )
                elif msg_type == "audio_chunk":
                    try:
                        req = AudioWsChunkPayload.model_validate(payload)
                    except ValidationError as e:
                        await websocket.send_json(_ws_event("error", {"message": e.errors(), "session_id": payload.get("session_id")}))
                        continue
                    if req.session_id not in audio_buffers:
                        await websocket.send_json(_ws_event("error", {"message": "audio buffer not started", "session_id": req.session_id}))
                        continue
                    try:
                        chunk_bytes = base64.b64decode(req.chunk_b64, validate=True)
                    except Exception as e:
                        await websocket.send_json(_ws_event("error", {"message": f"invalid audio chunk: {e}", "session_id": req.session_id}))
                        continue
                    buffer = audio_buffers[req.session_id]
                    buffer.append_chunk(chunk_bytes)
                    await websocket.send_json(
                        _ws_event(
                            "audio_chunk_ack",
                            AudioWsChunkAckEvent(
                                session_id=req.session_id,
                                bytes_received=buffer.bytes_received,
                                chunk_index=buffer.chunk_count,
                            ).model_dump(mode="json"),
                        )
                    )
                elif msg_type == "audio_commit":
                    try:
                        req = AudioWsCommitPayload.model_validate(payload)
                    except ValidationError as e:
                        await websocket.send_json(_ws_event("error", {"message": e.errors(), "session_id": payload.get("session_id")}))
                        continue
                    buffer = audio_buffers.get(req.session_id)
                    if buffer is None or buffer.bytes_received <= 0:
                        await websocket.send_json(_ws_event("error", {"message": "audio buffer is empty", "session_id": req.session_id}))
                        continue
                    if current_task is not None and not current_task.done():
                        dropped_count = len(pending_audio_commits)
                        pending_audio_commits.clear()
                        pending_audio_commits.append((req, buffer))
                        audio_buffers.pop(req.session_id, None)
                        await websocket.send_json(
                            _ws_event(
                                "audio_state",
                                AudioWsStateEvent(
                                    session_id=req.session_id,
                                    phase="queued",
                                    bytes_received=buffer.bytes_received,
                                    audio_format=buffer.audio_format,
                                    detail="上一轮未结束，当前只保留最新这句。",
                                ).model_dump(mode="json"),
                            )
                        )
                        if dropped_count:
                            await websocket.send_json(
                                _ws_event(
                                    "audio_state",
                                    AudioWsStateEvent(
                                        session_id=req.session_id,
                                        phase="dropped",
                                        bytes_received=0,
                                        audio_format=buffer.audio_format,
                                        detail=f"已丢弃 {dropped_count} 条更早的排队语音。",
                                    ).model_dump(mode="json"),
                                )
                            )
                        continue
                    current_session_id = req.session_id
                    current_task, current_cancel_event, current_cancel_context, current_agent_id = _launch_audio_commit(req, buffer)
                    audio_buffers.pop(req.session_id, None)
                elif msg_type == "cancel_turn":
                    try:
                        control = ChatWsControlPayload.model_validate(payload)
                    except ValidationError as e:
                        await websocket.send_json(_ws_event("error", {"message": e.errors(), "session_id": payload.get("session_id")}))
                        continue
                    if current_task is None or current_task.done() or current_cancel_event is None:
                        await websocket.send_json(
                            _ws_event(
                                "state",
                                ChatWsStateEvent(
                                    session_id=control.session_id,
                                    busy=False,
                                    cancelling=False,
                                    turn_active=False,
                                    agent_id=current_agent_id,
                                ).model_dump(mode="json"),
                            )
                        )
                        continue
                    current_cancel_context = current_cancel_context or {"reason": None}
                    current_cancel_context["reason"] = control.reason
                    current_cancel_event.set()
                    await websocket.send_json(
                        _ws_event(
                            "state",
                            ChatWsStateEvent(
                                session_id=control.session_id,
                                busy=True,
                                cancelling=True,
                                turn_active=True,
                                agent_id=current_agent_id,
                            ).model_dump(mode="json"),
                        )
                    )
                elif msg_type == "ping":
                    await websocket.send_json(_ws_event("pong", {"session_id": current_session_id, "agent_id": current_agent_id}))
                else:
                    await websocket.send_json(_ws_event("error", {"message": f"unsupported message type: {msg_type}", "session_id": current_session_id}))

            if queue_task in done:
                try:
                    event = queue_task.result()
                except Exception as e:
                    await websocket.send_json(_ws_event("error", {"message": f"queue failure: {e}", "session_id": current_session_id}))
                else:
                    await websocket.send_json(event)
                    if event.get("type") in {"final", "error"}:
                        current_task = None
                        current_cancel_event = None
                        current_cancel_context = None
                    if event.get("type") == "audio_state" and event.get("payload", {}).get("phase") == "idle":
                        current_task = None
                        current_cancel_event = None
                        current_cancel_context = None
                    if current_task is None and pending_audio_commits:
                        queued_req, queued_buffer = pending_audio_commits.popleft()
                        current_session_id = queued_req.session_id
                        current_task, current_cancel_event, current_cancel_context, current_agent_id = _launch_audio_commit(queued_req, queued_buffer)
                if receive_task not in done:
                    receive_task.cancel()
    finally:
        if current_cancel_event is not None:
            current_cancel_event.set()
        if current_task is not None and not current_task.done():
            current_task.cancel()


@app.post(
    "/voice/transcribe",
    response_model=VoiceTranscribeResponse,
    tags=["voice"],
    summary="语音转写",
    description="仅执行 STT，不进入 LLM 对话流程。",
)
def voice_transcribe(req: VoiceTranscribeRequest) -> VoiceTranscribeResponse:
    try:
        _sync_voice_pipeline_dependencies()
        audio_outcome = voice_pipeline.transcribe_only(
            audio_path=req.audio_path,
            language=req.language,
            prompt=req.prompt,
        )
        stt_result = audio_outcome.stt_result
        event_log.append(
            kind="voice_transcribed",
            session_id=req.session_id,
            workspace_id=req.workspace_id,
            persona_id=req.persona_id,
            payload={
                "engine": stt_result.engine,
                "model_name": stt_result.model_name,
                "confidence": stt_result.confidence,
                "language": stt_result.language,
                "audio_ref": audio_outcome.audio_input_ref,
                "duration_ms": stt_result.duration_ms,
                "text_len": len(audio_outcome.normalized_text),
            },
        )
        return VoiceTranscribeResponse(
            text=stt_result.text,
            engine=stt_result.engine,
            model_name=stt_result.model_name,
            confidence=stt_result.confidence,
            language=stt_result.language,
            audio_ref=audio_outcome.audio_input_ref,
            duration_ms=stt_result.duration_ms,
            metadata={
                **(stt_result.metadata or {}),
                "normalized_text": audio_outcome.normalized_text,
                "confidence_band": audio_outcome.confidence_band,
                "needs_confirmation": audio_outcome.needs_confirmation,
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post(
    "/voice/chat",
    response_model=VoiceChatResponse,
    tags=["voice"],
    summary="语音对话桥接",
    description="先做 STT，再把识别文本送入 chat 流程，当前仍是非 TTS 输出。",
)
def voice_chat(req: VoiceChatRequest) -> VoiceChatResponse:
    try:
        _sync_voice_pipeline_dependencies()
        audio_outcome = voice_pipeline.transcribe_and_classify(
            audio_path=req.audio_path,
            session_id=req.session_id,
            workspace_id=req.workspace_id,
            persona_id=req.persona_id,
            language=req.language,
            prompt=req.prompt,
            requested_auto_respond=True,
            wake_word_override=None,
            owner_phrase_override=None,
            require_owner_phrase=False,
            interaction_mode="manual_commit",
            resume_session=req.resume_session,
            record_state=True,
            anchor_topic=None,
        )
        stt_result = audio_outcome.stt_result
        recognized_text = audio_outcome.normalized_text
        if not recognized_text:
            raise HTTPException(status_code=400, detail="STT returned empty text")

        event_log.append(
            kind="voice_transcribed",
            session_id=req.session_id,
            workspace_id=req.workspace_id,
            persona_id=req.persona_id,
            payload={
                "engine": stt_result.engine,
                "model_name": stt_result.model_name,
                "confidence": stt_result.confidence,
                "language": stt_result.language,
                "audio_ref": audio_outcome.audio_input_ref,
                "duration_ms": stt_result.duration_ms,
                "text_len": len(recognized_text),
                "confidence_band": audio_outcome.confidence_band,
                "needs_confirmation": audio_outcome.needs_confirmation,
            },
        )

        if audio_outcome.needs_confirmation:
            return VoiceChatResponse(
                reply=_confirmation_reply_for(recognized_text, confidence_band=audio_outcome.confidence_band),
                session_id=req.session_id,
                persona_id=req.persona_id,
                workspace_id=req.workspace_id,
                response_mode="low_confidence_confirm",
                task_contract=["确认当前语音输入"],
                user_privacy_level="SHAREABLE",
                reply_privacy_level="SHAREABLE",
                memory_items_used=0,
                transcript_written=False,
                recognized_text=recognized_text,
                stt_engine=stt_result.engine,
                stt_model_name=stt_result.model_name,
                stt_confidence=stt_result.confidence,
                stt_language=stt_result.language,
                stt_duration_ms=stt_result.duration_ms,
                audio_input_ref=audio_outcome.audio_input_ref,
            )

        result = _execute_chat_turn(
            user_text=recognized_text,
            session_id=req.session_id,
            persona_id=req.persona_id,
            workspace_id=req.workspace_id,
            requested_model=req.model,
            remember=req.remember,
            auto_candidate=req.auto_candidate,
            enable_transcript=req.enable_transcript,
            prefer_low_latency=req.prefer_low_latency,
            audio_input_ref=audio_outcome.audio_input_ref,
            transcript_metadata={
                "input_mode": "audio",
                "normalized_text": recognized_text,
                "stt_engine": stt_result.engine,
                "stt_model_name": stt_result.model_name,
                "stt_confidence": stt_result.confidence,
                "stt_confidence_band": audio_outcome.confidence_band,
                "stt_needs_confirmation": audio_outcome.needs_confirmation,
                "stt_language": stt_result.language,
                "stt_duration_ms": stt_result.duration_ms,
                "voice_gate_reason": audio_outcome.gate_decision.gate_reason,
            },
            reset_session=req.reset_session,
            resume_session=req.resume_session,
        )
        result.update(
            {
                "recognized_text": recognized_text,
                "stt_engine": stt_result.engine,
                "stt_model_name": stt_result.model_name,
                "stt_confidence": stt_result.confidence,
                "stt_language": stt_result.language,
                "stt_duration_ms": stt_result.duration_ms,
                "audio_input_ref": audio_outcome.audio_input_ref,
            }
        )
        return VoiceChatResponse(**result)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
