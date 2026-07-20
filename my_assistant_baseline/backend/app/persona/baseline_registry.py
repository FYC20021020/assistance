from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any


@dataclass
class PersonaBaseline:
    persona_id: str
    baseline_version: str
    summary: str
    must_keep_traits: list[str]
    avoid_patterns: list[str]
    generic_fallbacks: list[str]
    intent_expectations: dict[str, list[str]]

    def to_public_dict(self) -> dict[str, Any]:
        return asdict(self)


class PersonaBaselineRegistry:
    def __init__(self, persona_dir: str | Path) -> None:
        self.persona_dir = Path(persona_dir)
        self.baseline_dir = self.persona_dir / "baselines"
        self.baseline_dir.mkdir(parents=True, exist_ok=True)

    def get_baseline(self, persona_id: str) -> PersonaBaseline | None:
        pid = (persona_id or "").strip() or "core"
        path = self.baseline_dir / f"{pid}_baseline.json"
        if not path.exists():
            return None
        raw = json.loads(path.read_text(encoding="utf-8"))
        return PersonaBaseline(**raw)

    def list_baselines(self) -> list[PersonaBaseline]:
        items: list[PersonaBaseline] = []
        for path in sorted(self.baseline_dir.glob("*_baseline.json")):
            raw = json.loads(path.read_text(encoding="utf-8"))
            items.append(PersonaBaseline(**raw))
        return items

    def save_baseline(self, baseline: PersonaBaseline) -> Path:
        path = self.baseline_dir / f"{baseline.persona_id}_baseline.json"
        path.write_text(json.dumps(asdict(baseline), ensure_ascii=False, indent=2), encoding="utf-8")
        return path
