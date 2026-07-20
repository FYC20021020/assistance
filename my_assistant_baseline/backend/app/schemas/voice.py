from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from backend.app.schemas.chat import ChatResponse


class VoiceTranscribeRequest(BaseModel):
    audio_path: str = Field(..., min_length=1, description="本地音频文件路径。")
    session_id: str = Field(default="voice-preview", description="会话 ID。")
    persona_id: str = Field(default="core", description="人格 ID。")
    workspace_id: str = Field(default="default", description="工作空间 ID。")
    language: Optional[str] = Field(default=None, description="可选。STT 语言提示。")
    prompt: Optional[str] = Field(default=None, description="可选。STT 提示词。")

    model_config = {
        "json_schema_extra": {
            "example": {
                "audio_path": "F:/assistant/audio/test.wav",
                "session_id": "voice-preview",
                "persona_id": "core",
                "workspace_id": "default",
                "language": "zh",
            }
        }
    }


class VoiceTranscribeResponse(BaseModel):
    text: str
    engine: str
    model_name: Optional[str] = None
    confidence: Optional[float] = None
    language: Optional[str] = None
    audio_ref: Optional[str] = None
    duration_ms: Optional[int] = None
    metadata: dict = Field(default_factory=dict)


class VoiceChatRequest(BaseModel):
    audio_path: str = Field(..., min_length=1, description="本地音频文件路径。")
    session_id: str = Field(description="会话 ID。")
    persona_id: str = Field(default="core", description="人格 ID。")
    workspace_id: str = Field(default="default", description="工作空间 ID。")
    model: Optional[str] = Field(default=None, description="可选。显式指定模型名。")
    remember: bool = Field(default=False, description="是否按显式记忆写入处理。")
    auto_candidate: bool = Field(default=True, description="是否允许自动生成 candidate memory。")
    enable_transcript: bool = Field(default=True, description="是否记录 transcript。")
    prefer_low_latency: bool = Field(default=True, description="是否优先低延迟路由。")
    language: Optional[str] = Field(default=None, description="可选。STT 语言提示。")
    prompt: Optional[str] = Field(default=None, description="可选。STT 提示词。")
    reset_session: bool = Field(default=False, description="为 true 时，先清空该 session 的运行状态再执行本轮。")
    resume_session: bool = Field(default=True, description="为 true 时，允许从持久化 snapshot 恢复 session。")

    model_config = {
        "json_schema_extra": {
            "example": {
                "audio_path": "F:/assistant/audio/test.wav",
                "session_id": "voice-chat-1",
                "persona_id": "core",
                "workspace_id": "default",
                "enable_transcript": True,
                "language": "zh",
                "reset_session": False,
                "resume_session": True,
            }
        }
    }


class VoiceChatResponse(ChatResponse):
    recognized_text: str
    stt_engine: str
    stt_model_name: Optional[str] = None
    stt_confidence: Optional[float] = None
    stt_language: Optional[str] = None
    stt_duration_ms: Optional[int] = None
    audio_input_ref: Optional[str] = None
