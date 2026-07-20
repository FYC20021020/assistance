from __future__ import annotations

import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent
RUNTIME_DIR = PROJECT_ROOT / "runtime"
RUNTIME_CONFIG_DIR = RUNTIME_DIR / "configs"
STATIC_DATA_DIR = PROJECT_ROOT / "data"
BACKEND_DATA_DIR = PROJECT_ROOT / "backend" / "data"


def _first_existing(candidates: list[Path]) -> Path | None:
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _first_populated_json_dir(candidates: list[Path]) -> Path | None:
    for candidate in candidates:
        if candidate.exists() and any(candidate.glob("*.json")):
            return candidate
    return None


def _resolve_runtime_data_root() -> Path:
    env_dir = os.getenv("APP_DATA_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return (PROJECT_ROOT / ".runtime_data").resolve()


def _resolve_asset_dir(name: str) -> Path:
    candidates = [
        STATIC_DATA_DIR / name,
        BACKEND_DATA_DIR / name,
        BASE_DIR / "data" / name,
    ]
    populated = _first_populated_json_dir(candidates)
    if populated is not None:
        return populated
    existing = _first_existing(candidates)
    return existing or candidates[0]


DATA_DIR = _resolve_runtime_data_root()
LOG_DIR = DATA_DIR / "logs"
SNAPSHOT_DIR = DATA_DIR / "snapshots"
MEMORY_DIR = DATA_DIR / "memory"
PERSONA_DIR = _resolve_asset_dir("personas")
VOICE_DIR = _resolve_asset_dir("voices")
TRANSCRIPT_DIR = DATA_DIR / "transcripts"
AUDIO_INPUT_DIR = DATA_DIR / "audio_input"
AUDIO_OUTPUT_DIR = DATA_DIR / "audio_output"
MODELS_CONFIG_PATH = RUNTIME_CONFIG_DIR / "models.yaml"
GLOSSARY_CONFIG_PATH = RUNTIME_CONFIG_DIR / "glossary.yaml"
VOICE_CONFIG_PATH = RUNTIME_CONFIG_DIR / "voice.yaml"
VOICE_INGRESS_CONFIG_PATH = RUNTIME_CONFIG_DIR / "voice_ingress.yaml"

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/api")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:8b")
FAST_MODEL_NAME = os.getenv("FAST_MODEL_NAME", "qwen3:4b")
MAIN_MODEL_NAME = os.getenv("MAIN_MODEL_NAME", OLLAMA_MODEL)
DEFAULT_MODEL_ALIAS = os.getenv("DEFAULT_MODEL_ALIAS", "fast_persona")
OLLAMA_KEEP_ALIVE = os.getenv("OLLAMA_KEEP_ALIVE", "30m")

STT_ENGINE = os.getenv("STT_ENGINE", "auto")
STT_MODEL_NAME = os.getenv("STT_MODEL_NAME", "small")
STT_LANGUAGE = os.getenv("STT_LANGUAGE", "zh")
STT_DEVICE = os.getenv("STT_DEVICE", "auto")
STT_COMPUTE_TYPE = os.getenv("STT_COMPUTE_TYPE", "int8")

APP_NAME = "Personal Core Assistant v3-min"
APP_VERSION = "0.3.9.1-pre1"

TURN_STATE_PARSER_MODE = os.getenv("TURN_STATE_PARSER_MODE", "heuristic")
TURN_STATE_PARSER_MODEL_ALIAS = os.getenv("TURN_STATE_PARSER_MODEL_ALIAS", "main_assistant")
