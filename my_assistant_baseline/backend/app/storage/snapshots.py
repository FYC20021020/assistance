from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from backend.app.schemas.core import SnapshotRecord


class SnapshotStore:
    def __init__(self, snapshot_dir: str | Path) -> None:
        self.snapshot_dir = Path(snapshot_dir)
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def save(self, snapshot: SnapshotRecord) -> Path:
        scope_dir = self.snapshot_dir / snapshot.scope
        scope_dir.mkdir(parents=True, exist_ok=True)
        path = scope_dir / f"{snapshot.key}.json"
        with path.open("w", encoding="utf-8") as f:
            json.dump(snapshot.model_dump(mode="json"), f, ensure_ascii=False, indent=2)
        return path

    def load(self, scope: str, key: str) -> Optional[SnapshotRecord]:
        path = self.snapshot_dir / scope / f"{key}.json"
        if not path.exists():
            return None
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return SnapshotRecord(**data)