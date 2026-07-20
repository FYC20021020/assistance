from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class DoctorResponse(BaseModel):
    app: str
    version: str
    status: str
    default_model: str
    policy_version: str
    checks: dict[str, bool] = Field(default_factory=dict, description="关键运行检查项与布尔结果。")
    details: dict[str, str] = Field(default_factory=dict, description="各检查项的详细说明或错误文本。")


class StatusResponse(BaseModel):
    app: str
    version: str
    status: str
    default_model: str
    policy_version: str
    event_log_exists: bool
    memory_records_exists: bool
    snapshot_root_exists: bool
    transcript_store_exists: bool = False
    total_events: int = 0
    total_memory_records: int = 0
    total_transcript_records: int = 0
    latest_event_id: Optional[str] = None
    latest_event_kind: Optional[str] = None
    latest_session_id: Optional[str] = None
    latest_snapshot_session_id: Optional[str] = None
    latest_snapshot_base_event_id: Optional[str] = None
    latest_memory_write_id: Optional[str] = None
    latest_transcript_id: Optional[str] = None


class MemoryStatusResponse(BaseModel):
    app: str
    version: str
    status: str
    policy_version: str
    total_memory_count: int = 0
    active_memory_count: int = 0
    candidate_count: int = 0
    by_kind: dict[str, int] = Field(default_factory=dict)
    by_scope: dict[str, int] = Field(default_factory=dict)
    by_layer: dict[str, int] = Field(default_factory=dict)
    by_status: dict[str, int] = Field(default_factory=dict)
    recent_memory_ids: list[str] = Field(default_factory=list)
    cleanup_candidates: int = 0
    compactable_candidates: int = 0
    expired_count: int = 0
    expiring_soon_count: int = 0
    review_due_count: int = 0
    stale_count: int = 0
    candidate_promotable_count: int = 0


class CandidateRecordResponse(BaseModel):
    memory_id: str
    kind: str
    scope: str
    persona_id: str
    workspace_id: str
    confidence: float
    candidate_hits: int
    content: str
    created_at: str
    updated_at: str


class CandidateListResponse(BaseModel):
    app: str
    version: str
    status: str
    candidates: list[CandidateRecordResponse] = Field(default_factory=list)


class CandidateReviewRequest(BaseModel):
    memory_id: str
    action: str = Field(pattern="^(promote|reject)$")
    reason: Optional[str] = None


class CandidateReviewResponse(BaseModel):
    app: str
    version: str
    status: str
    action: str
    memory_id: str
    result_status: str
    promoted_memory_id: Optional[str] = None


class PersonaSummary(BaseModel):
    persona_id: str
    display_name: str
    is_omniscient: bool = False
    voice_profile_id: Optional[str] = None


class PersonaListResponse(BaseModel):
    app: str
    version: str
    status: str
    personas: list[PersonaSummary] = Field(default_factory=list)


class PersonaDetailResponse(BaseModel):
    app: str
    version: str
    status: str
    persona: dict


class MaintenanceRequest(BaseModel):
    cleanup_memory: bool = True
    compact_memory: bool = False


class MaintenanceResponse(BaseModel):
    app: str
    version: str
    status: str
    cleanup_report: Optional[dict] = None
    compaction_report: Optional[dict] = None


class TranscriptRecordResponse(BaseModel):
    transcript_id: str
    session_id: str
    turn_index: int
    workspace_id: str
    persona_id: str
    persona_display_name: Optional[str] = None
    model_alias: Optional[str] = None
    model_name: Optional[str] = None
    model_tier: Optional[str] = None
    route_reason: Optional[str] = None
    user_text: str
    assistant_text: str
    created_at: str
    audio_input_ref: Optional[str] = None
    audio_output_ref: Optional[str] = None
    audio_output_url: Optional[str] = None
    metadata: dict = Field(default_factory=dict)


class TranscriptListResponse(BaseModel):
    app: str
    version: str
    status: str
    session_id: str
    total: int = 0
    items: list[TranscriptRecordResponse] = Field(default_factory=list)


class SessionResetResponse(BaseModel):
    app: str
    version: str
    status: str
    session_id: str
    cleared_in_memory: bool
    cleared_snapshot: bool


class SessionStateResponse(BaseModel):
    app: str
    version: str
    status: str
    session_id: str
    source: str = Field(description="状态来源：in_memory、snapshot 或 absent。")
    exists_in_memory: bool = False
    exists_in_snapshot: bool = False
    workspace_id: Optional[str] = None
    active_persona_id: Optional[str] = None
    active_agent_id: Optional[str] = None
    active_model_alias: Optional[str] = None
    active_model_name: Optional[str] = None
    active_model_tier: Optional[str] = None
    turn_count: int = 0
    transcript_enabled: bool = False
    streaming_enabled: bool = False
    pending_handoff_to_main: bool = False
    last_route_reason: Optional[str] = None
    last_user_text: Optional[str] = None
    last_transcript_id: Optional[str] = None
    last_audio_input_ref: Optional[str] = None
    last_audio_output_ref: Optional[str] = None
    last_audio_output_url: Optional[str] = None


class TranscriptDeleteResponse(BaseModel):
    app: str
    version: str
    status: str
    session_id: str
    deleted_count: int = 0
