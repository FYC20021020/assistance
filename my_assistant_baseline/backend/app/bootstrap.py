from __future__ import annotations

from backend.app.config import (
    AUDIO_INPUT_DIR,
    AUDIO_OUTPUT_DIR,
    DATA_DIR,
    LOG_DIR,
    MEMORY_DIR,
    PERSONA_DIR,
    RUNTIME_CONFIG_DIR,
    SNAPSHOT_DIR,
    TRANSCRIPT_DIR,
    VOICE_DIR,
)


def bootstrap_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    PERSONA_DIR.mkdir(parents=True, exist_ok=True)
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)
    AUDIO_INPUT_DIR.mkdir(parents=True, exist_ok=True)
    AUDIO_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    RUNTIME_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
