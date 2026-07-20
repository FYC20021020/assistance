from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="用户输入文本。")
    session_id: str = Field(description="会话 ID。相同 ID 可复用历史运行状态。")
    persona_id: str = Field(default="core", description="目标人格 ID。")
    workspace_id: str = Field(default="default", description="工作空间 ID。")
    model: Optional[str] = Field(default=None, description="可选。显式指定模型名。")
    remember: bool = Field(default=False, description="是否将本轮按显式记忆写入处理。")
    auto_candidate: bool = Field(default=True, description="是否允许自动生成 candidate memory。")
    enable_transcript: bool = Field(default=True, description="是否记录 transcript。")
    prefer_low_latency: bool = Field(default=True, description="是否优先低延迟路由。")
    tts_enabled: bool = Field(default=False, description="是否在本轮完成后附带 TTS 音频输出。")
    voice_profile_id: Optional[str] = Field(default=None, description="可选。覆盖默认 voice profile。")
    audio_input_ref: Optional[str] = Field(default=None, description="可选。若本轮来自音频转写，则记录对应音频引用。")
    reset_session: bool = Field(default=False, description="为 true 时，先清空该 session 的运行状态再执行本轮。")
    resume_session: bool = Field(default=True, description="为 true 时，允许从持久化 snapshot 恢复 session。")

    model_config = {
        "json_schema_extra": {
            "example": {
                "message": "请深度分析这个架构并给出重构建议",
                "session_id": "demo-session-1",
                "persona_id": "companion_main",
                "workspace_id": "default",
                "enable_transcript": True,
                "prefer_low_latency": True,
                "tts_enabled": False,
                "reset_session": False,
                "resume_session": True,
            }
        }
    }


class SpeechStyle(BaseModel):
    emotion: str = "neutral"
    intensity: float = 0.0
    pace: float = 1.0
    pitch: float = 1.0
    warmth: float = 0.5
    ending_softness: float = 0.5
    text_emotion_budget: str = "light"
    source: str = "rule_heuristic"

class ChatResponse(BaseModel):
    reply: str
    session_id: str
    persona_id: str
    workspace_id: str
    response_mode: Optional[str] = None
    task_contract: Optional[list[str]] = None
    reasoning_tier: Optional[str] = None
    grounding_required: Optional[bool] = None
    persona_scope: Optional[str] = None
    carryover_mode: Optional[str] = None
    user_privacy_level: str
    reply_privacy_level: str
    memory_items_used: int
    memory_command_detected: bool = False
    memory_write_outcome: Optional[str] = None
    memory_write_id: Optional[str] = None
    snapshot_base_event_id: Optional[str] = None
    memory_kind: Optional[str] = None
    memory_layer: Optional[str] = None
    memory_scope: Optional[str] = None
    memory_rationale: Optional[str] = None
    candidate_captured: bool = False
    candidate_memory_id: Optional[str] = None
    candidate_promoted: bool = False
    persona_display_name: Optional[str] = None
    voice_profile_id: Optional[str] = None
    model_alias: Optional[str] = None
    model_name: Optional[str] = None
    model_tier: Optional[str] = None
    route_reason: Optional[str] = None
    triggered_by: Optional[str] = None
    handoff_to_main: bool = False
    transcript_written: bool = False
    transcript_id: Optional[str] = None
    turn_index: Optional[int] = None
    audio_output_ref: Optional[str] = None
    audio_output_url: Optional[str] = None
    recent_transcript_items_used: Optional[int] = None
    glossary_terms_used: Optional[list[str]] = None
    speech_style: Optional[SpeechStyle] = None


class ChatStreamMeta(BaseModel):
    session_id: str
    turn_index: int
    persona_id: str
    persona_display_name: Optional[str] = None
    model_alias: str
    model_name: str
    model_tier: str
    route_reason: str
    triggered_by: str
    transcript_enabled: bool = True


class ChatStreamDelta(BaseModel):
    chunk_index: int
    delta: str


class ChatStreamFinal(BaseModel):
    response: ChatResponse


