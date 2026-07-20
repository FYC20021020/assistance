from __future__ import annotations

import io
import math
import os
import struct
import tempfile
import threading
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class TTSResult:
    audio_bytes: bytes
    audio_ref: str | None = None
    engine: str = "tone_stub"
    model_name: str | None = None
    mime_type: str = "audio/wav"
    duration_ms: int | None = None
    voice_profile_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class TTSConfig:
    engine_name: str = "auto"
    voice_profile_id: str | None = None
    speech_rate: int = 180
    sample_rate: int = 22050
    chunk_bytes: int = 16384


class TTSAdapter:
    """
    P3.8.7: TTS 适配层。

    当前支持：
    - auto: 优先 pyttsx3，本地不可用时回退 tone_stub
    - pyttsx3/local: 使用系统本地语音引擎（Windows 通常走 SAPI5），并按 voice_profile 做基础映射
    - tone_stub: 生成可播放的 WAV 占位音频，用于兜底 transport 链路

    关键调整：
    - runtime_status 明确区分 configured/effective，避免把降级路径误判成“正常可用”
    - pyttsx3 合成走串行锁，减少本地引擎并发时的随机失败
    - fallback 原因写入 metadata，便于 /doctor、event log 和 transcript 诊断
    """

    def __init__(self, config: TTSConfig | None = None) -> None:
        self.config = config or TTSConfig()
        self.engine_name = (self.config.engine_name or "auto").strip().lower()
        self._synth_lock = threading.Lock()

    @classmethod
    def from_yaml(cls, path: str | Path) -> "TTSAdapter":
        cfg_path = Path(path)
        if not cfg_path.exists():
            return cls()
        raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        tts_cfg = raw.get("tts") or {}
        return cls(
            TTSConfig(
                engine_name=tts_cfg.get("engine", "auto"),
                voice_profile_id=tts_cfg.get("voice_profile_id"),
                speech_rate=int(tts_cfg.get("speech_rate", 180)),
                sample_rate=int(tts_cfg.get("sample_rate", 22050)),
                chunk_bytes=int(tts_cfg.get("chunk_bytes", 16384)),
            )
        )

    def runtime_status(self) -> dict[str, str | bool | int | None]:
        pyttsx3_available = self._is_pyttsx3_available()
        effective = self._resolve_engine(pyttsx3_available=pyttsx3_available)
        requested = (self.engine_name or "auto").strip().lower()
        requested_local_voice = requested in {"auto", "pyttsx3", "local", "sapi5"}
        configured_engine_available = (
            pyttsx3_available if requested in {"pyttsx3", "local", "sapi5"}
            else requested in {"auto", "tone_stub", "none", ""}
        )
        fallback_active = effective == "tone_stub" and requested_local_voice and not pyttsx3_available
        degraded = requested in {"pyttsx3", "local", "sapi5"} and not pyttsx3_available
        if degraded:
            note = "pyttsx3 configured but unavailable; current voice output has fallen back to tone_stub"
        elif fallback_active:
            note = "auto mode fell back to tone_stub because pyttsx3 is unavailable"
        elif effective == "tone_stub":
            note = "tone_stub is active by configuration"
        elif effective == "none":
            note = "TTS is disabled because input text is empty"
        else:
            note = "ok"
        return {
            "configured_engine": self.engine_name,
            "effective_engine": effective,
            "pyttsx3_available": pyttsx3_available,
            "configured_engine_available": configured_engine_available,
            "effective_engine_available": effective in {"pyttsx3", "tone_stub", "none"},
            "fallback_active": fallback_active,
            "degraded": degraded,
            "voice_profile_id": self.config.voice_profile_id,
            "speech_rate": self.config.speech_rate,
            "sample_rate": self.config.sample_rate,
            "chunk_bytes": self.config.chunk_bytes,
            "note": note,
        }

    def synthesize(
        self,
        text: str,
        *,
        audio_output_dir: str | Path,
        session_id: str,
        turn_index: int,
        voice_profile_id: str | None = None,
        speech_style: dict[str, Any] | None = None,
    ) -> TTSResult:
        content = (text or "").strip()
        if not content:
            return TTSResult(audio_bytes=b"", audio_ref=None, engine="none", duration_ms=0, voice_profile_id=voice_profile_id)

        output_dir = Path(audio_output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        target = output_dir / f"{session_id}_turn{turn_index}.wav"

        pyttsx3_available = self._is_pyttsx3_available()
        effective_engine = self._resolve_engine(pyttsx3_available=pyttsx3_available)
        selected_voice = voice_profile_id or self.config.voice_profile_id
        requested_engine = (self.engine_name or "auto").strip().lower()
        base_meta = {
            "configured_engine": requested_engine,
            "selected_voice_profile_id": selected_voice,
            "speech_style": speech_style or {},
        }

        if effective_engine == "pyttsx3":
            try:
                with self._synth_lock:
                    audio_bytes, meta = self._synthesize_pyttsx3(
                        content,
                        target=target,
                        voice_profile_id=selected_voice,
                        speech_style=speech_style,
                    )
                duration_ms = self._guess_wav_duration_ms(audio_bytes)
                return TTSResult(
                    audio_bytes=audio_bytes,
                    audio_ref=str(target),
                    engine="pyttsx3",
                    model_name="pyttsx3",
                    mime_type="audio/wav",
                    duration_ms=duration_ms,
                    voice_profile_id=selected_voice,
                    metadata={
                        **base_meta,
                        "fallback_active": False,
                        **meta,
                    },
                )
            except Exception as exc:
                fallback_meta = {
                    **base_meta,
                    "fallback_active": True,
                    "fallback_reason": f"pyttsx3_failed: {type(exc).__name__}: {exc}",
                }
        else:
            reason = None
            if requested_engine in {"pyttsx3", "local", "sapi5"} and not pyttsx3_available:
                reason = "pyttsx3_unavailable"
            elif requested_engine == "auto" and not pyttsx3_available:
                reason = "auto_fell_back_because_pyttsx3_unavailable"
            elif requested_engine == "tone_stub":
                reason = "tone_stub_configured"
            fallback_meta = {
                **base_meta,
                "fallback_active": effective_engine == "tone_stub",
                "fallback_reason": reason,
            }

        audio_bytes = self._synthesize_tone_stub(content, sample_rate=self.config.sample_rate, speech_style=speech_style)
        target.write_bytes(audio_bytes)
        duration_ms = self._guess_wav_duration_ms(audio_bytes)
        return TTSResult(
            audio_bytes=audio_bytes,
            audio_ref=str(target),
            engine="tone_stub",
            model_name="tone_stub",
            mime_type="audio/wav",
            duration_ms=duration_ms,
            voice_profile_id=selected_voice,
            metadata=fallback_meta,
        )

    @staticmethod
    def chunk_audio(audio_bytes: bytes, *, chunk_bytes: int) -> list[bytes]:
        if not audio_bytes:
            return []
        return [audio_bytes[i : i + chunk_bytes] for i in range(0, len(audio_bytes), chunk_bytes)]

    def _resolve_engine(self, *, pyttsx3_available: bool | None = None) -> str:
        available = self._is_pyttsx3_available() if pyttsx3_available is None else pyttsx3_available
        requested = (self.engine_name or "auto").strip().lower()
        if requested == "auto":
            return "pyttsx3" if available else "tone_stub"
        if requested in {"pyttsx3", "local", "sapi5"}:
            return "pyttsx3" if available else "tone_stub"
        return requested or "tone_stub"

    def _voice_profile_defaults(
        self,
        *,
        voice_profile_id: str | None,
        speech_style: dict[str, Any] | None,
    ) -> dict[str, Any]:
        profile_key = (voice_profile_id or self.config.voice_profile_id or "").strip().lower()
        style = speech_style or {}
        pace = float(style.get("pace", 1.0) or 1.0)
        warmth = float(style.get("warmth", 0.5) or 0.5)

        defaults: dict[str, Any] = {
            "rate": self.config.speech_rate,
            "volume": 1.0,
            "preferred_gender": None,
            "preferred_locales": ["zh", "chinese"],
            "preferred_keywords": [],
        }

        if "companion_main" in profile_key:
            defaults.update(
                {
                    "rate": 188,
                    "volume": 0.98,
                    "preferred_gender": "female",
                    "preferred_keywords": ["huihui", "xiaoxiao", "tingting", "zira", "female", "woman"],
                }
            )
        elif "omniscient" in profile_key:
            defaults.update(
                {
                    "rate": 168,
                    "volume": 0.96,
                    "preferred_gender": "female",
                    "preferred_keywords": ["xiaoyi", "xiaoxiao", "zira", "female", "soft"],
                }
            )
        elif "core" in profile_key:
            defaults.update(
                {
                    "rate": 178,
                    "volume": 0.98,
                    "preferred_gender": None,
                    "preferred_keywords": ["zh", "chinese", "huihui", "david", "zira"],
                }
            )

        defaults["rate"] = int(max(135, min(225, defaults["rate"] * pace)))
        defaults["volume"] = round(max(0.78, min(1.0, defaults["volume"] * (0.92 + warmth * 0.12))), 2)
        return defaults

    @staticmethod
    def _voice_descriptor(voice: Any) -> str:
        parts: list[str] = []
        for attr in ("id", "name", "gender", "age"):
            value = getattr(voice, attr, None)
            if value:
                parts.append(str(value))
        languages = getattr(voice, "languages", None) or []
        normalized_langs: list[str] = []
        for item in languages:
            if isinstance(item, bytes):
                try:
                    normalized_langs.append(item.decode("utf-8", errors="ignore"))
                except Exception:
                    normalized_langs.append(repr(item))
            else:
                normalized_langs.append(str(item))
        parts.extend(normalized_langs)
        return " ".join(parts).lower()

    def _select_pyttsx3_voice(self, engine: Any, *, voice_profile_id: str | None, speech_style: dict[str, Any] | None) -> Any | None:
        try:
            voices = list(engine.getProperty("voices") or [])
        except Exception:
            voices = []
        if not voices:
            return None

        prefs = self._voice_profile_defaults(voice_profile_id=voice_profile_id, speech_style=speech_style)
        preferred_gender = prefs.get("preferred_gender")
        preferred_locales = prefs.get("preferred_locales") or []
        preferred_keywords = prefs.get("preferred_keywords") or []

        female_tokens = {"female", "zira", "woman", "girl", "huihui", "xiaoxiao", "tingting", "anna", "aria"}
        male_tokens = {"male", "david", "man", "boy", "george"}

        scored: list[tuple[float, Any]] = []
        for voice in voices:
            label = self._voice_descriptor(voice)
            score = 0.0
            if preferred_gender == "female" and any(token in label for token in female_tokens):
                score += 8.0
            elif preferred_gender == "male" and any(token in label for token in male_tokens):
                score += 8.0
            for locale in preferred_locales:
                if locale and locale in label:
                    score += 4.0
                    break
            for keyword in preferred_keywords:
                if keyword and keyword in label:
                    score += 2.0
            if "microsoft" in label:
                score += 0.6
            if "desktop" in label:
                score += 0.2
            scored.append((score, voice))

        scored.sort(key=lambda item: item[0], reverse=True)
        return scored[0][1] if scored else voices[0]

    def _synthesize_pyttsx3(
        self,
        text: str,
        *,
        target: Path,
        voice_profile_id: str | None,
        speech_style: dict[str, Any] | None,
    ) -> tuple[bytes, dict[str, Any]]:
        try:
            import pyttsx3  # type: ignore
        except Exception as e:  # pragma: no cover - 依赖本地环境
            raise RuntimeError("pyttsx3 is not installed") from e

        engine = pyttsx3.init()
        prefs = self._voice_profile_defaults(voice_profile_id=voice_profile_id, speech_style=speech_style)
        selected_voice = self._select_pyttsx3_voice(
            engine,
            voice_profile_id=voice_profile_id,
            speech_style=speech_style,
        )
        if selected_voice is not None:
            try:
                engine.setProperty("voice", getattr(selected_voice, "id"))
            except Exception:
                pass
        try:
            engine.setProperty("rate", int(prefs.get("rate", self.config.speech_rate)))
        except Exception:
            pass
        try:
            engine.setProperty("volume", float(prefs.get("volume", 1.0)))
        except Exception:
            pass

        fd, temp_name = tempfile.mkstemp(prefix="tts_", suffix=".wav")
        os.close(fd)
        temp_path = Path(temp_name)
        try:
            engine.save_to_file(text, str(temp_path))
            engine.runAndWait()
            if not temp_path.exists():
                raise RuntimeError("pyttsx3 did not produce output file")
            audio_bytes = temp_path.read_bytes()
            if not audio_bytes:
                raise RuntimeError("pyttsx3 produced empty output")
            target.write_bytes(audio_bytes)
            return audio_bytes, {
                "selected_voice_id": getattr(selected_voice, "id", None) if selected_voice is not None else None,
                "selected_voice_name": getattr(selected_voice, "name", None) if selected_voice is not None else None,
                "configured_rate": int(prefs.get("rate", self.config.speech_rate)),
                "configured_volume": float(prefs.get("volume", 1.0)),
            }
        finally:
            try:
                temp_path.unlink(missing_ok=True)
            except Exception:
                pass
            try:
                engine.stop()
            except Exception:
                pass

    @staticmethod
    def _synthesize_tone_stub(text: str, *, sample_rate: int, speech_style: dict[str, Any] | None = None) -> bytes:
        style = speech_style or {}
        amplitude = int(8000 * max(0.75, min(1.25, 0.8 + float(style.get("intensity", 0.0)) * 0.5)))
        pace = max(0.85, min(1.2, float(style.get("pace", 1.0))))
        pitch = max(0.85, min(1.2, float(style.get("pitch", 1.0))))
        char_ms = max(38, int(55 / pace))
        silence_ms = max(8, int(15 / pace))
        frames: list[int] = []
        for idx, _ch in enumerate(text[:120]):
            freq = int((520 + (idx % 5) * 80) * pitch)
            tone_samples = int(sample_rate * (char_ms / 1000.0))
            silence_samples = int(sample_rate * (silence_ms / 1000.0))
            for i in range(tone_samples):
                val = int(amplitude * math.sin(2 * math.pi * freq * i / sample_rate))
                frames.append(val)
            for _ in range(silence_samples):
                frames.append(0)

        if not frames:
            frames = [0] * int(sample_rate * 0.15)

        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(b"".join(struct.pack("<h", sample) for sample in frames))
        return buffer.getvalue()

    @staticmethod
    def _guess_wav_duration_ms(audio_bytes: bytes) -> int | None:
        try:
            with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate() or 1
                return int(frames / rate * 1000)
        except Exception:
            return None

    @staticmethod
    def _is_pyttsx3_available() -> bool:
        try:
            import pyttsx3  # type: ignore  # noqa: F401
            return True
        except Exception:
            return False
