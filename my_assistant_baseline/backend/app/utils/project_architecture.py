from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Iterable

PROJECT_ROOT = Path(__file__).resolve().parents[3]
APP_ROOT = PROJECT_ROOT / "backend" / "app"

TOP_LEVEL_PRIORITY = [
    "main.py",
    "bootstrap.py",
    "config.py",
    "audio",
    "control",
    "core",
    "governance",
    "memory",
    "models",
    "observability",
    "persona",
    "schemas",
    "storage",
    "utils",
]

KEY_MODULE_HINTS: dict[str, list[str]] = {
    "audio": ["stt_adapter.py", "tts_adapter.py", "voice_ingress.py"],
    "control": ["turn_classifier.py", "continuation.py", "grounding.py", "reply_guard.py"],
    "core": ["orchestrator.py", "router.py", "session_state.py", "task_planner.py"],
    "memory": ["classifier.py", "retriever.py", "writer.py", "manager.py"],
    "models": ["router.py", "ollama_adapter.py"],
    "persona": ["registry.py", "profile.py", "baseline_registry.py"],
    "storage": ["transcript_store.py", "event_log.py", "snapshots.py", "repositories.py"],
    "utils": ["system_checks.py"],
}


def _ordered_names(entries: Iterable[Path]) -> list[str]:
    names = [entry.name for entry in entries if not entry.name.startswith("__pycache__")]
    priority_map = {name: idx for idx, name in enumerate(TOP_LEVEL_PRIORITY)}
    return sorted(names, key=lambda item: (priority_map.get(item, 999), item))


@lru_cache(maxsize=1)
def build_app_tree_snapshot() -> str:
    if not APP_ROOT.exists():
        return "- backend/app 目录不可读；当前无法直接读取本地工程树。"

    top_entries = _ordered_names(APP_ROOT.iterdir())
    lines: list[str] = []
    lines.append("backend/app 真实目录快照（本地仓库扫描结果，仅可引用这里出现的内容）：")
    lines.append("- 顶层条目：" + "、".join(top_entries))

    for module_name, hinted_files in KEY_MODULE_HINTS.items():
        module_path = APP_ROOT / module_name
        if not module_path.exists() or not module_path.is_dir():
            continue
        child_names = [name for name in hinted_files if (module_path / name).exists()]
        if not child_names:
            actual = _ordered_names(module_path.iterdir())[:6]
            child_names = actual
        if child_names:
            lines.append(f"- {module_name}/：" + "、".join(child_names))

    return "\n".join(lines)


@lru_cache(maxsize=1)
def build_role_hints() -> str:
    return (
        "目录职责提示（只作轻量解释辅助，仍以真实目录快照为准）：\n"
        "- audio/：语音输入输出与 ingress 相关\n"
        "- control/：回合分类、续写、grounding、reply guard\n"
        "- core/：orchestrator、router、session state、task planner 等主流程\n"
        "- memory/：记忆分类、检索、写入、治理\n"
        "- models/：模型路由与适配\n"
        "- persona/：人格注册与画像\n"
        "- storage/：transcript、event log、snapshot 等持久化\n"
        "- utils/：系统检查等工具函数"
    )


def should_attach_architecture_snapshot(user_text: str) -> bool:
    normalized = (user_text or "").lower()
    keywords = [
        "文件架构", "项目架构", "目录结构", "项目结构", "backend/app", "文件结构", "仓库结构", "模块结构",
        "哪些文件", "哪些模块", "目录", "架构",
    ]
    return any(keyword in normalized for keyword in keywords)