class ChatStreamError(BaseModel):
    message: str
    session_id: str


class ChatWsStartTurnPayload(BaseModel):
    message: str = Field(..., min_length=1, description="用户输入文本。")
    session_id: str = Field(description="会话 ID。")
    persona_id: str = Field(default="core", description="目标人格 ID。")
    workspace_id: str = Field(default="default", description="工作空间 ID。")
    model: Optional[str] = Field(default=None, description="可选。显式指定模型名。")
    remember: bool = Field(default=False, description="是否按显式记忆写入处理。")
    auto_candidate: bool = Field(default=True, description="是否允许自动生成 candidate memory。")
    enable_transcript: bool = Field(default=True, description="是否记录 transcript。")
    prefer_low_latency: bool = Field(default=True, description="是否优先低延迟路由。")
    tts_enabled: bool = Field(default=False, description="是否在本轮完成后附带 TTS 音频输出。")
    voice_profile_id: Optional[str] = Field(default=None, description="可选。覆盖默认 voice profile。")
    audio_input_ref: Optional[str] = Field(default=None, description="可选。若本轮来自音频转写，则记录对应音频引用。")
    reset_session: bool = Field(default=False, description="为 true 时，先清空该 session 的运行状态再执行本轮。")
    resume_session: bool = Field(default=True, description="为 true 时，允许从持久化 snapshot 恢复 session。")
    agent_preference: Optional[str] = Field(
        default=None,
        description="预留的能力域 agent 偏好，例如 core / work / vision。当前版本只记录并回传，不做真正多 agent 调度。",
    )
    audio_input_ref: Optional[str] = Field(default=None, description="可选。若本轮来自音频转写，则记录对应音频引用。")


class ChatWsBeginTurnPayload(BaseModel):
    session_id: str = Field(description="会话 ID。")
    persona_id: str = Field(default="core", description="预先设定的目标人格 ID。")
    workspace_id: str = Field(default="default", description="预先设定的工作空间 ID。")
    model: Optional[str] = Field(default=None, description="可选。显式指定模型名。")
    remember: bool = Field(default=False, description="是否按显式记忆写入处理。")
    auto_candidate: bool = Field(default=True, description="是否允许自动生成 candidate memory。")
    enable_transcript: bool = Field(default=True, description="是否记录 transcript。")
    prefer_low_latency: bool = Field(default=True, description="是否优先低延迟路由。")
    tts_enabled: bool = Field(default=False, description="是否在下一轮完成后附带 TTS 音频输出。")
    voice_profile_id: Optional[str] = Field(default=None, description="可选。覆盖默认 voice profile。")
    audio_input_ref: Optional[str] = Field(default=None, description="可选。若本轮来自音频转写，则记录对应音频引用。")
    reset_session: bool = Field(default=False, description="为 true 时，下一轮实际执行前先清空该 session 的运行状态。")
    resume_session: bool = Field(default=True, description="为 true 时，下一轮实际执行时允许从 snapshot 恢复。")
    agent_preference: Optional[str] = Field(default=None, description="预留的能力域 agent 偏好，例如 core / work / vision。")
    audio_input_ref: Optional[str] = Field(default=None, description="可选。若下一轮来自音频转写，可预先绑定音频引用。")


