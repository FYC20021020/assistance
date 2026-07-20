from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from backend.app.persona.profile import PersonaProfile, VoiceProfile


class PersonaRegistry:
    def __init__(self, persona_dir: str | Path, voice_dir: str | Path | None = None) -> None:
        self.persona_dir = Path(persona_dir)
        self.persona_dir.mkdir(parents=True, exist_ok=True)
        self.voice_dir = Path(voice_dir) if voice_dir is not None else None
        if self.voice_dir is not None:
            self.voice_dir.mkdir(parents=True, exist_ok=True)

    def list_profiles(self) -> list[PersonaProfile]:
        profiles: list[PersonaProfile] = []
        for path in sorted(self.persona_dir.glob("*.json")):
            profiles.append(self._load_profile_from_path(path))
        return profiles

    def get_profile(self, persona_id: str) -> PersonaProfile:
        path = self.persona_dir / f"{persona_id}.json"
        if not path.exists():
            path = self.persona_dir / "core.json"
        return self._load_profile_from_path(path)

    def save_profile(self, profile: PersonaProfile) -> Path:
        path = self.persona_dir / f"{profile.persona_id}.json"
        path.write_text(json.dumps(profile.model_dump(mode="json"), ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def get_voice_profile(self, voice_profile_id: str) -> Optional[VoiceProfile]:
        if self.voice_dir is None:
            return None
        path = self.voice_dir / f"{voice_profile_id}.json"
        if not path.exists():
            return None
        return VoiceProfile(**json.loads(path.read_text(encoding="utf-8")))

    def _load_profile_from_path(self, path: Path) -> PersonaProfile:
        raw = json.loads(path.read_text(encoding="utf-8"))
        profile = PersonaProfile(**raw)

        if profile.voice_profile is not None and profile.voice_profile.voice_profile_id:
            external_voice = self.get_voice_profile(profile.voice_profile.voice_profile_id)
            if external_voice is not None:
                profile.voice_profile = external_voice

        return profile
