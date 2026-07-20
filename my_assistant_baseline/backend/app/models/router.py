from __future__ import annotations

from pathlib import Path
import re
from typing import Any

from pydantic import BaseModel, Field

from backend.app.control.continuation import StructuredContinuationController
from backend.app.control.context_binding import bind_user_text_to_anchor, extract_focus_topic, is_acknowledgement_only, looks_action_planning_followup, looks_generic_followup, looks_short_referential_followup, text_relates_to_terms, topic_terms_from_anchor
from backend.app.control.turn_classifier import TurnClassifier
from backend.app.control.topic_hygiene import TopicHygieneLayer
from backend.app.models.capabilities import ModelCapabilityProfile, normalize_reasoning_tier


class ModelProfile(BaseModel):
    alias: str
    model_name: str
    tier: str = "fast"
    description: str = ""
    max_context_chars_hint: int = 4000
    max_output_tokens_hint: int = 1024
    preferred_for: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    capability_profile: ModelCapabilityProfile | None = None


class RoutingRules(BaseModel):
    explicit_main_triggers: list[str] = Field(default_factory=lambda: [
        "切换主助手", "主助手来", "主控模式", "/main", "/core", "/8b",
    ])
    explicit_fast_triggers: list[str] = Field(default_factory=lambda: [
        "/fast", "/4b", "快速模式", "轻量模式",
    ])
    analysis_keywords: list[str] = Field(default_factory=lambda: [
        "分析", "架构", "方案", "设计", "优化", "推导", "证明", "比较", "排查", "报错", "代码", "脚本", "部署",
        "路由", "重构", "多智能体", "transcript", "session state", "persona registry", "memory", "orchestrator",
        "latency", "benchmark", "接口", "链路", "上下文", "总结", "解释", "说明", "当前系统", "日志", "修正",
    ])
    complexity_phrases: list[str] = Field(default_factory=lambda: [
        "请详细", "详细说明", "系统说明", "完整说明", "逐步分析", "深层分析", "深入分析", "帮我梳理", "给出方案",
    ])
    companion_priority_keywords: list[str] = Field(default_factory=lambda: [
        "你怎么样了", "你还好吗", "你没事吧", "刚才怎么怪怪的", "你是不是出问题了", "你记得吗", "陪我聊", "聊聊",
        "我有点烦", "我有点难受", "我有点累", "我想说说", "你觉得我", "你会怎么想", "你刚才", "你还在吗",
    ])
    companion_emotion_keywords: list[str] = Field(default_factory=lambda: [
        "烦", "难受", "累", "委屈", "孤独", "害怕", "紧张", "崩溃", "低落", "想哭", "失眠", "焦虑", "心烦",
    ])
    fast_short_turns: list[str] = Field(default_factory=lambda: [
        "你好", "你好啊", "你好呀", "在吗", "还在吗", "收到", "好", "好的", "嗯", "行", "继续", "开始", "停止", "切换",
    ])
    complexity_length_threshold: int = 220
    multiline_threshold: int = 4
    keyword_score_threshold: int = 3


