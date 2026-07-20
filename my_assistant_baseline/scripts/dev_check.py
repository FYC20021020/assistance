from __future__ import annotations

import argparse
import json
import sys
from typing import Any

import requests


def print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


class ApiClient:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def get(self, path: str, **params: Any) -> Any:
        resp = requests.get(f"{self.base_url}{path}", params=params, timeout=30)
        resp.raise_for_status()
        return resp.json()

    def post(self, path: str, payload: dict[str, Any]) -> Any:
        resp = requests.post(f"{self.base_url}{path}", json=payload, timeout=60)
        resp.raise_for_status()
        return resp.json()


def cmd_health(client: ApiClient, _: argparse.Namespace) -> None:
    print_json(client.get("/health"))


def cmd_status(client: ApiClient, _: argparse.Namespace) -> None:
    print_json(client.get("/status"))


def cmd_memory_status(client: ApiClient, _: argparse.Namespace) -> None:
    print_json(client.get("/memory/status"))


def cmd_personas(client: ApiClient, _: argparse.Namespace) -> None:
    print_json(client.get("/personas"))


def cmd_persona(client: ApiClient, args: argparse.Namespace) -> None:
    print_json(client.get(f"/personas/{args.persona_id}"))


def cmd_candidates(client: ApiClient, args: argparse.Namespace) -> None:
    params = {}
    if args.persona_id:
        params["persona_id"] = args.persona_id
    print_json(client.get("/memory/candidates", **params))


def cmd_review(client: ApiClient, args: argparse.Namespace) -> None:
    payload = {
        "memory_id": args.memory_id,
        "action": args.action,
        "reason": args.reason,
    }
    print_json(client.post("/memory/candidates/review", payload))


def cmd_chat(client: ApiClient, args: argparse.Namespace) -> None:
    payload = {
        "message": args.msg,
        "session_id": args.session,
        "persona_id": args.persona,
        "workspace_id": args.workspace,
        "model": args.model,
        "remember": args.remember,
        "auto_candidate": not args.no_auto_candidate,
    }
    result = client.post("/chat", payload)
    if args.raw:
        print_json(result)
        return

    print("=" * 72)
    print(f"persona: {result.get('persona_display_name') or result.get('persona_id')}")
    print(f"voice_profile_id: {result.get('voice_profile_id')}")
    print(f"memory_items_used: {result.get('memory_items_used')}")
    print(f"memory_command_detected: {result.get('memory_command_detected')}")
    print(f"memory_write_outcome: {result.get('memory_write_outcome')}")
    print(f"memory_kind: {result.get('memory_kind')}")
    print(f"memory_layer: {result.get('memory_layer')}")
    print(f"memory_scope: {result.get('memory_scope')}")
    print(f"candidate_captured: {result.get('candidate_captured')}")
    print(f"candidate_promoted: {result.get('candidate_promoted')}")
    print(f"candidate_memory_id: {result.get('candidate_memory_id')}")
    print("-" * 72)
    print(result.get("reply", ""))
    print("=" * 72)


def cmd_maintenance(client: ApiClient, args: argparse.Namespace) -> None:
    payload = {
        "cleanup_memory": args.cleanup,
        "compact_memory": args.compact,
    }
    print_json(client.post("/maintenance/run", payload))


def cmd_scenario(client: ApiClient, args: argparse.Namespace) -> None:
    scenarios = {
        "candidate_preference": [
            "我更喜欢中文回答，而且解释尽量详细。",
            "以后默认中文回答，说明尽量完整一点。",
        ],
        "candidate_fact": [
            "我的项目核心是多智能体系统的长期记忆治理。",
            "我现在主要在做多智能体助手里的记忆治理和角色系统。",
        ],
        "explicit_memory_write": [
            "请记住：以后默认中文回答，而且解释要详细。",
        ],
        "omniscient_read": [
            "请总结一下当前所有可见记忆对这个项目的关键影响。",
        ],
    }
    if args.name not in scenarios:
        raise SystemExit(f"unknown scenario: {args.name}")

    persona = args.persona
    if args.name == "omniscient_read" and persona == "core":
        persona = "omniscient"

    for idx, msg in enumerate(scenarios[args.name], start=1):
        print(f"\n### step {idx}: {msg}")
        payload = {
            "message": msg,
            "session_id": args.session,
            "persona_id": persona,
            "workspace_id": args.workspace,
            "model": args.model,
            "remember": args.remember,
            "auto_candidate": not args.no_auto_candidate,
        }
        print_json(client.post("/chat", payload))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Local dev helper for my_assistant backend.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="FastAPI base URL")

    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("health")
    sub.add_parser("status")
    sub.add_parser("memory-status")
    sub.add_parser("personas")

    p = sub.add_parser("persona")
    p.add_argument("persona_id")

    p = sub.add_parser("candidates")
    p.add_argument("--persona-id", default=None)

    p = sub.add_parser("review")
    p.add_argument("--id", dest="memory_id", required=True)
    p.add_argument("--action", choices=["promote", "reject"], required=True)
    p.add_argument("--reason", default=None)

    p = sub.add_parser("chat")
    p.add_argument("--msg", required=True)
    p.add_argument("--session", default="dev-session")
    p.add_argument("--persona", default="core")
    p.add_argument("--workspace", default="default")
    p.add_argument("--model", default=None)
    p.add_argument("--remember", action="store_true")
    p.add_argument("--no-auto-candidate", action="store_true")
    p.add_argument("--raw", action="store_true")

    p = sub.add_parser("maintenance")
    p.add_argument("--cleanup", action="store_true")
    p.add_argument("--compact", action="store_true")

    p = sub.add_parser("scenario")
    p.add_argument("name", choices=["candidate_preference", "candidate_fact", "explicit_memory_write", "omniscient_read"])
    p.add_argument("--session", default="scenario-session")
    p.add_argument("--persona", default="core")
    p.add_argument("--workspace", default="default")
    p.add_argument("--model", default=None)
    p.add_argument("--remember", action="store_true")
    p.add_argument("--no-auto-candidate", action="store_true")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    client = ApiClient(args.base_url)
    try:
        handlers = {
            "health": cmd_health,
            "status": cmd_status,
            "memory-status": cmd_memory_status,
            "personas": cmd_personas,
            "persona": cmd_persona,
            "candidates": cmd_candidates,
            "review": cmd_review,
            "chat": cmd_chat,
            "maintenance": cmd_maintenance,
            "scenario": cmd_scenario,
        }
        handlers[args.command](client, args)
    except requests.HTTPError as e:
        print(f"HTTP error: {e}", file=sys.stderr)
        if e.response is not None:
            try:
                print_json(e.response.json())
            except Exception:
                print(e.response.text, file=sys.stderr)
        raise SystemExit(1)
    except requests.RequestException as e:
        print(f"Request failed: {e}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
