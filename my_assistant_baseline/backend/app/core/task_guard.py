from __future__ import annotations

from dataclasses import dataclass, field
import re
import unicodedata

from backend.app.core.task_planner import TaskPlan


@dataclass
class TaskGuardReport:
    action: str = "pass"
    severity: str = "none"
    flags: list[str] = field(default_factory=list)
    coverage_hits: int = 0
    coverage_total: int = 0

    def to_public_dict(self) -> dict[str, object]:
        return {
            "action": self.action,
            "severity": self.severity,
            "flags": list(self.flags),
            "coverage_hits": self.coverage_hits,
            "coverage_total": self.coverage_total,
        }


class TaskGuard:
    PERSONA_PREFACE_PATTERNS = [
        r"勉为其难", r"哼[,，]", r"你又想", r"不过.*先说好", r"我就.*讲讲吧",
    ]

    @staticmethod
    def _norm(text: str) -> str:
        return unicodedata.normalize("NFKC", text or "").strip().lower()

    def evaluate(self, *, task_plan: TaskPlan, user_text: str, reply_text: str) -> TaskGuardReport:
        if task_plan.response_mode == "chat":
            return TaskGuardReport()
        normalized_reply = self._norm(reply_text)
        compact_reply = re.sub(r"\s+", "", normalized_reply)
        flags: list[str] = []
        hits = sum(1 for kw in task_plan.must_cover_keywords if kw.lower() in normalized_reply)
        total = len(task_plan.must_cover_keywords)
        if len(compact_reply) < 42:
            flags.append("reply_too_short_for_task")
        if total > 0 and hits < max(1, min(total, 2)):
            flags.append("insufficient_keyword_coverage")
        has_structure = bool(re.search(r"[1-9一二三四五六七八九].{0,3}[.、]|架构|模块|建议|修正|下一步|测试", normalized_reply))
        long_enough_natural = len(compact_reply) >= 48 and any(token in normalized_reply for token in ['因为', '所以', '先', '再', '最后', '核心', '关键'])
        if not has_structure and not long_enough_natural:
            flags.append("missing_task_structure")
        if any(re.search(pattern, normalized_reply) for pattern in self.PERSONA_PREFACE_PATTERNS) and hits < max(1, min(total, 2)):
            flags.append("persona_preface_overrides_task")
        if flags:
            return TaskGuardReport(
                action="retry",
                severity="medium",
                flags=flags,
                coverage_hits=hits,
                coverage_total=total,
            )
        return TaskGuardReport(coverage_hits=hits, coverage_total=total)

    def build_retry_instruction(self, *, task_plan: TaskPlan, user_text: str, previous_reply: str) -> str:
        sections = "；".join(task_plan.required_sections) or "结论、关键点、修正方案"
        keywords = "、".join(task_plan.must_cover_keywords) or "问题核心"
        return (
            "上一版回答没有完成任务。请重写，并严格遵守以下要求："
            f"必须覆盖 {keywords}；"
            f"优先完成这些回答目标：{sections}；"
            "不要再用大量角色起手或情绪铺垫，直接进入正文；"
            "可以自然回答，不必机械写成“问题/方案”模板，但正文必须具体。"
        )