class ModelRouteDecision(BaseModel):
    selected_alias: str
    selected_model_name: str
    selected_tier: str
    reason: str
    triggered_by: str = "auto"
    manual_override: bool = False
    should_handoff_to_main: bool = False
    response_mode: str = "chat"
    task_contract: list[str] = Field(default_factory=list)
    should_use_glossary: bool = False
    should_be_structured: bool = False
    cognitive_persona_id: str | None = None
    reasoning_tier: str = 'lite'
    grounding_required: bool = False
    persona_scope: str = 'full_social'
    carryover_mode: str = 'none'
    topic_hygiene_action: str = 'none'
    topic_hygiene_topic: str | None = None
    topic_hygiene_reason: str | None = None
    capability_profile: dict[str, Any] = Field(default_factory=dict)

    def to_public_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class ModelRouter:
    def __init__(self, *, models: dict[str, ModelProfile] | None = None, rules: RoutingRules | None = None) -> None:
        self.models = models or self._default_models()
        self.rules = rules or RoutingRules()
        self.turn_classifier = TurnClassifier()
        self.continuation = StructuredContinuationController()
        self.topic_hygiene = TopicHygieneLayer()

    @classmethod
    def from_yaml(cls, config_path: str | Path) -> "ModelRouter":
        path = Path(config_path)
        if not path.exists():
            return cls()
        try:
            import yaml  # type: ignore
        except Exception:
            return cls()
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        raw_models = raw.get("models", {})
        raw_rules = raw.get("rules", {})
        models: dict[str, ModelProfile] = {}
        for alias, item in raw_models.items():
            item = dict(item or {})
            item.setdefault("alias", alias)
            if not item.get('capability_profile'):
                item['capability_profile'] = cls._default_capability_profile_for_raw(alias=alias, model_name=str(item.get('model_name') or alias), tier=str(item.get('tier') or 'fast'))
            models[alias] = ModelProfile(**item)
        return cls(models=models or None, rules=RoutingRules(**raw_rules))

    @staticmethod
    def _default_capability_profile_for_raw(*, alias: str, model_name: str, tier: str) -> ModelCapabilityProfile:
        normalized_tier = str(tier or '').lower()
        role_fit = ['reply_generate']
        if alias == 'main_assistant' or normalized_tier in {'strong', 'analysis'}:
            role_fit = ['state_parse', 'reply_generate', 'tool_plan']
        return ModelCapabilityProfile(
            model_id=model_name,
            provider='ollama',
            supports_structured_output=False,
            supports_reasoning_mode=(alias == 'main_assistant'),
            supports_streaming=True,
            supports_tool_calling=False,
            context_window_class='medium' if alias != 'main_assistant' else 'large',
            latency_class='medium' if alias == 'main_assistant' else 'fast',
            cost_class='local',
            role_fit=role_fit,
        )

    def route(
        self,
        *,
        user_text: str,
        persona_id: str = "core",
        requested_model: str | None = None,
        session_state: Any | None = None,
        prefer_low_latency: bool = True,
    ) -> ModelRouteDecision:
        text = (user_text or "").strip()
        contract = self.turn_classifier.build_contract(text)
        response_mode = contract.response_mode
        task_contract = list(contract.task_contract)
        should_use_glossary = contract.should_use_glossary
        topic_hygiene = self.topic_hygiene.inspect(text=text, response_mode=response_mode, session_state=session_state)
        if session_state is not None:
            if topic_hygiene.topic_action == 'reset' and hasattr(session_state, 'reset_thread_context'):
                try:
                    session_state.reset_thread_context()
                except Exception:
                    pass
            elif topic_hygiene.topic_action == 'switch' and topic_hygiene.topic and hasattr(session_state, 'set_active_topic'):
                try:
                    session_state.set_active_topic(topic=topic_hygiene.topic, topic_class=topic_hygiene.topic_class)
                except Exception:
                    pass

        if requested_model:
            target = self._resolve_requested_model(requested_model)
            return ModelRouteDecision(
                selected_alias=target.alias,
                selected_model_name=target.model_name,
                selected_tier=target.tier,
                reason=f"manual model override: {requested_model}",
                triggered_by="manual",
                manual_override=True,
                should_handoff_to_main=(target.alias == "main_assistant"),
                response_mode=response_mode if target.alias == "main_assistant" else "chat",
                task_contract=task_contract if target.alias == "main_assistant" else [],
                should_use_glossary=should_use_glossary and target.alias == "main_assistant",
                should_be_structured=target.alias == "main_assistant" and response_mode != "chat",
                cognitive_persona_id="core" if target.alias == "main_assistant" and persona_id == "companion_main" else None,
                reasoning_tier=contract.reasoning_tier if target.alias == 'main_assistant' else 'lite',
                grounding_required=bool(contract.grounding_required if target.alias == 'main_assistant' else False),
                persona_scope=contract.persona_scope if target.alias == 'main_assistant' else 'full_social',
                carryover_mode=contract.carryover_mode if target.alias == 'main_assistant' else 'none',
                topic_hygiene_action=topic_hygiene.topic_action,
                topic_hygiene_topic=topic_hygiene.topic,
                topic_hygiene_reason=topic_hygiene.reason,
                capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
            )

        if self._contains_trigger(text, self.rules.explicit_main_triggers):
            target = self.models["main_assistant"]
            return ModelRouteDecision(
                selected_alias=target.alias,
                selected_model_name=target.model_name,
                selected_tier=target.tier,
                reason="explicit main-assistant command detected",
                triggered_by="explicit_trigger",
                should_handoff_to_main=True,
                response_mode=response_mode if response_mode != "chat" else "analysis",
                task_contract=task_contract,
                should_use_glossary=should_use_glossary,
                should_be_structured=True,
                cognitive_persona_id="core" if persona_id == "companion_main" else None,
                reasoning_tier='strong_local',
                grounding_required=True,
                persona_scope='task_wrap_only',
                carryover_mode='task_only',
                topic_hygiene_action=topic_hygiene.topic_action,
                topic_hygiene_topic=topic_hygiene.topic,
                topic_hygiene_reason=topic_hygiene.reason,
                capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
            )

        if self._contains_trigger(text, self.rules.explicit_fast_triggers):
            target = self.models["fast_persona"]
            return ModelRouteDecision(
                selected_alias=target.alias,
                selected_model_name=target.model_name,
                selected_tier=target.tier,
                reason="explicit fast-tier command detected",
                triggered_by="explicit_trigger",
                topic_hygiene_action=topic_hygiene.topic_action,
                topic_hygiene_topic=topic_hygiene.topic,
                topic_hygiene_reason=topic_hygiene.reason,
                capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
            )

        if persona_id == 'companion_main' and is_acknowledgement_only(text) and self._should_affective_ack(session_state=session_state):
            target = self.models['main_assistant']
            contract = self.turn_classifier.build_contract(text, response_mode='affective_ack')
            return self._decision_from_contract(
                target=target,
                contract=contract,
                reason='short acknowledgement should continue the active affective thread instead of reopening social diagnosis',
                triggered_by='affective_ack_resume',
                should_handoff_to_main=False,
                topic_hygiene_action=topic_hygiene.topic_action,
                topic_hygiene_topic=topic_hygiene.topic,
                topic_hygiene_reason=topic_hygiene.reason,
                capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
            )

        if persona_id == 'companion_main' and self._should_accept_recent_offer(text=text, session_state=session_state):
            target = self.models['main_assistant']
            offer_label = self._recent_offer_label(session_state) or '上一句提议的内容'
            contract = self.turn_classifier.build_contract(text, response_mode='task_continuation', cognitive_persona_id='core')
            contract = contract.model_copy(update={
                'task_contract': [f'直接给出{offer_label}', '不要重复上一句确认或追问', '只接当前近一两轮，不要跳回更早话题'],
                'reasoning_tier': 'lite',
                'grounding_required': False,
                'persona_scope': 'full_social',
                'carryover_mode': 'task_only',
            })
            return self._decision_from_contract(
                target=target,
                contract=contract,
                reason='short acknowledgement should commit to the most recent concrete offer instead of reopening older context',
                triggered_by='recent_offer_acceptance',
                should_handoff_to_main=False,
                topic_hygiene_action=topic_hygiene.topic_action,
                topic_hygiene_topic=topic_hygiene.topic,
                topic_hygiene_reason=topic_hygiene.reason,
                capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
            )

        if persona_id == 'companion_main' and is_acknowledgement_only(text) and self._should_task_ack_continue(session_state=session_state):
            target = self.models['main_assistant']
            contract = self.turn_classifier.build_contract(text, response_mode='ack_continuation', cognitive_persona_id='core')
            anchor = dict(getattr(session_state, 'task_anchor', {}) or {}) if session_state is not None else {}
            if anchor:
                contract = contract.model_copy(update={
                    'task_contract': list(anchor.get('task_contract') or contract.task_contract),
                    'reasoning_tier': anchor.get('reasoning_tier') or 'strong_local',
                    'grounding_required': bool(anchor.get('grounding_required', True)),
                    'persona_scope': anchor.get('persona_scope') or 'task_wrap_only',
                    'carryover_mode': 'task_only',
                })
            return self._decision_from_contract(
                target=target,
                contract=contract,
                reason='short acknowledgement should preserve the active technical thread instead of being mistaken for a new social turn',
                triggered_by='ack_continuation',
                should_handoff_to_main=False,
                topic_hygiene_action=topic_hygiene.topic_action,
                topic_hygiene_topic=topic_hygiene.topic,
                topic_hygiene_reason=topic_hygiene.reason,
                capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
            )

        if persona_id == 'companion_main' and response_mode in {'social_ack', 'phatic_short_reply', 'social_boundary_feedback'}:
            target = self.models['main_assistant']
            contract = self.turn_classifier.build_contract(text, response_mode=response_mode)
            return self._decision_from_contract(
                target=target,
                contract=contract,
                reason='companion social/phatic turn routed through constrained social generation',
                triggered_by='social_rebalance',
                should_handoff_to_main=False,
                topic_hygiene_action=topic_hygiene.topic_action,
                topic_hygiene_topic=topic_hygiene.topic,
                topic_hygiene_reason=topic_hygiene.reason,
                capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
            )

        if self._should_fresh_question_override(text=text, session_state=session_state, response_mode=response_mode):
            target = self.models['main_assistant']
            override_contract = self.turn_classifier.build_contract(
                text,
                response_mode='task' if looks_action_planning_followup(text) else response_mode,
                cognitive_persona_id='core' if persona_id == 'companion_main' else None,
            )
            anchor = dict(getattr(session_state, 'task_anchor', {}) or {}) if session_state is not None else {}
            action_state = dict(getattr(session_state, 'action_plan_state', {}) or {}) if session_state is not None else {}
            current_step = str(action_state.get('steps', [])[int(action_state.get('cursor') or 0)]) if action_state.get('steps') and 0 <= int(action_state.get('cursor') or 0) < len(action_state.get('steps', [])) else ''
            next_step = ''
            if action_state.get('steps'):
                _cursor = int(action_state.get('cursor') or 0) + 1
                if 0 <= _cursor < len(action_state.get('steps', [])):
                    next_step = str(action_state.get('steps', [])[_cursor])
            merged_contract = []
            if anchor:
                merged_contract.extend(list(anchor.get('task_contract') or []))
            if current_step:
                merged_contract.append(current_step)
            if next_step:
                merged_contract.append(next_step)
            for item in list(override_contract.task_contract or []):
                if item and item not in merged_contract:
                    merged_contract.append(item)
            override_contract = override_contract.model_copy(update={
                'task_contract': merged_contract or list(override_contract.task_contract or []),
                'reasoning_tier': 'strong_local',
                'grounding_required': True,
                'persona_scope': 'task_wrap_only',
                'carryover_mode': 'task_only',
            })
            return self._decision_from_contract(
                target=target,
                contract=override_contract,
                reason='fresh action/planning subquestion should override previous open loop',
                triggered_by='fresh_question_override',
                should_handoff_to_main=(persona_id == 'companion_main'),
                topic_hygiene_action=topic_hygiene.topic_action,
                topic_hygiene_topic=topic_hygiene.topic,
                topic_hygiene_reason=topic_hygiene.reason,
                capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
            )

        if response_mode in {'reply_clarification', 'user_correction'}:
            target = self.models['main_assistant']
            contract = self.turn_classifier.build_contract(text, response_mode=response_mode, cognitive_persona_id='core' if persona_id == 'companion_main' else None)
            return self._decision_from_contract(
                target=target,
                contract=contract,
                reason='correction / clarification turn routed to main assistant',
                triggered_by='correction_mode',
                should_handoff_to_main=(persona_id == 'companion_main'),
                topic_hygiene_action=topic_hygiene.topic_action,
                topic_hygiene_topic=topic_hygiene.topic,
                topic_hygiene_reason=topic_hygiene.reason,
                capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
            )

        if response_mode != 'social_boundary_feedback' and (self.continuation.should_carry(text, session_state=session_state) or topic_hygiene.topic_action in {'continue', 'soft_continue'}):
            target = self.models['main_assistant']
            carry = self.continuation.carry_contract(session_state=session_state)
            if carry is None:
                carry = contract
            return self._decision_from_contract(
                target=target,
                contract=carry,
                reason='short continuation inherited previous task anchor',
                triggered_by='continuation_carryover',
                should_handoff_to_main=True,
                topic_hygiene_action=topic_hygiene.topic_action,
                topic_hygiene_topic=topic_hygiene.topic,
                topic_hygiene_reason=topic_hygiene.reason,
                capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
            )

        if self._should_resume_from_task_anchor(text=text, session_state=session_state, response_mode=response_mode):
            target = self.models['main_assistant']
            anchor = (getattr(session_state, 'task_anchor', {}) or {})
            carry = self.continuation.carry_contract(session_state=session_state)
            if carry is None:
                carry = contract.model_copy(update={
                    'response_mode': anchor.get('response_mode') or response_mode or 'analysis',
                    'task_contract': list(anchor.get('task_contract') or task_contract),
                    'reasoning_tier': anchor.get('reasoning_tier') or 'strong_local',
                    'grounding_required': bool(anchor.get('grounding_required', True)),
                    'persona_scope': anchor.get('persona_scope') or 'task_wrap_only',
                    'carryover_mode': 'task_only',
                })
            if hasattr(session_state, 'note_anchor_resume'):
                try:
                    session_state.note_anchor_resume()
                except Exception:
                    pass
            if session_state is not None and hasattr(session_state, 'set_active_topic'):
                try:
                    anchor = dict(getattr(session_state, 'task_anchor', {}) or {})
                    session_state.set_active_topic(topic=str(anchor.get('current_topic') or text).strip() or None)
                except Exception:
                    pass
            return self._decision_from_contract(
                target=target,
                contract=carry,
                reason='session state resumed previous task anchor',
                triggered_by='session_state',
                should_handoff_to_main=True,
                topic_hygiene_action=topic_hygiene.topic_action,
                topic_hygiene_topic=topic_hygiene.topic,
                topic_hygiene_reason=topic_hygiene.reason,
                capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
            )

        if self._looks_complex(text) or response_mode in {'analysis', 'task', 'repair', 'debug_explain', 'system_explain'}:
            target = self.models['main_assistant']
            strong_contract = contract.model_copy(update={
                'reasoning_tier': 'strong_local',
                'grounding_required': bool(contract.grounding_required or response_mode in {'analysis', 'task', 'repair', 'debug_explain', 'system_explain'}),
                'persona_scope': 'task_wrap_only' if response_mode != 'chat' else contract.persona_scope,
                'carryover_mode': 'task_only' if response_mode != 'chat' else 'none',
            })
            return self._decision_from_contract(
                target=target,
                contract=strong_contract,
                reason='automatic complexity/task routing matched analytical / technical request',
                triggered_by='complexity_heuristic' if self._looks_complex(text) else 'response_mode_heuristic',
                should_handoff_to_main=(persona_id == 'companion_main'),
                topic_hygiene_action=topic_hygiene.topic_action,
                topic_hygiene_topic=topic_hygiene.topic,
                topic_hygiene_reason=topic_hygiene.reason,
                capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
            )

        if persona_id == 'companion_main':
            if self._is_fast_companion_turn(text):
                target = self.models['fast_persona']
                return ModelRouteDecision(
                    selected_alias=target.alias,
                    selected_model_name=target.model_name,
                    selected_tier=target.tier,
                    reason='companion persona fast path for mechanical short turn',
                    triggered_by='companion_fast_path',
                    topic_hygiene_action=topic_hygiene.topic_action,
                    topic_hygiene_topic=topic_hygiene.topic,
                    topic_hygiene_reason=topic_hygiene.reason,
                )
            if response_mode != 'chat':
                target = self.models['main_assistant']
                return self._decision_from_contract(
                    target=target,
                    contract=contract,
                    reason='non-chat companion turn follows control-plane response mode',
                    triggered_by='response_mode_heuristic',
                    should_handoff_to_main=False,
                    topic_hygiene_action=topic_hygiene.topic_action,
                    topic_hygiene_topic=topic_hygiene.topic,
                    topic_hygiene_reason=topic_hygiene.reason,
                )
            if self._should_rescue_task_thread(text=text, session_state=session_state, topic_hygiene=topic_hygiene):
                target = self.models['main_assistant']
                rescue_contract = self.turn_classifier.build_contract(text, response_mode='analysis', cognitive_persona_id='core')
                anchor = dict(getattr(session_state, 'task_anchor', {}) or {}) if session_state is not None else {}
                if anchor:
                    rescue_contract = rescue_contract.model_copy(update={
                        'response_mode': anchor.get('response_mode') or 'analysis',
                        'task_contract': list(anchor.get('task_contract') or rescue_contract.task_contract),
                        'reasoning_tier': anchor.get('reasoning_tier') or 'strong_local',
                        'grounding_required': bool(anchor.get('grounding_required', True)),
                        'persona_scope': anchor.get('persona_scope') or 'task_wrap_only',
                        'carryover_mode': 'task_only',
                    })
                return self._decision_from_contract(
                    target=target,
                    contract=rescue_contract,
                    reason='short ambiguous turn rescued back into active technical task thread',
                    triggered_by='task_thread_rescue',
                    should_handoff_to_main=False,
                    topic_hygiene_action=topic_hygiene.topic_action,
                    topic_hygiene_topic=topic_hygiene.topic,
                    topic_hygiene_reason=topic_hygiene.reason,
                )
            target = self.models['main_assistant']
            reason = 'companion persona preserves character continuity on ordinary turns'
            triggered_by = 'companion_default_main'
            if self._is_companion_priority_turn(text):
                reason = 'companion persona detected emotion / relationship / free-chat turn'
                triggered_by = 'companion_persona_priority'
            elif not prefer_low_latency:
                reason = 'companion persona with low-latency preference disabled'
                triggered_by = 'persona_default_main'
            return ModelRouteDecision(
                selected_alias=target.alias,
                selected_model_name=target.model_name,
                selected_tier=target.tier,
                reason=reason,
                triggered_by=triggered_by,
                topic_hygiene_action=topic_hygiene.topic_action,
                topic_hygiene_topic=topic_hygiene.topic,
                topic_hygiene_reason=topic_hygiene.reason,
                capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
            )

        if persona_id == 'core' and not prefer_low_latency:
            target = self.models['main_assistant']
            return self._decision_from_contract(
                target=target,
                contract=contract,
                reason='core persona defaults to main-assistant tier when low-latency mode is disabled',
                triggered_by='persona_default_main',
                should_handoff_to_main=False,
                topic_hygiene_action=topic_hygiene.topic_action,
                topic_hygiene_topic=topic_hygiene.topic,
                topic_hygiene_reason=topic_hygiene.reason,
                capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
            )

        if persona_id == 'omniscient' and not prefer_low_latency:
            target = self.models['main_assistant']
            return self._decision_from_contract(
                target=target,
                contract=contract,
                reason='omniscient persona with low-latency preference disabled',
                triggered_by='persona_policy',
                should_handoff_to_main=False,
                topic_hygiene_action=topic_hygiene.topic_action,
                topic_hygiene_topic=topic_hygiene.topic,
                topic_hygiene_reason=topic_hygiene.reason,
                capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
            )

        target = self.models['fast_persona']
        return ModelRouteDecision(
            selected_alias=target.alias,
            selected_model_name=target.model_name,
            selected_tier=target.tier,
            reason='default fast tier for ordinary turns',
            triggered_by='default',
            topic_hygiene_action=topic_hygiene.topic_action,
            topic_hygiene_topic=topic_hygiene.topic,
            topic_hygiene_reason=topic_hygiene.reason,
        )

    def _decision_from_contract(
        self,
        *,
        target: ModelProfile,
        contract,
        reason: str,
        triggered_by: str,
        should_handoff_to_main: bool,
        topic_hygiene_action: str = 'none',
        topic_hygiene_topic: str | None = None,
        topic_hygiene_reason: str | None = None,
        capability_profile: dict[str, Any] | None = None,
    ) -> ModelRouteDecision:
        return ModelRouteDecision(
            selected_alias=target.alias,
            selected_model_name=target.model_name,
            selected_tier=target.tier,
            reason=reason,
            triggered_by=triggered_by,
            should_handoff_to_main=should_handoff_to_main,
            response_mode=contract.response_mode,
            task_contract=list(contract.task_contract or []),
            should_use_glossary=bool(contract.should_use_glossary),
            should_be_structured=bool(contract.should_be_structured),
            cognitive_persona_id=contract.cognitive_persona_id or ('core' if should_handoff_to_main else None),
            reasoning_tier=normalize_reasoning_tier(contract.reasoning_tier),
            grounding_required=bool(contract.grounding_required),
            persona_scope=contract.persona_scope,
            carryover_mode=contract.carryover_mode,
            topic_hygiene_action=topic_hygiene_action,
            topic_hygiene_topic=topic_hygiene_topic,
            topic_hygiene_reason=topic_hygiene_reason,
            capability_profile=(target.capability_profile.model_dump(mode='json') if getattr(target, 'capability_profile', None) is not None else {}),
        )

    def _should_fresh_question_override(self, *, text: str, session_state: Any | None, response_mode: str) -> bool:
        if session_state is None:
            return False
        if response_mode in {'social_ack', 'phatic_short_reply', 'social_boundary_feedback'}:
            return False
        weak_action_followup = looks_action_planning_followup(text)
        if not weak_action_followup:
            return False
        if bool(getattr(session_state, 'last_turn_needs_confirmation', False)):
            return False
        has_recent_anchor = False
        if hasattr(session_state, 'has_recent_task_anchor'):
            try:
                has_recent_anchor = bool(session_state.has_recent_task_anchor(max_turn_gap=5))
            except Exception:
                has_recent_anchor = False
        recent_notes = []
        if hasattr(session_state, 'recent_session_notes'):
            try:
                recent_notes = list(session_state.recent_session_notes(limit=2) or [])
            except Exception:
                recent_notes = []
        return has_recent_anchor or bool(recent_notes)

    def _should_resume_from_task_anchor(self, *, text: str, session_state: Any | None, response_mode: str) -> bool:
        if session_state is None:
            return False
        if response_mode in {'social_ack', 'phatic_short_reply', 'social_boundary_feedback'}:
            return False
        if bool(getattr(session_state, 'last_turn_needs_confirmation', False)):
            return False
        if hasattr(session_state, 'should_block_anchor_resume'):
            try:
                if bool(session_state.should_block_anchor_resume()):
                    return False
            except Exception:
                return False
        anchor = getattr(session_state, 'task_anchor', {}) or {}
        if not anchor:
            return False
        has_recent_anchor = False
        if hasattr(session_state, 'has_recent_task_anchor'):
            try:
                has_recent_anchor = bool(session_state.has_recent_task_anchor(max_turn_gap=1))
            except Exception:
                has_recent_anchor = False
        if not has_recent_anchor:
            return False
        compact = re.sub(r'\s+', '', text or '')
        if not compact:
            return False
        referent = getattr(session_state, 'referent_state', {}) or {}
        bound_step = str((referent or {}).get('bound_step') or (referent or {}).get('active_target') or '').strip()
        step_drilldown = bool(bound_step) and any(token in compact for token in ['为什么', '为啥', '怎么做', '怎么改', '具体呢', '展开'])
        explicit_followup = step_drilldown or self.continuation.looks_like_structured_followup(text) or self._looks_anchor_followup(compact=compact, anchor=anchor, raw_text=text)
        if response_mode in {'reply_clarification', 'user_correction', 'analysis', 'task', 'debug_explain', 'system_explain', 'factual_explain'}:
            return explicit_followup
        if len(compact) > 24:
            return False
        return explicit_followup

    @staticmethod
    def _looks_anchor_followup(*, compact: str, anchor: dict[str, Any], raw_text: str | None = None) -> bool:
        short_patterns = [
            '然后呢', '接着呢', '继续', '继续讲', '继续说',
            '再说一遍', '再解释一下', '具体点', '详细点', '展开一下',
            '哪里不对', '这不对', '这个不对', '重说', '什么意思',
        ]
        if looks_generic_followup(raw_text or compact) and any(pattern in compact for pattern in short_patterns):
            return True
        if any(pattern in compact for pattern in short_patterns):
            return True
        anchor_state = dict(anchor or {})
        terms = topic_terms_from_anchor(anchor_state)
        if terms and text_relates_to_terms(raw_text or compact, terms):
            return True
        return False


    def _recent_offer_label(self, session_state: Any | None) -> str | None:
        if session_state is None or not hasattr(session_state, 'recent_referent'):
            return None
        try:
            recent = session_state.recent_referent(max_turn_gap=2, kinds=['offer'])
        except Exception:
            recent = None
        if not isinstance(recent, dict):
            return None
        label = str(recent.get('label') or '').strip()
        return label or None

    def _should_accept_recent_offer(self, *, text: str, session_state: Any | None) -> bool:
        if session_state is None:
            return False
        if not self._recent_offer_label(session_state):
            return False
        return bool(is_acknowledgement_only(text) or looks_short_referential_followup(text))


    def _should_rescue_task_thread(self, *, text: str, session_state: Any | None, topic_hygiene: Any) -> bool:
        if session_state is None:
            return False
        if bool(getattr(session_state, 'last_turn_needs_confirmation', False)):
            return False
        if topic_hygiene.topic_action in {'reset', 'switch'}:
            return False
        has_recent_anchor = False
        if hasattr(session_state, 'has_recent_task_anchor'):
            try:
                has_recent_anchor = bool(session_state.has_recent_task_anchor(max_turn_gap=4))
            except Exception:
                has_recent_anchor = False
        recent_notes = []
        if hasattr(session_state, 'recent_session_notes'):
            try:
                recent_notes = list(session_state.recent_session_notes(limit=2) or [])
            except Exception:
                recent_notes = []
        if not has_recent_anchor and not recent_notes:
            return False
        compact = re.sub(r'\s+', '', text or '')
        if not compact:
            return False
        weak_followup = looks_generic_followup(text) or looks_action_planning_followup(text) or compact in {'讲简单点', '简单讲', '这个呢', '然后呢', '哪里最关键', '最关键', '展开taskanchor', '那sessionnote呢', '继续说sessioncompaction', '总结成三条', '那下一步呢', '接下来呢', '那怎么测'}
        focus_topic = extract_focus_topic(text)
        note_topics = [str(item.get('topic') or '').strip() for item in recent_notes if isinstance(item, dict)]
        technical_terms = []
        anchor = dict(getattr(session_state, 'task_anchor', {}) or {})
        technical_terms.extend(topic_terms_from_anchor(anchor))
        technical_terms.extend([item for item in note_topics if item])
        technical_signal = bool(focus_topic) or text_relates_to_terms(text, technical_terms)
        if weak_followup and (has_recent_anchor or technical_terms):
            return True
        if technical_signal and len(compact) <= 24:
            return True
        return False


    def _should_affective_ack(self, *, session_state: Any | None, text: str = '') -> bool:
        if session_state is None:
            return False
        if self._is_practical_shift_turn(session_state=session_state, text=text):
            return False
        residue = dict(getattr(session_state, 'social_residue', {}) or {})
        if not residue:
            return False
        try:
            updated_turn = int(residue.get('updated_turn') or 0)
        except (TypeError, ValueError):
            updated_turn = 0
        try:
            strength = float(residue.get('carryover_strength') or 0.0)
        except (TypeError, ValueError):
            strength = 0.0
        thread_mode = str(residue.get('thread_mode') or '')
        bid_active = bool(residue.get('active', False)) and strength > 0.0
        previous_response_mode = str(residue.get('response_mode') or '')
        taskish_previous = previous_response_mode in {
            'analysis',
            'task',
            'debug_explain',
            'system_explain',
            'task_continuation',
            'continuation_carryover',
            'directive_carryover',
            'structured_answer',
            'factual_explain',
            'social_rebalance',
        }
        if taskish_previous and strength < 0.72:
            return False
        return bid_active and thread_mode == 'affective' and strength >= 0.42 and (getattr(session_state, 'turn_count', 0) - updated_turn) <= 3

    def _is_practical_shift_turn(self, *, session_state: Any | None, text: str = '') -> bool:
        if session_state is None:
            return False
        compact = re.sub(r'\s+', '', text or '')
        latest_turn_state = getattr(session_state, 'latest_turn_state', None) or {}
        if not isinstance(latest_turn_state, dict):
            latest_turn_state = {}
        response_mode = str(latest_turn_state.get('response_mode') or '')
        if response_mode == 'task':
            return True
        user_intent = str(latest_turn_state.get('user_intent') or '')
        if user_intent == 'task':
            return True
        task_anchor = latest_turn_state.get('task_anchor') or {}
        if isinstance(task_anchor, dict):
            topic = str(task_anchor.get('topic') or '')
            if topic in {'work', 'career', 'job', 'resume', 'interview'}:
                return True
        practical_keywords = ('找工作', '求职', '简历', '面试', '投递', 'offer', '岗位', '实习', '秋招', '春招', '怎么办', '怎么做', '下一步')
        return any(token in compact for token in practical_keywords)

    def _should_task_ack_continue(self, *, session_state: Any | None) -> bool:
        if session_state is None:
            return False
        try:
            has_recent_anchor = bool(session_state.has_recent_task_anchor(max_turn_gap=3))
        except Exception:
            has_recent_anchor = False
        if has_recent_anchor:
            return True
        dialogue_state = dict(getattr(session_state, 'dialogue_state', {}) or {})
        metadata = dict(getattr(session_state, 'metadata', {}) or {})
        response_mode = str(dialogue_state.get('response_mode') or '')
        if response_mode in {'', 'chat'} and metadata.get('response_mode'):
            response_mode = str(metadata.get('response_mode') or '')
        carryover_mode = str(dialogue_state.get('carryover_mode') or '')
        if carryover_mode in {'', 'none'} and metadata.get('carryover_mode'):
            carryover_mode = str(metadata.get('carryover_mode') or '')
        return response_mode not in {'', 'chat', 'social_ack', 'phatic_short_reply', 'social_boundary_feedback'} and carryover_mode == 'task_only'

    def _resolve_requested_model(self, requested_model: str) -> ModelProfile:
        if requested_model in self.models:
            return self.models[requested_model]
        for profile in self.models.values():
            if requested_model == profile.model_name:
                return profile
        return self.models['main_assistant']

    def _looks_complex(self, text: str) -> bool:
        return self.turn_classifier.looks_complex(
            text,
            keywords=self.rules.analysis_keywords,
            complexity_phrases=self.rules.complexity_phrases,
            length_threshold=self.rules.complexity_length_threshold,
            multiline_threshold=self.rules.multiline_threshold,
            keyword_score_threshold=self.rules.keyword_score_threshold,
        )

    def _is_companion_priority_turn(self, text: str) -> bool:
        lowered = (text or '').lower()
        if self._contains_any(lowered, self.rules.companion_priority_keywords):
            return True
        if self._contains_any(lowered, self.rules.companion_emotion_keywords):
            return True
        if len(text) >= 28 and not self._looks_complex(text):
            return True
        return False

    def _is_fast_companion_turn(self, text: str) -> bool:
        compact = re.sub(r'\s+', '', text or '')
        fast_turns = {item.replace(' ', '') for item in self.rules.fast_short_turns}
        if compact in fast_turns:
            return True
        if len(compact) <= 6 and compact in {'嗯', '哦', '好', '行', '在', '收到'}:
            return True
        return False

    @staticmethod
    def _contains_any(text: str, patterns: list[str]) -> bool:
        lowered = text.lower()
        return any(pat.lower() in lowered for pat in patterns)

    @staticmethod
    def _contains_trigger(text: str, patterns: list[str]) -> bool:
        lowered = (text or '').lower()
        for pat in patterns:
            pat_lower = pat.lower()
            if pat_lower.startswith('/'):
                if re.search(rf"(?<![\w/]){re.escape(pat_lower)}(?![\w/])", lowered):
                    return True
            else:
                if pat_lower in lowered:
                    return True
        return False

    @staticmethod
    def _default_models() -> dict[str, ModelProfile]:
        return {
            'fast_persona': ModelProfile(
                alias='fast_persona',
                model_name='qwen3:4b',
                tier='fast',
                description='前台人格层：超短确认、轻任务、实时语音桥接。',
                preferred_for=['daily_chat', 'low_latency', 'voice_frontend'],
                tags=['default', 'persona', 'realtime'],
                capability_profile=ModelRouter._default_capability_profile_for_raw(alias='fast_persona', model_name='qwen3:4b', tier='fast'),
            ),
            'main_assistant': ModelProfile(
                alias='main_assistant',
                model_name='qwen3:8b',
                tier='strong',
                description='主助手增强层：复杂分析、关键陪伴轮次、代码、长文整理、系统设计。',
                preferred_for=['analysis', 'debug', 'coding', 'architecture', 'persona_priority'],
                tags=['core', 'deep', 'reasoning'],
                max_context_chars_hint=10000,
                max_output_tokens_hint=2048,
                capability_profile=ModelRouter._default_capability_profile_for_raw(alias='main_assistant', model_name='qwen3:8b', tier='strong'),
            ),
        }

