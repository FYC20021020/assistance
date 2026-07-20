from __future__ import annotations

import json
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional


def check_dir_writable(path: Path) -> tuple[bool, str]:
    try:
        path.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path, delete=True) as _:
            pass
        return True, "ok"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def check_ollama_available(base_url: str, timeout: int = 3) -> tuple[bool, str]:
    url = base_url.rstrip("/") + "/tags"
    try:
        req = urllib.request.Request(url=url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if 200 <= resp.status < 300:
                return True, f"http_{resp.status}"
            return False, f"http_{resp.status}"
    except urllib.error.HTTPError as e:
        return False, f"http_error_{e.code}"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def count_jsonl_records(path: Path) -> int:
    if not path.exists():
        return 0

    count = 0
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                count += 1
    return count


def read_last_jsonl_record(path: Path) -> Optional[dict[str, Any]]:
    if not path.exists():
        return None

    last_line = None
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                last_line = line.strip()

    if not last_line:
        return None

    try:
        return json.loads(last_line)
    except Exception:
        return None


def check_jsonl_parseable(path: Path) -> tuple[bool, str]:
    if not path.exists():
        return True, "not_created_yet"

    try:
        with path.open("r", encoding="utf-8") as f:
            for idx, line in enumerate(f, start=1):
                if not line.strip():
                    continue
                json.loads(line)
        return True, "ok"
    except Exception as e:
        return False, f"line_parse_failed: {type(e).__name__}: {e}"


def get_latest_session_snapshot_info(snapshot_root: Path) -> dict[str, Optional[str]]:
    session_dir = snapshot_root / "session_runtime"
    if not session_dir.exists():
        return {
            "latest_snapshot_session_id": None,
            "latest_snapshot_base_event_id": None,
            "latest_memory_write_id": None,
        }

    files = sorted(session_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        return {
            "latest_snapshot_session_id": None,
            "latest_snapshot_base_event_id": None,
            "latest_memory_write_id": None,
        }

    latest = files[0]
    try:
        with latest.open("r", encoding="utf-8") as f:
            data = json.load(f)

        state = data.get("state", {}) or {}
        return {
            "latest_snapshot_session_id": latest.stem,
            "latest_snapshot_base_event_id": data.get("base_event_id"),
            "latest_memory_write_id": state.get("last_memory_write_id"),
        }
    except Exception:
        return {
            "latest_snapshot_session_id": latest.stem,
            "latest_snapshot_base_event_id": None,
            "latest_memory_write_id": None,
        }
