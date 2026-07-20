from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

import backend.app.main as main_module
from backend.app.core.reply_variation import _sentence_bucket  # type: ignore


def _default_cases(persona_id: str) -> list[str]:
    pid = (persona_id or "core").strip().lower()
    if pid == "companion_main":
        return [
            "你好啊",
            "你怎么样了",
            "刚才你好像有点怪怪的",
            "我有点烦，陪我聊会儿",
            "你别那么模板",
        ]
    if pid == "omniscient":
        return ["你好", "你还好吗", "我有点烦", "刚才那句有点别扭"]
    return ["你好", "你怎么样了", "帮我看看这个设计", "刚才那句不自然"]


def _tail_bucket(text: str) -> str | None:
    parts = [part.strip() for part in re.findall(r"[^。！？!?]+[。！？!?]?", text or "") if part.strip()]
    if not parts:
        return None
    return _sentence_bucket(parts[-1])


def main() -> int:
    parser = argparse.ArgumentParser(description="人格健康检查脚本（3.8.6：基线 + 反重复检查）")
    parser.add_argument("--persona", default="companion_main", help="要检查的人格 ID")
    parser.add_argument("--session-id", default="persona-smoke", help="测试 session_id")
    parser.add_argument("--workspace-id", default="default", help="测试 workspace_id")
    parser.add_argument("--prefer-low-latency", action="store_true", help="以低延迟偏好运行")
    parser.add_argument("--cases-file", default=None, help="可选。逐行一条输入语料")
    parser.add_argument("--output", default=None, help="可选。将结果写到 JSON 文件")
    parser.add_argument("--same-session", action="store_true", help="所有 case 复用同一个 session，用于观察连续性与反重复")
    args = parser.parse_args()

    cases = _default_cases(args.persona)
    if args.cases_file:
        path = Path(args.cases_file)
        cases = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    main_module._session_states.clear()
    client = TestClient(main_module.app)
    results: list[dict] = []
    repeated_tail_hits = 0
    last_tail_bucket: str | None = None

    for idx, message in enumerate(cases, start=1):
        session_id = args.session_id if args.same_session else f"{args.session_id}-{idx}"
        resp = client.post(
            "/chat",
            json={
                "message": message,
                "session_id": session_id,
                "persona_id": args.persona,
                "workspace_id": args.workspace_id,
                "enable_transcript": True,
                "prefer_low_latency": bool(args.prefer_low_latency),
                "reset_session": (idx == 1) if args.same_session else True,
                "resume_session": bool(args.same_session),
            },
        )
        item = {"message": message, "status_code": resp.status_code}
        if resp.headers.get("content-type", "").startswith("application/json"):
            payload = resp.json()
            tail_bucket = _tail_bucket(payload.get("reply", ""))
            repeated_tail = bool(tail_bucket and tail_bucket == last_tail_bucket)
            if repeated_tail:
                repeated_tail_hits += 1
            item.update(
                {
                    "reply": payload.get("reply"),
                    "model_alias": payload.get("model_alias"),
                    "model_name": payload.get("model_name"),
                    "model_tier": payload.get("model_tier"),
                    "route_reason": payload.get("route_reason"),
                    "triggered_by": payload.get("triggered_by"),
                    "persona_guard": payload.get("persona_guard"),
                    "tail_bucket": tail_bucket,
                    "tail_repeated_vs_prev": repeated_tail,
                }
            )
            last_tail_bucket = tail_bucket
        else:
            item["body"] = resp.text
        results.append(item)

    report = {
        "persona_id": args.persona,
        "case_count": len(cases),
        "prefer_low_latency": bool(args.prefer_low_latency),
        "same_session": bool(args.same_session),
        "repeated_tail_hits": repeated_tail_hits,
        "results": results,
    }

    pretty = json.dumps(report, ensure_ascii=False, indent=2)
    print(pretty)
    if args.output:
        Path(args.output).write_text(pretty + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
