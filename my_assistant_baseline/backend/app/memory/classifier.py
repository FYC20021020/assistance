from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable, Optional

from pydantic import BaseModel

from backend.app.memory.policies import get_candidate_rule, get_retention_rule
from backend.app.schemas.core import MemoryKind, MemoryLayer, MemoryScope

LLMAssistFn = Callable[[str, dict[str, Any]], dict[str, Any]]


class MemoryClassificationResult(BaseModel):
    kind: MemoryKind
    scope: MemoryScope
    layer: MemoryLayer
    confidence: float = 0.5
    importance: int = 1
    ttl_days: int = 0
    review_after_days: int = 0
    retention_class: str
    should_write: bool = True
    should_upsert: bool = False
    ambiguous: bool = False
    rule_id: str
    rationale: str
    classifier_version: str = "memclf-v0.3"
    llm_assist_used: bool = False


class CandidateCaptureDecision(BaseModel):
    should_capture: bool
    auto_promote_hits: int = 0
    candidate_scope: MemoryScope
    candidate_confidence: float
    rationale: str


class MemoryClassifier:
    PREFERENCE_STRONG_HINTS = {
        "喜欢", "偏好", "默认", "以后", "从现在开始", "中文", "英文", "风格",
        "详细", "简洁", "直接", "格式", "请用", "习惯", "总是", "尽量", "最好",
    }
    PREFERENCE_WEAK_HINTS = {"回答", "回复"}
    EPHEMERAL_FEEDBACK_HINTS = {
        "有点慢", "太慢", "变慢", "卡", "卡住", "延迟", "体感", "似乎", "感觉", "这次", "今天",
        "刚刚", "刚才", "本轮", "这一轮", "回复还是有点慢", "反应慢", "速度慢",
    }
    FACT_HINTS = {
        "我是", "我在", "我的项目", "研究", "专业", "学校", "毕业", "长期", "核心", "背景",
        "一直", "方向", "系统", "框架", "课题", "通常", "身份",
    }
    TASK_HINTS = {
        "这周", "下周", "今天", "明天", "本轮", "下一步", "先", "暂时", "继续", "阶段",
        "任务", "作业", "汇报", "待办", "deadline", "截止", "phase", "run", "脚本",
    }
    NOTE_HINTS = {"最近", "可能", "也许", "临时", "顺便", "补充", "提醒", "记录一下", "备注"}
    PROJECT_HINTS = {"项目", "代码", "仓库", "实验", "报告", "论文", "架构", "agent", "memory", "rag", "multi-agent"}

    EXPLICIT_SAVE_ONLY_RE = re.compile(r"^(记住这个|记住这件事|请记住|帮我记住|把这个记下来|保存这个偏好|remember this|please remember|save this to memory)[:：,，\s]*$", re.I)

    def __init__(self, llm_assist: Optional[LLMAssistFn] = None, classifier_version: str = "memclf-v0.3") -> None:
        self.llm_assist = llm_assist
        self.classifier_version = classifier_version

    def classify(
        self,
        text: str,
        *,
        explicit_save: bool,
        persona_id: str = "core",
        workspace_id: str = "default",
    ) -> MemoryClassificationResult:
        raw = unicodedata.normalize("NFKC", text).strip()
        normalized = self._normalize(raw)
        if not normalized or self.EXPLICIT_SAVE_ONLY_RE.match(raw):
            return self._make_result(
                kind=MemoryKind.NOTE,
                scope=MemoryScope.PERSONA_PRIVATE,
                confidence=0.0,
                importance=1,
                rule_id="memory.empty_payload",
                rationale="记忆载荷为空或只包含触发词，不应写入。",
                should_write=False,
            )

        scores = {
            MemoryKind.PREFERENCE: self._score_preference(raw, normalized, explicit_save),
            MemoryKind.FACT: self._score_fact(raw, normalized, explicit_save),
            MemoryKind.TASK_STATE: self._score_task_state(raw, normalized, explicit_save),
            MemoryKind.NOTE: self._score_note(raw, normalized, explicit_save),
        }

        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        top_kind, top_score = ranked[0]
        second_score = ranked[1][1]
        ambiguous = abs(top_score - second_score) < 0.12
        llm_assist_used = False

        if ambiguous and self.llm_assist is not None:
            hint = self.llm_assist(
                raw,
                {
                    "scores": {k.value: v for k, v in scores.items()},
                    "explicit_save": explicit_save,
                    "persona_id": persona_id,
                    "workspace_id": workspace_id,
                },
            ) or {}
            hinted_kind = self._parse_hint_kind(hint.get("kind"))
            hinted_conf = float(hint.get("confidence", 0.0) or 0.0)
            if hinted_kind is not None and hinted_conf >= top_score:
                top_kind = hinted_kind
                top_score = hinted_conf
                llm_assist_used = True
                ambiguous = False

        scope = self._infer_scope(top_kind, raw, workspace_id=workspace_id)
        importance = self._infer_importance(top_kind, raw, explicit_save=explicit_save)
        rationale = self._build_rationale(top_kind, raw, ambiguous=ambiguous, explicit_save=explicit_save)
        rule_id = f"memory.{top_kind.value}.rule"

        result = self._make_result(
            kind=top_kind,
            scope=scope,
            confidence=round(min(max(top_score, 0.0), 0.99), 2),
            importance=importance,
            rule_id=rule_id,
            rationale=rationale,
            should_write=True,
            ambiguous=ambiguous,
        )
        result.llm_assist_used = llm_assist_used
        return result

    def classify_candidate(
        self,
        text: str,
        *,
        persona_id: str = "core",
        workspace_id: str = "default",
    ) -> tuple[MemoryClassificationResult, CandidateCaptureDecision]:
        classification = self.classify(
            text,
            explicit_save=False,
            persona_id=persona_id,
            workspace_id=workspace_id,
        )
        candidate_rule = get_candidate_rule(classification.kind)
        normalized = self._normalize(text)
        long_enough = len(normalized) >= 8
        stable_preference = True
        if classification.kind == MemoryKind.PREFERENCE:
            stable_preference = self._is_preference_candidate_stable(text, normalized)
        should_capture = (
            candidate_rule.enabled
            and classification.confidence >= candidate_rule.min_confidence
            and long_enough
            and not self._looks_ephemeral_feedback(text, normalized)
            and stable_preference
        )
        decision = CandidateCaptureDecision(
            should_capture=should_capture,
            auto_promote_hits=candidate_rule.auto_promote_hits,
            candidate_scope=candidate_rule.capture_scope,
            candidate_confidence=classification.confidence,
            rationale=(
                f"kind={classification.kind.value}；confidence={classification.confidence}；"
                f"threshold={candidate_rule.min_confidence}；enabled={candidate_rule.enabled}"
            ),
        )
        classification.scope = candidate_rule.capture_scope if should_capture else classification.scope
        classification.layer = MemoryLayer.CANDIDATE if should_capture else classification.layer
        classification.should_write = should_capture
        return classification, decision

    def _make_result(
        self,
        *,
        kind: MemoryKind,
        scope: MemoryScope,
        confidence: float,
        importance: int,
        rule_id: str,
        rationale: str,
        should_write: bool,
        ambiguous: bool = False,
    ) -> MemoryClassificationResult:
        rule = get_retention_rule(kind)
        return MemoryClassificationResult(
            kind=kind,
            scope=scope,
            layer=rule.default_layer,
            confidence=confidence,
            importance=importance,
            ttl_days=rule.ttl_days,
            review_after_days=rule.review_after_days,
            retention_class=rule.retention_class,
            should_write=should_write,
            should_upsert=rule.allow_upsert,
            ambiguous=ambiguous,
            rule_id=rule_id,
            rationale=rationale,
            classifier_version=self.classifier_version,
        )

    def _infer_scope(self, kind: MemoryKind, text: str, *, workspace_id: str) -> MemoryScope:
        lowered = text.lower()
        if kind == MemoryKind.PREFERENCE:
            return MemoryScope.USER_PROFILE
        if kind == MemoryKind.TASK_STATE:
            return MemoryScope.WORKSPACE if workspace_id else MemoryScope.PERSONA_PRIVATE
        if kind == MemoryKind.FACT:
            if any(token in lowered for token in self.PROJECT_HINTS):
                return MemoryScope.WORKSPACE if workspace_id else MemoryScope.PERSONA_PRIVATE
            return MemoryScope.USER_PROFILE
        return MemoryScope.PERSONA_PRIVATE

    def _infer_importance(self, kind: MemoryKind, text: str, *, explicit_save: bool) -> int:
        base = get_retention_rule(kind).default_importance
        if explicit_save:
            base += 1
        if len(text) > 80:
            base += 1
        return min(base, 5)

    def _score_preference(self, raw: str, normalized: str, explicit_save: bool) -> float:
        score = 0.18
        if explicit_save:
            score += 0.08
        if any(token in raw for token in self.PREFERENCE_STRONG_HINTS):
            score += 0.46
        if any(token in raw for token in self.PREFERENCE_WEAK_HINTS):
            score += 0.16
        if any(token in normalized for token in ["默认", "以后", "从现在开始", "请用", "喜欢", "偏好", "习惯"]):
            score += 0.18
        if self._looks_ephemeral_feedback(raw, normalized):
            score -= 0.30
        return min(max(score, 0.0), 0.95)

    def _score_fact(self, raw: str, normalized: str, explicit_save: bool) -> float:
        score = 0.16
        if explicit_save:
            score += 0.08
        if any(token in raw for token in self.FACT_HINTS):
            score += 0.42
        if any(token in raw for token in self.PROJECT_HINTS):
            score += 0.12
        if any(token in normalized for token in ["长期", "核心", "背景", "研究方向"]):
            score += 0.10
        return min(score, 0.93)

    def _score_task_state(self, raw: str, normalized: str, explicit_save: bool) -> float:
        score = 0.14
        if explicit_save:
            score += 0.05
        if any(token in raw for token in self.TASK_HINTS):
            score += 0.50
        if any(token in normalized for token in ["下一步", "本轮", "继续", "暂时", "这周", "明天"]):
            score += 0.16
        return min(score, 0.94)

    def _score_note(self, raw: str, normalized: str, explicit_save: bool) -> float:
        score = 0.22
        if explicit_save:
            score += 0.10
        if any(token in raw for token in self.NOTE_HINTS):
            score += 0.26
        if any(token in normalized for token in ["最近", "可能", "提醒", "备注"]):
            score += 0.16
        return min(score, 0.88)

    def _looks_ephemeral_feedback(self, raw: str, normalized: str) -> bool:
        lowered = normalized.lower()
        if any(token in raw for token in self.EPHEMERAL_FEEDBACK_HINTS):
            return True
        return bool(re.search(r"(慢|卡|延迟|lag|latency)", lowered)) and bool(re.search(r"(感觉|似乎|这次|今天|刚刚|本轮|这一轮|有点|还是)", lowered))

    def _is_preference_candidate_stable(self, raw: str, normalized: str) -> bool:
        if self._looks_ephemeral_feedback(raw, normalized):
            return False
        stable_markers = ["默认", "以后", "从现在开始", "喜欢", "偏好", "习惯", "请用", "尽量", "最好"]
        if any(token in raw for token in stable_markers):
            return True
        return bool(re.search(r"(中文|英文|风格|格式|详细|简洁).{0,8}(回答|回复|说明)", normalized))

    def _build_rationale(self, kind: MemoryKind, text: str, *, ambiguous: bool, explicit_save: bool) -> str:
        parts: list[str] = []
        if explicit_save:
            parts.append("用户显式要求保存")
        if kind == MemoryKind.PREFERENCE:
            parts.append("文本包含偏好/默认回答风格线索")
        elif kind == MemoryKind.FACT:
            parts.append("文本更像稳定背景或长期事实")
        elif kind == MemoryKind.TASK_STATE:
            parts.append("文本包含明显任务阶段或时间状态线索")
        else:
            parts.append("文本更像阶段性备注")
        if ambiguous:
            parts.append("规则分数接近，属于灰区样本")
        return "；".join(parts)

    def _parse_hint_kind(self, value: Any) -> Optional[MemoryKind]:
        if value is None:
            return None
        text = str(value).strip().lower()
        for kind in MemoryKind:
            if text == kind.value:
                return kind
        return None

    def _normalize(self, text: str) -> str:
        text = unicodedata.normalize("NFKC", text).strip().lower()
        text = re.sub(r"\s+", "", text)
        return text
