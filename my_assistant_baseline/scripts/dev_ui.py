from __future__ import annotations

import json
from typing import Any

import gradio as gr
import requests

BASE_URL = "http://127.0.0.1:8000"


def api_get(path: str, **params: Any) -> Any:
    resp = requests.get(f"{BASE_URL}{path}", params=params, timeout=30)
    resp.raise_for_status()
    return resp.json()


def api_post(path: str, payload: dict[str, Any]) -> Any:
    resp = requests.post(f"{BASE_URL}{path}", json=payload, timeout=60)
    resp.raise_for_status()
    return resp.json()


def load_persona_choices() -> list[str]:
    try:
        data = api_get("/personas")
        return [p["persona_id"] for p in data.get("personas", [])]
    except Exception:
        return ["core", "omniscient"]


def send_chat(message: str, session_id: str, persona_id: str, workspace_id: str, remember: bool, auto_candidate: bool) -> tuple[str, str]:
    payload = {
        "message": message,
        "session_id": session_id,
        "persona_id": persona_id,
        "workspace_id": workspace_id,
        "remember": remember,
        "auto_candidate": auto_candidate,
    }
    result = api_post("/chat", payload)
    reply = result.get("reply", "")
    summary = {
        "persona_display_name": result.get("persona_display_name"),
        "voice_profile_id": result.get("voice_profile_id"),
        "memory_items_used": result.get("memory_items_used"),
        "memory_write_outcome": result.get("memory_write_outcome"),
        "memory_kind": result.get("memory_kind"),
        "memory_layer": result.get("memory_layer"),
        "memory_scope": result.get("memory_scope"),
        "candidate_captured": result.get("candidate_captured"),
        "candidate_promoted": result.get("candidate_promoted"),
        "candidate_memory_id": result.get("candidate_memory_id"),
    }
    return reply, json.dumps(summary, ensure_ascii=False, indent=2)


def get_memory_status() -> str:
    return json.dumps(api_get("/memory/status"), ensure_ascii=False, indent=2)


def get_candidates(persona_id: str) -> list[list[Any]]:
    data = api_get("/memory/candidates", persona_id=persona_id if persona_id else None)
    rows = []
    for rec in data.get("candidates", []):
        rows.append([
            rec.get("memory_id"),
            rec.get("kind"),
            rec.get("scope"),
            rec.get("persona_id"),
            rec.get("candidate_hits"),
            rec.get("content"),
        ])
    return rows


def review_candidate(memory_id: str, action: str, reason: str) -> str:
    payload = {"memory_id": memory_id, "action": action, "reason": reason or None}
    return json.dumps(api_post("/memory/candidates/review", payload), ensure_ascii=False, indent=2)


def get_personas() -> str:
    return json.dumps(api_get("/personas"), ensure_ascii=False, indent=2)


def get_persona_detail(persona_id: str) -> str:
    return json.dumps(api_get(f"/personas/{persona_id}"), ensure_ascii=False, indent=2)


def run_maintenance(cleanup_memory: bool, compact_memory: bool) -> str:
    payload = {"cleanup_memory": cleanup_memory, "compact_memory": compact_memory}
    return json.dumps(api_post("/maintenance/run", payload), ensure_ascii=False, indent=2)


with gr.Blocks(title="my_assistant Dev UI") as demo:
    gr.Markdown("# my_assistant Dev UI\n用于本地调试 chat / candidate / persona / maintenance。")
    persona_choices = load_persona_choices()

    with gr.Tab("Chat"):
        with gr.Row():
            message = gr.Textbox(label="Message", lines=4, placeholder="输入一句话进行测试")
        with gr.Row():
            session_id = gr.Textbox(label="Session ID", value="dev-ui-session")
            persona_id = gr.Dropdown(label="Persona", choices=persona_choices, value=persona_choices[0] if persona_choices else "core")
            workspace_id = gr.Textbox(label="Workspace ID", value="default")
        with gr.Row():
            remember = gr.Checkbox(label="Remember", value=False)
            auto_candidate = gr.Checkbox(label="Auto Candidate", value=True)
        send_btn = gr.Button("Send")
        reply = gr.Textbox(label="Reply", lines=8)
        chat_meta = gr.Code(label="Result Meta", language="json")
        send_btn.click(send_chat, inputs=[message, session_id, persona_id, workspace_id, remember, auto_candidate], outputs=[reply, chat_meta])

    with gr.Tab("Memory Status"):
        refresh_status_btn = gr.Button("Refresh")
        memory_status = gr.Code(label="/memory/status", language="json")
        refresh_status_btn.click(get_memory_status, outputs=memory_status)

    with gr.Tab("Candidates"):
        candidate_persona = gr.Dropdown(label="Persona Filter", choices=[""] + persona_choices, value="")
        refresh_candidates_btn = gr.Button("Refresh Candidates")
        candidates_df = gr.Dataframe(headers=["memory_id", "kind", "scope", "persona_id", "hits", "content"], wrap=True)
        refresh_candidates_btn.click(get_candidates, inputs=[candidate_persona], outputs=candidates_df)
        with gr.Row():
            review_id = gr.Textbox(label="Candidate Memory ID")
            review_action = gr.Dropdown(label="Action", choices=["promote", "reject"], value="promote")
            review_reason = gr.Textbox(label="Reason", value="")
        review_btn = gr.Button("Submit Review")
        review_result = gr.Code(label="Review Result", language="json")
        review_btn.click(review_candidate, inputs=[review_id, review_action, review_reason], outputs=review_result)

    with gr.Tab("Personas"):
        refresh_personas_btn = gr.Button("Refresh Personas")
        personas_json = gr.Code(label="/personas", language="json")
        refresh_personas_btn.click(get_personas, outputs=personas_json)
        persona_detail_id = gr.Dropdown(label="Persona Detail", choices=persona_choices, value=persona_choices[0] if persona_choices else "core")
        persona_detail_btn = gr.Button("Load Persona Detail")
        persona_detail_json = gr.Code(label="Persona Detail", language="json")
        persona_detail_btn.click(get_persona_detail, inputs=[persona_detail_id], outputs=persona_detail_json)

    with gr.Tab("Maintenance"):
        cleanup_memory = gr.Checkbox(label="Cleanup Memory", value=True)
        compact_memory = gr.Checkbox(label="Compact Memory", value=False)
        run_btn = gr.Button("Run Maintenance")
        maintenance_result = gr.Code(label="Maintenance Result", language="json")
        run_btn.click(run_maintenance, inputs=[cleanup_memory, compact_memory], outputs=maintenance_result)


def main() -> None:
    demo.launch(server_name="127.0.0.1", server_port=7860, inbrowser=True)


if __name__ == "__main__":
    main()