class ChatWsTextInputPayload(BaseModel):
    message: str = Field(..., min_length=1, description="用户输入文本。")
    session_id: str = Field(description="会话 ID。")
    persona_id: Optional[str] = Field(default=None, description="可选。若省略，则尝试沿用 start_turn 预设或默认值。")
    workspace_id: Optional[str] = Field(default=None, description="可选。若省略，则尝试沿用 start_turn 预设或默认值。")
    model: Optional[str] = Field(default=None, description="可选。显式指定模型名。")
    remember: Optional[bool] = Field(default=None, description="可选。若省略，则沿用 start_turn 预设或默认值。")
    auto_candidate: Optional[bool] = Field(default=None, description="可选。若省略，则沿用 start_turn 预设或默认值。")
    enable_transcript: Optional[bool] = Field(default=None, description="可选。若省略，则沿用 start_turn 预设或默认值。")
    prefer_low_latency: Optional[bool] = Field(default=None, description="可选。若省略，则沿用 start_turn 预设或默认值。")
    tts_enabled: Optional[bool] = Field(default=None, description="可选。若省略，则沿用 start_turn 预设或默认值。")
    voice_profile_id: Optional[str] = Field(default=None, description="可选。若省略，则沿用 start_turn 预设或默认值。")
    reset_session: Optional[bool] = Field(default=None, description="可选。若省略，则沿用 start_turn 预设或默认值。")
    resume_session: Optional[bool] = Field(default=None, description="可选。若省略，则沿用 start_turn 预设或默认值。")
    agent_preference: Optional[str] = Field(default=None, description="可选。若省略，则沿用 start_turn 预设或默认值。")
    audio_input_ref: Optional[str] = Field(default=None, description="可选。若本轮来自音频转写，则记录对应音频引用。")


class ChatWsTurnReadyEvent(BaseModel):
    session_id: str
    agent_id: str
    persona_id: str
    workspace_id: str
    transcript_enabled: bool = True
    prefer_low_latency: bool = True


class AudioWsStartPayload(BaseModel):
    session_id: str = Field(description="会话 ID。")
    audio_format: str = Field(default="wav", description="音频容器格式，例如 wav / webm / ogg / mp3。")
    mime_type: Optional[str] = Field(default=None, description="可选。前端记录的 MIME 类型。")
    sample_rate: Optional[int] = Field(default=None, description="可选。采样率。")
    channels: Optional[int] = Field(default=None, description="可选。声道数。")
    reset_buffer: bool = Field(default=True, description="为 true 时，开始新的音频缓冲区。")


class AudioWsChunkPayload(BaseModel):
    session_id: str = Field(description="会话 ID。")
    chunk_b64: str = Field(..., min_length=1, description="base64 编码后的音频块。")
    sequence: Optional[int] = Field(default=None, description="可选。客户端块序号。")


class AudioWsCommitPayload(BaseModel):
    session_id: str = Field(description="会话 ID。")
    persona_id: str = Field(default="core", description="用于后续自动回复的目标人格 ID。")
    workspace_id: str = Field(default="default", description="工作空间 ID。")
    model: Optional[str] = Field(default=None, description="可选。显式指定模型名。")
    remember: bool = Field(default=False, description="是否按显式记忆写入处理。")
    auto_candidate: bool = Field(default=True, description="是否允许自动生成 candidate memory。")
    enable_transcript: bool = Field(default=True, description="自动回复时是否记录 transcript。")
    prefer_low_latency: bool = Field(default=True, description="自动回复时是否优先低延迟路由。")
    tts_enabled: bool = Field(default=False, description="自动回复完成后是否附带 TTS 音频输出。")
    voice_profile_id: Optional[str] = Field(default=None, description="可选。覆盖默认 voice profile。")
    audio_input_ref: Optional[str] = Field(default=None, description="可选。若本轮来自音频转写，则记录对应音频引用。")
    reset_session: bool = Field(default=False, description="自动回复前是否先重置该 session。")
    resume_session: bool = Field(default=True, description="自动回复时是否允许从 snapshot 恢复。")
    language: Optional[str] = Field(default=None, description="可选。STT 语言提示。")
    prompt: Optional[str] = Field(default=None, description="可选。STT 初始提示。")
    auto_respond: bool = Field(default=False, description="为 true 时，将转写文本自动接入当前 WebSocket 文本主链。")
    interaction_mode: Literal["manual_commit", "ambient"] = Field(default="manual_commit", description="manual_commit 表示用户主动提交语音；ambient 表示常开监听触发。")
    agent_preference: Optional[str] = Field(default=None, description="预留的能力域 agent 偏好，例如 core / work / vision。")
    wake_word: Optional[str] = Field(default=None, description="可选。自动回复前要求命中的唤醒词。")
    owner_phrase: Optional[str] = Field(default=None, description="可选。owner phrase 文本门控。注意：这不是声纹识别。")
    require_owner_phrase: bool = Field(default=False, description="为 true 时，自动回复前要求命中 owner phrase。")


