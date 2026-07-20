from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from backend.app.core.persona_guard import PersonaGuard, PersonaGuardReport
from backend.app.core.task_guard import TaskGuard, TaskGuardReport
from backend.app.core.task_planner import TaskPlan


@dataclass
class ReplyGuardReport:
    action: str = 'allow'
    severity: str = 'none'
    flags: list[str] = field(default_factory=list)
    task_guard: dict[str, Any] | None = None
    persona_guard: dict[str, Any] | None = None

    def to_public_dict(self) -> dict[str, Any]:
        return {
            'action': self.action,
            'severity': self.severity,
            'flags': list(self.flags),
            'task_guard': self.task_guard,
            'persona_guard': self.persona_guard,
        }


class ReplyGuard:
    def __init__(self, *, task_guard: TaskGuard, persona_guard: PersonaGuard) -> None:
        self.task_guard = task_guard
        self.persona_guard = persona_guard

    @staticmethod
    def _merge_severity(task_report: TaskGuardReport, persona_report: PersonaGuardReport) -> str:
        order = ['none', 'low', 'medium', 'high', 'critical']
        left = task_report.severity if task_report is not None else 'none'
        right = persona_report.severity if persona_report is not None else 'none'
        return order[max(order.index(left), order.index(right))]

    def evaluate(self, *, task_plan: TaskPlan, persona_id: str, user_text: str, reply_text: str, response_mode: str = 'chat', persona_scope: str = 'full_social') -> ReplyGuardReport:
        task_report = self.task_guard.evaluate(task_plan=task_plan, user_text=user_text, reply_text=reply_text)
        persona_report = self.persona_guard.evaluate(
            persona_id=persona_id,
            user_text=user_text,
            reply_text=reply_text,
            response_mode=response_mode,
            persona_scope=persona_scope,
        )
        severity = self._merge_severity(task_report, persona_report)
        flags = list(dict.fromkeys(list(task_report.flags) + list(persona_report.flags)))
        action = 'allow'
        if persona_report.action == 'replace':
            action = 'replace'
        elif task_report.action == 'retry':
            action = 'retry'
        return ReplyGuardReport(
            action=action,
            severity=severity,
            flags=flags,
            task_guard=task_report.to_public_dict(),
            persona_guard=persona_report.to_public_dict(),
        )
