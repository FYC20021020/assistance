from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.config import MEMORY_DIR  # noqa: E402
from backend.app.memory.cleanup import MemoryCleanup  # noqa: E402
from backend.app.memory.compactor import MemoryCompactor  # noqa: E402
from backend.app.memory.classifier import MemoryClassifier  # noqa: E402
from backend.app.memory.manager import MemoryManager  # noqa: E402
from backend.app.memory.writer import MemoryWriter  # noqa: E402
from backend.app.governance.policy_engine import PolicyEngine  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local memory lifecycle maintenance.")
    parser.add_argument("--cleanup-memory", action="store_true", help="Archive stale/expired memory and prune old terminal records.")
    parser.add_argument("--compact-memory", action="store_true", help="Deduplicate active memory records.")
    parser.add_argument("--status", action="store_true", help="Print current memory lifecycle status.")
    args = parser.parse_args()

    policy = PolicyEngine()
    writer = MemoryWriter(memory_dir=MEMORY_DIR, policy_engine=policy)
    compactor = MemoryCompactor(memory_dir=MEMORY_DIR)
    manager = MemoryManager(memory_writer=writer, classifier=MemoryClassifier(), compactor=compactor)
    cleanup = MemoryCleanup(memory_dir=MEMORY_DIR)

    result: dict[str, object] = {}
    if args.status or (not args.cleanup_memory and not args.compact_memory):
        result["status"] = manager.status_summary()
    if args.cleanup_memory:
        result["cleanup"] = cleanup.run().model_dump(mode="json")
    if args.compact_memory:
        result["compaction"] = compactor.run().model_dump(mode="json")

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