class AudioWsStateEvent(BaseModel):
    session_id: str
    phase: Literal["receiving", "queued", "transcribing", "awaiting_confirmation", "preparing_reply", "idle", "dropped"]
    bytes_received: int = 0
    audio_format: Optional[str] = None
    detail: Optional[str] = None


class AudioWsChunkAckEvent(BaseModel):
    session_id: str
    bytes_received: int
    chunk_index: int


class AudioWsSttFinalEvent(BaseModel):
    session_id: str
    text: str
    engine: str
    model_name: Optional[str] = None
    confidence: Optional[float] = None
    confidence_band: Optional[str] = None
    needs_confirmation: bool = False
    confirmation_mode: Optional[str] = None
    repeat_consensus_hit: bool = False
    repeat_consensus_count: int = 0
    soft_confirmation_hint: Optional[str] = None
    language: Optional[str] = None
    duration_ms: Optional[int] = None
    audio_input_ref: Optional[str] = None
    auto_respond: bool = False
    auto_respond_effective: bool = False
    gate_reason: Optional[str] = None
    normalized_text: Optional[str] = None
    matched_wake_word: Optional[str] = None
    matched_owner_phrase: Optional[str] = None
    processing_ms: Optional[int] = None
    timing_ms: Optional[dict[str, int]] = None


class ChatWsTtsStartEvent(BaseModel):
    session_id: str
    audio_output_ref: Optional[str] = None
    audio_output_url: Optional[str] = None
    engine: str
    mime_type: str = "audio/wav"
    voice_profile_id: Optional[str] = None
    chunk_count: int = 0
    total_bytes: int = 0


class ChatWsTtsChunkEvent(BaseModel):
    session_id: str
    audio_output_ref: Optional[str] = None
    audio_output_url: Optional[str] = None
    chunk_index: int
    audio_b64: str
    mime_type: str = "audio/wav"
    is_last: bool = False


class ChatWsTtsEndEvent(BaseModel):
    session_id: str
    audio_output_ref: Optional[str] = None
    audio_output_url: Optional[str] = None
    engine: str
    mime_type: str = "audio/wav"
    voice_profile_id: Optional[str] = None
    chunk_count: int = 0
    total_bytes: int = 0
    duration_ms: Optional[int] = None


class ChatWsControlPayload(BaseModel):
    session_id: str = Field(description="会话 ID。")
    reason: Optional[str] = Field(default=None, description="可选。控制原因，例如 user_interrupt。")


class ChatWsEnvelope(BaseModel):
    type: str
    payload: dict = Field(default_factory=dict)


class ChatWsRouteEvent(BaseModel):
    session_id: str
    turn_index: int
    agent_id: str
    persona_id: str
    persona_display_name: Optional[str] = None
    model_alias: str
    model_name: str
    model_tier: str
    response_mode: Optional[str] = None
    task_contract: Optional[list[str]] = None
    reasoning_tier: Optional[str] = None
    grounding_required: Optional[bool] = None
    persona_scope: Optional[str] = None
    carryover_mode: Optional[str] = None
    route_reason: str
    triggered_by: str
    transcript_enabled: bool = True


class ChatWsStateEvent(BaseModel):
    session_id: Optional[str] = None
    busy: bool = False
    cancelling: bool = False
    turn_active: bool = False
    agent_id: Optional[str] = None


class ChatWsFinalEvent(BaseModel):
    status: str
    response: Optional[ChatResponse] = None
    session_id: str
    turn_index: Optional[int] = None
    agent_id: Optional[str] = None
    partial_reply: Optional[str] = None
    transcript_written: bool = False
    transcript_id: Optional[str] = None
    busy: bool = False
    cancelling: bool = False
    turn_active: bool = False
    delta_count: int = 0
    cancel_reason: Optional[str] = None
    timing_ms: Optional[dict[str, int]] = None


class HealthResponse(BaseModel):
    app: str
    version: str
    status: str
    ollama_base_url: str
    default_model: str

