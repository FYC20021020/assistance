from __future__ import annotations

import math
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class STTResult:
    text: str
    confidence: float | None = None
    engine: str = "stub"
    model_name: str | None = None
    audio_ref: str | None = None
    language: str | None = None
    duration_ms: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class STTConfig:
    engine_name: str = "auto"
    model_name: str = "small"
    language: str | None = "zh"
    device: str = "auto"
    compute_type: str = "int8"
    beam_size: int = 1
    vad_filter: bool = True
    word_timestamps: bool = False
    low_confidence_threshold: float = 0.55
    medium_confidence_threshold: float = 0.75
    second_pass_model_name: str | None = "medium"
    second_pass_min_confidence: float = 0.45


class STTAdapter:
    """
    P3.2: 真实 STT 接口层。

    支持三种模式：
    - auto: 优先 faster-whisper，失败则回退到 sidecar_text
    - faster_whisper: 真正语音识别
    - sidecar_text: 读取 audio_path 对应的文本旁车文件，方便开发与测试
    - stub: 占位，不做识别
    """

    def __init__(self, config: STTConfig | None = None) -> None:
        self.config = config or STTConfig()
        self.engine_name = self.config.engine_name
        self._faster_whisper_model = None

    @classmethod
    def from_yaml(cls, path: str | Path) -> "STTAdapter":
        cfg_path = Path(path)
        if not cfg_path.exists():
            return cls()
        raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        stt_cfg = raw.get("stt") or raw
        return cls(
            STTConfig(
                engine_name=stt_cfg.get("engine", "auto"),
                model_name=stt_cfg.get("model_name", "small"),
                language=stt_cfg.get("language"),
                device=stt_cfg.get("device", "auto"),
                compute_type=stt_cfg.get("compute_type", "int8"),
                beam_size=int(stt_cfg.get("beam_size", 1)),
                vad_filter=bool(stt_cfg.get("vad_filter", True)),
                word_timestamps=bool(stt_cfg.get("word_timestamps", False)),
                low_confidence_threshold=float(stt_cfg.get("low_confidence_threshold", 0.55)),
                medium_confidence_threshold=float(stt_cfg.get("medium_confidence_threshold", 0.75)),
                second_pass_model_name=stt_cfg.get("second_pass_model_name", "medium"),
                second_pass_min_confidence=float(stt_cfg.get("second_pass_min_confidence", 0.45)),
            )
        )

    def runtime_status(self) -> dict[str, str | bool | None]:
        engine = self.engine_name
        faster_available = self._is_faster_whisper_available()
        effective: str
        engine_ready: bool
        realtime_ready: bool
        note: str | None = None

        if engine == "auto":
            if faster_available:
                effective = "faster_whisper"
                engine_ready = True
                realtime_ready = True
                note = "auto resolved to faster_whisper"
            else:
                effective = "stub"
                engine_ready = False
                realtime_ready = False
                note = (
                    "auto could not resolve to faster_whisper; real-time STT is not ready. "
                    "sidecar_text remains available only for test/dev flows when a sidecar transcript file exists."
                )
        elif engine == "faster_whisper":
            effective = "faster_whisper"
            engine_ready = faster_available
            realtime_ready = faster_available
            if not faster_available:
                note = "faster_whisper engine configured but package is not installed"
        elif engine == "sidecar_text":
            effective = "sidecar_text"
            engine_ready = True
            realtime_ready = False
            note = "sidecar_text is a test/dev mode and is not suitable for real-time STT"
        elif engine == "stub":
            effective = "stub"
            engine_ready = False
            realtime_ready = False
            note = "stub does not perform real speech recognition"
        else:
            effective = engine
            engine_ready = False
            realtime_ready = False
            note = f"unknown STT engine: {engine}"

        return {
            "configured_engine": engine,
            "effective_engine": effective,
            "configured_model": self.config.model_name,
            "faster_whisper_available": faster_available,
            "engine_ready": engine_ready,
            "realtime_ready": realtime_ready,
            "note": note,
        }

    def transcribe(
        self,
        audio_path: str | Path,
        *,
        language: str | None = None,
        prompt: str | None = None,
    ) -> STTResult:
        path = Path(audio_path)
        if not path.exists():
            raise FileNotFoundError(f"audio file not found: {path}")

        effective_engine = self._resolve_engine(path)
        if effective_engine == "stub":
            return STTResult(
                text="",
                confidence=None,
                engine="stub",
                model_name=None,
                audio_ref=str(path),
                language=language or self.config.language,
                duration_ms=self._guess_duration_ms(path),
            )
        if effective_engine == "sidecar_text":
            return self._transcribe_sidecar(path, language=language)
        if effective_engine == "faster_whisper":
            return self._transcribe_faster_whisper(path, language=language, prompt=prompt)
        raise RuntimeError(f"unsupported STT engine: {effective_engine}")

    def _resolve_engine(self, audio_path: Path) -> str:
        if self.engine_name == "auto":
            if self._is_faster_whisper_available():
                return "faster_whisper"
            if self._find_sidecar(audio_path) is not None:
                return "sidecar_text"
            return "stub"
        return self.engine_name

    def _transcribe_sidecar(self, audio_path: Path, *, language: str | None = None) -> STTResult:
        sidecar = self._find_sidecar(audio_path)
        if sidecar is None:
            raise FileNotFoundError(
                f"sidecar transcript not found for audio: {audio_path}. "
                "expected one of: <audio>.txt / <audio>.transcript.txt / <stem>.txt"
            )
        text = sidecar.read_text(encoding="utf-8").strip()
        return STTResult(
            text=text,
            confidence=1.0 if text else 0.0,
            engine="sidecar_text",
            model_name="sidecar_text",
            audio_ref=str(audio_path),
            language=language or self.config.language,
            duration_ms=self._guess_duration_ms(audio_path),
            metadata={"sidecar_path": str(sidecar)},
        )

    def _transcribe_faster_whisper(
        self,
        audio_path: Path,
        *,
        language: str | None = None,
        prompt: str | None = None,
    ) -> STTResult:
        primary = self._transcribe_faster_whisper_once(
            audio_path,
            language=language,
            prompt=prompt,
            model_name=self.config.model_name,
        )
        threshold = float(self.config.second_pass_min_confidence)
        second_model = self.config.second_pass_model_name
        if (
            second_model
            and second_model != self.config.model_name
            and primary.confidence is not None
            and primary.confidence < threshold
        ):
            secondary_prompt = prompt or "以下内容来自实时中文语音助手场景，请尽量按普通话中文口语转写。"
            secondary = self._transcribe_faster_whisper_once(
                audio_path,
                language=language,
                prompt=secondary_prompt,
                model_name=second_model,
            )
            secondary.metadata["second_pass"] = True
            secondary.metadata["first_pass_confidence"] = primary.confidence
            secondary.metadata["first_pass_model_name"] = primary.model_name
            if (secondary.confidence or 0.0) >= (primary.confidence or 0.0):
                secondary.metadata["confidence_band"] = self._confidence_band(secondary.confidence)
                secondary.metadata["needs_confirmation"] = self._needs_confirmation(secondary.confidence, secondary.text)
                return secondary
            primary.metadata["second_pass_attempted"] = True
            primary.metadata["second_pass_model_name"] = second_model
            primary.metadata["second_pass_confidence"] = secondary.confidence
        primary.metadata["confidence_band"] = self._confidence_band(primary.confidence)
        primary.metadata["needs_confirmation"] = self._needs_confirmation(primary.confidence, primary.text)
        return primary

    def _transcribe_faster_whisper_once(
        self,
        audio_path: Path,
        *,
        language: str | None = None,
        prompt: str | None = None,
        model_name: str | None = None,
    ) -> STTResult:
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except Exception as e:  # pragma: no cover - 取决于本地是否安装
            raise RuntimeError(
                "faster-whisper is not installed. Install with: pip install -e .[voice]"
            ) from e

        model_key = model_name or self.config.model_name
        cache = self._faster_whisper_model
        if not isinstance(cache, dict):
            cache = {}
            self._faster_whisper_model = cache
        if model_key not in cache:
            device = self.config.device
            if device == "auto":
                device = "cuda"
            cache[model_key] = WhisperModel(
                model_key,
                device=device,
                compute_type=self.config.compute_type,
            )

        segments, info = cache[model_key].transcribe(
            str(audio_path),
            language=language or self.config.language,
            initial_prompt=prompt,
            beam_size=self.config.beam_size,
            vad_filter=self.config.vad_filter,
            word_timestamps=self.config.word_timestamps,
        )
        segment_list = list(segments)
        text_parts = [seg.text.strip() for seg in segment_list if getattr(seg, "text", "").strip()]
        text = " ".join(text_parts).strip()
        confidence = self._estimate_confidence(segment_list)
        detected_language = getattr(info, "language", None) or language or self.config.language
        duration_ms = self._guess_duration_ms(audio_path)
        return STTResult(
            text=text,
            confidence=confidence,
            engine="faster_whisper",
            model_name=model_key,
            audio_ref=str(audio_path),
            language=detected_language,
            duration_ms=duration_ms,
            metadata={
                "segment_count": len(segment_list),
                "language_probability": getattr(info, "language_probability", None),
            },
        )

    def _confidence_band(self, confidence: float | None) -> str:
        if confidence is None:
            return "unknown"
        if confidence < float(self.config.low_confidence_threshold):
            return "low"
        if confidence < float(self.config.medium_confidence_threshold):
            return "medium"
        return "high"

    def _needs_confirmation(self, confidence: float | None, text: str) -> bool:
        if confidence is None:
            return True
        if confidence >= float(self.config.low_confidence_threshold):
            return False
        normalized = (text or "").strip()
        if not normalized:
            return True
        risky = any(token in normalized for token in ["明天", "今天", "星期", "几点", "安排", "行李", "地址", "电话", "邮箱", "数字"])
        return risky or len(normalized) > 4

    @staticmethod
    def _estimate_confidence(segments: list[Any]) -> float | None:
        if not segments:
            return None
        vals: list[float] = []
        for seg in segments:
            avg_logprob = getattr(seg, "avg_logprob", None)
            if avg_logprob is None:
                continue
            vals.append(max(0.0, min(1.0, math.exp(float(avg_logprob)))))
        if not vals:
            return None
        return round(sum(vals) / len(vals), 4)

    @staticmethod
    def _find_sidecar(audio_path: Path) -> Path | None:
        candidates = [
            Path(str(audio_path) + ".txt"),
            audio_path.with_name(audio_path.name + ".transcript.txt"),
            audio_path.with_suffix(".txt"),
        ]
        for candidate in candidates:
            if candidate.exists():
                return candidate
        return None

    @staticmethod
    def _guess_duration_ms(audio_path: Path) -> int | None:
        if audio_path.suffix.lower() != ".wav":
            return None
        try:
            with wave.open(str(audio_path), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate() or 1
                return int(frames / rate * 1000)
        except Exception:
            return None

    @staticmethod
    def _is_faster_whisper_available() -> bool:
        try:
            import faster_whisper  # type: ignore  # noqa: F401
            return True
        except Exception:
            return False
