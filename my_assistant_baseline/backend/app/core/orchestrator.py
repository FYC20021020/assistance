from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from backend.app.core.glossary import ProjectGlossary
from backend.app.core.session_state import SessionState
from backend.app.core.reply_variation import diversify_reply_text
from backend.app.governance.policy_engine import PolicyEngine
from backend.app.memory.manager import MemoryManager
from backend.app.memory.retriever import MemoryRetriever
from backend.app.memory.session_notes import render_session_notes_block
from backend.app.models.ollama_adapter import OllamaAdapter
from backend.app.observability.redaction import SimplePrivacyClassifier
from backend.app.persona.baseline_registry import PersonaBaselineRegistry
from backend.app.persona.registry import PersonaRegistry
from backend.app.control.context_binding import bind_user_text_to_anchor, topic_terms_from_anchor
from backend.app.control.grounding import GroundingBuilder
from backend.app.control.reply_guard import ReplyGuard
from backend.app.control.response_renderer import ResponseRenderer, extract_task_core
from backend.app.control.style_controller import StyleController
from backend.app.core.persona_guard import PersonaGuard
from backend.app.core.task_guard import TaskGuard
from backend.app.core.task_planner import TaskPlan, TaskPlanner
from backend.app.schemas.core import (
    DecisionContext,
    EgressLevel,
    Envelope,
    EnvelopeType,
    GovernanceInfo,
    Provenance,
    SnapshotRecord,
    SourceType,
)
from backend.app.storage.event_log import EventLog
from backend.app.storage.snapshots import SnapshotStore
from backend.app.storage.transcript_store import TranscriptStore


@dataclass
class PreparedTurn:
    session_id: str
    text: str
    persona_id: str
    workspace_id: str
    model_name: str
    persona_profile: Any
    assessment: Any
    request_event: Any
    user_envelope_hash: str | None
    last_snapshot: SnapshotRecord | None
    used_memories: list[Any]
    recent_transcript_items_used: int
    glossary_terms_used: list[str]
    response_mode: str = "chat"
    task_plan: TaskPlan | None = None
    messages: list[dict[str, str]] = None
    prefer_low_latency: bool = True
    input_mode: str = "text"
    session_state: SessionState | None = None
    style_decision: dict[str, Any] | None = None


def _strip_stage_directions(text: str) -> str:
    cleaned = re.sub(r"[（(][^（）()]{0,20}[)）]", "", text)
    cleaned = re.sub(r"\*[^*]{0,20}\*", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _soften_voice_reply_text(text: str, *, allow_light_emotion: bool = True) -> str:
    cleaned = _strip_stage_directions(text or "")
    cleaned = re.sub(r"([!?！？。])\1{2,}", r"\1\1", cleaned)
    cleaned = re.sub(r"([啊呀哼欸诶唔哦呜])\1{2,}", r"\1\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return ""
    if not allow_light_emotion:
        cleaned = re.sub(r"^[啊呀哼欸诶唔哦呜]+", "", cleaned).strip()
    return cleaned


def _limit_sentence_count(text: str, *, max_sentences: int = 3) -> str:
    parts = [part.strip() for part in re.split(r"(?<=[。！？!?])", text) if part.strip()]
    if len(parts) <= max_sentences:
        return text.strip()
    return "".join(parts[:max_sentences]).strip()


def _looks_meta_reply(text: str) -> bool:
    normalized = unicodedata.normalize("NFKC", text or "").strip().lower()
    if not normalized:
        return False
    patterns = [
        r"^首先[，,]",
        r"^用户说",
        r"^作为本地优先",
        r"^最近会话",
        r"^风格规则",
        r"^语音模式规则",
        r"^关键点",
        r"^可见回复规则",
        r"^权限设定",
        r"我需要(?:先)?(?:分析|根据)",
        r"根据角色设定",
        r"内部参考",
        r"提示词",
        r"最近会话摘要",
        r"当前这句话的语义",
    ]
    return any(re.search(pattern, normalized) for pattern in patterns)


def _is_social_mode(response_mode: str) -> bool:
    return response_mode in {"social_ack", "phatic_short_reply", "social_boundary_feedback", "affective_ack"}


def _shape_social_reply(*, reply_text: str, response_mode: str, input_mode: str, prefer_low_latency: bool) -> str:
    cleaned = _soften_voice_reply_text(reply_text or "", allow_light_emotion=True)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if response_mode == "social_boundary_feedback":
        cleaned = re.sub(r"你是不是最近心情不太好[？?]?", "", cleaned)
        cleaned = re.sub(r"你其实也有点在意我刚才那句话[？?]?", "", cleaned)
        cleaned = re.sub(r"你是在说刚才那句关于[^。！？!?]*[？?]?", "", cleaned)
        cleaned = re.sub(r"我早就直接戳破你了[。！？!?]?", "", cleaned)
        cleaned = re.sub(r"笨蛋[，,]?", "", cleaned)
        cleaned = re.sub(r"敷衍我吗[？?]?", "", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip(' ，,；;')
    max_sentences = 2 if response_mode in {"social_ack", "phatic_short_reply", "affective_ack"} else 3
    if prefer_low_latency or input_mode in {"voice", "audio"}:
        max_sentences = min(max_sentences, 2)
    cleaned = _limit_sentence_count(cleaned, max_sentences=max_sentences)
    return cleaned.strip()


def _build_grounding_block(*, session_state: SessionState | None, last_snapshot: SnapshotRecord | None, task_plan: TaskPlan, user_text: str) -> str:
    sections: list[str] = []
    sections.append("事实锚点（高优先级，只允许基于这些事实组织回答；不知道就直接说不知道，禁止脑补未接入技术栈）：")
    sections.append(f"- 当前任务模式：{task_plan.response_mode}")
    if task_plan.required_sections:
        sections.append("- 当前任务应覆盖：" + "、".join(task_plan.required_sections))
    if session_state is not None:
        dialogue_state = getattr(session_state, "dialogue_state", {}) or {}
        persona_state = getattr(session_state, "persona_state", {}) or {}
        input_state = getattr(session_state, "input_state", {}) or {}
        sections.append(f"- 当前会话 persona：{persona_state.get('active_persona_id') or session_state.active_persona_id}")
        sections.append(f"- 当前模型别名：{persona_state.get('active_model_alias') or session_state.active_model_alias}")
        sections.append(f"- 当前会话 response_mode：{dialogue_state.get('response_mode') or session_state.metadata.get('response_mode') or 'chat'}")
        if dialogue_state.get("task_contract"):
            sections.append("- 当前会话 task_contract：" + "、".join(str(x) for x in dialogue_state.get("task_contract") or []))
        if input_state.get("last_reliable_user_text"):
            sections.append(f"- 最近可靠用户输入：{str(input_state.get('last_reliable_user_text'))[:120]}")
        if input_state.get("last_turn_needs_confirmation"):
            sections.append("- 上一轮语音/输入存在待确认状态")
    if last_snapshot is not None:
        snap = last_snapshot.state or {}
        if snap.get("response_mode"):
            sections.append(f"- 最近 snapshot response_mode：{snap.get('response_mode')}")
        if snap.get("task_contract"):
            sections.append("- 最近 snapshot task_contract：" + "、".join(str(x) for x in snap.get("task_contract") or []))
    normalized = unicodedata.normalize("NFKC", user_text or "")
    if any(token in normalized for token in ["日志", "报错", "traceback", "error", "debug"]):
        sections.append("- 用户当前问题与日志/报错/调试有关，应优先解释已观察到的问题与修正方向")
    return "\n".join(sections)



def _build_anchor_runtime_block(*, session_state: SessionState | None, user_text: str) -> tuple[str, str, bool, list[str]]:
    if session_state is None:
        return '', user_text, False, []
    anchor = dict(getattr(session_state, 'task_anchor', {}) or {})
    terms = topic_terms_from_anchor(anchor)
    topic = terms[0] if terms else str(anchor.get('current_topic') or '').strip()
    referent_state = getattr(session_state, 'referent_state', {})
    action_plan_state = getattr(session_state, 'action_plan_state', {})
    bind = bind_user_text_to_anchor(
        user_text,
        anchor,
        current_turn=session_state.turn_count,
        referent_state=referent_state,
        action_plan_state=action_plan_state,
    )
    if not bind.get('bound_to_anchor') and not topic:
        return '', user_text, False, terms
    if not bind.get('bound_to_anchor'):
        return '', user_text, False, terms
    if not topic:
        topic = str(bind.get('topic') or '').strip()
        if topic and topic not in terms:
            terms = [topic, *terms]
    referent = bind.get('bound_referent') or (getattr(session_state, 'recent_referent', lambda **_: None)(max_turn_gap=2) if hasattr(session_state, 'recent_referent') else None)
    referent_line = ''
    if isinstance(referent, dict) and str(referent.get('label') or '').strip():
        referent_line = f"- 最近近指对象：{str(referent.get('label') or '').strip()}\n"
    current_step = getattr(session_state, 'current_action_step', lambda: None)() if session_state is not None else None
    next_step = getattr(session_state, 'next_action_step', lambda: None)() if session_state is not None else None
    step_line = ''
    if current_step or next_step:
        step_line = f"- 当前步骤链：当前={current_step or '未定'}；下一步={next_step or current_step or '未定'}\n"
    prompt = (
        '线程级任务锚点（高优先级）:\n'
        f'- 当前主题：{topic}\n'
        f'- 当前意图：{anchor.get("intent") or anchor.get("response_mode") or "task"}\n'
        f'- 用户当前追问应优先绑定到最近一两轮的主题/对象，而不是跳回更早的话题。\n'
        f'{referent_line}'
        f'{step_line}'
        f'- 仍未完成：{anchor.get("open_loop") or anchor.get("unresolved_question") or "继续围绕当前主题往下答"}'
    )
    effective_query = str(bind.get('bound_text') or user_text or '').strip()
    return prompt, effective_query, True, terms

def _infer_turn_intent(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "").strip().lower()
    compact = re.sub(r"\s+", "", normalized)
    if not compact:
        return "empty"
    if compact in {"你好", "你好啊", "你好呀", "在吗", "还在吗", "早", "晚上好"}:
        return "greeting"
    if any(token in normalized for token in ["你怎么样了", "你还好吗", "你没事吧", "你还在吗", "你是不是出问题了"]):
        return "status_check"
    if any(token in normalized for token in ["刚才怎么", "怪怪的", "模板", "不对劲", "别扭", "出问题"]):
        return "meta_feedback"
    if any(token in normalized for token in ["烦", "难受", "累", "委屈", "焦虑", "想哭", "陪我聊", "聊聊", "说说"]):
        return "emotional"
    if len(compact) <= 10:
        return "short"
    return "general"


def _persona_rescue_reply(*, persona_id: str, user_text: str, prefer_low_latency: bool, input_mode: str) -> str:
    intent = _infer_turn_intent(user_text)
    pid = (persona_id or "").strip().lower()
    if pid == "companion_main":
        table = {
            "greeting": "嗯，听到了。你好啊。",
            "status_check": "我还在，刚才那下回得有点僵，现在正常了。你呢？",
            "meta_feedback": "对，刚才那句确实怪。别管它了，你现在接着说，我这次好好接。",
            "emotional": "我在。刚才那句没接稳，这次不绕了，你直接说。",
            "short": "在，听着呢。你接着说。",
            "general": "刚才那句不太像我。现在重新来，你直接说。",
            "empty": "我在。",
        }
        reply = table.get(intent, table["general"])
        if prefer_low_latency or input_mode in {"voice", "audio"}:
            return _limit_sentence_count(reply, max_sentences=2)
        return reply
    if pid == "omniscient":
        table = {
            "greeting": "我在呢。你好。",
            "status_check": "我没事，只是刚才那句失了准头。现在可以继续。",
            "meta_feedback": "刚才那句有点失真，我收回来。你继续，我这次顺着你。",
            "emotional": "我在，慢一点说也没关系。你先把最想说的那句交给我。",
            "short": "我在，继续吧。",
            "general": "刚才那句偏了。现在回到你这边，你继续说。",
            "empty": "我在。",
        }
        return table.get(intent, table["general"])
    table = {
        "greeting": "你好，我在。",
        "status_check": "我在，刚才那句回复不自然，现在恢复了。",
        "meta_feedback": "刚才那句表达不对，我重新接。你继续说。",
        "emotional": "我在。你直接说重点，我认真接着。",
        "short": "在，请继续。",
        "general": "刚才那句不合适，我重新回答。",
        "empty": "我在。",
    }
    return table.get(intent, table["general"])


def _shape_companion_reply(*, reply_text: str, prefer_low_latency: bool, input_mode: str) -> str:
    cleaned = reply_text.strip()
    if not cleaned:
        return ""
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ，,；;")
    cleaned = re.sub(r"([!?！？。])\1{2,}", r"\1\1", cleaned)
    cleaned = re.sub(r"([啊呀哼欸诶唔哦呜])\1{2,}", r"\1\1", cleaned)
    if prefer_low_latency or input_mode in {"voice", "audio"}:
        cleaned = _limit_sentence_count(cleaned, max_sentences=3)
    else:
        cleaned = _limit_sentence_count(cleaned, max_sentences=4)
    return cleaned


def _derive_speech_style(*, reply_text: str, prepared: PreparedTurn) -> dict[str, Any]:
    persona_id = (prepared.persona_id or "").strip().lower()
    style_tags = []
    if getattr(prepared.persona_profile, "voice_profile", None) is not None:
        style_tags = list(getattr(prepared.persona_profile.voice_profile, "style_tags", []) or [])

    text = reply_text or ""
    question_like = "?" in text or "？" in text
    exclaim_like = "!" in text or "！" in text
    soft_like = any(token in text for token in ["我在", "没事", "别急", "先", "慢慢来", "好", "嗯"])

    emotion = "neutral"
    intensity = 0.26
    pace = 1.0
    pitch = 1.0
    warmth = 0.52
    ending_softness = 0.55

    if persona_id == "companion_main" or "tsundere" in style_tags:
        emotion = "playful_tsundere"
        intensity = 0.36 if exclaim_like or question_like else 0.30
        pace = 1.04 if prepared.prefer_low_latency else 1.01
        pitch = 1.03
        warmth = 0.50
        ending_softness = 0.68 if soft_like else 0.58
    elif soft_like:
        emotion = "soft_comfort"
        intensity = 0.34
        pace = 0.98
        pitch = 1.01
        warmth = 0.66
        ending_softness = 0.76
    elif exclaim_like:
        emotion = "bright_excited"
        intensity = 0.42
        pace = 1.05
        pitch = 1.04
        warmth = 0.55
        ending_softness = 0.42

    return {
        "emotion": emotion,
        "intensity": round(max(0.0, min(1.0, intensity)), 2),
        "pace": round(max(0.85, min(1.2, pace)), 2),
        "pitch": round(max(0.85, min(1.2, pitch)), 2),
        "warmth": round(max(0.0, min(1.0, warmth)), 2),
        "ending_softness": round(max(0.0, min(1.0, ending_softness)), 2),
        "text_emotion_budget": "light",
        "source": "rule_heuristic",
    }

def _build_support_transition_prompt(*, session_state: SessionState, response_mode: str) -> str | None:
    residue = dict(getattr(session_state, 'social_residue', {}) or {})
    if not residue.get('active'):
        return None
    try:
        strength = float(residue.get('carryover_strength') or 0.0)
    except (TypeError, ValueError):
        strength = 0.0
    if strength < 0.18:
        return None
    bridge_hint = str(residue.get('bridge_hint') or '')
    if response_mode in {'social_ack', 'phatic_short_reply', 'affective_ack'}:
        if bridge_hint == 'comfort_then_lighten':
            return '用户此刻要的是先接住，再稍微轻一点。避免直接切到分析。'
        return '用户此刻更需要被接住。先回应感受，再往下展开。'
    if response_mode in {'analysis', 'task', 'debug_explain', 'system_explain', 'task_continuation', 'continuation_carryover', 'directive_carryover', 'structured_answer', 'factual_explain', 'social_rebalance'}:
        if strength >= 0.72:
            if bridge_hint == 'comfort_then_lighten':
                return '上一轮仍有很强的情绪余温。当前即使转任务，也先用一句轻柔承接，再进入正文；承接只占一句，不要长篇重复安慰。'
            return '上一轮仍有很强的情绪余温。当前即使转任务，也先用一句接住对方，再进入步骤或分析；承接只占一句，不要长篇重复安慰。'
        return '上一轮还残留少量情绪余温。开头语气可以稍微软一点，但要很快进入具体回答。'
    return None


class Orchestrator:
    def __init__(
        self,
        *,
        policy_engine: PolicyEngine,
        classifier: SimplePrivacyClassifier,
        event_log: EventLog,
        snapshots: SnapshotStore,
        memory_manager: MemoryManager,
        memory_retriever: MemoryRetriever,
        ollama: OllamaAdapter,
        default_model: str,
        persona_registry: PersonaRegistry,
        transcript_store: TranscriptStore | None = None,
        glossary: ProjectGlossary | None = None,
    ) -> None:
        self.policy_engine = policy_engine
        self.classifier = classifier
        self.event_log = event_log
        self.snapshots = snapshots
        self.memory_manager = memory_manager
        self.memory_retriever = memory_retriever
        self.ollama = ollama
        self.default_model = default_model
        self.persona_registry = persona_registry
        self.transcript_store = transcript_store
        self.glossary = glossary or ProjectGlossary.default()
        self.persona_baselines = PersonaBaselineRegistry(persona_registry.persona_dir)
        self.persona_guard = PersonaGuard(self.persona_baselines)
        self.task_planner = TaskPlanner()
        self.task_guard = TaskGuard()
        self.reply_guard = ReplyGuard(task_guard=self.task_guard, persona_guard=self.persona_guard)
        self.grounding_builder = GroundingBuilder()
        self.response_renderer = ResponseRenderer()
        self.style_controller = StyleController()

    def prepare_turn(
        self,
        *,
        session_id: str,
        text: str,
        persona_id: str = "core",
        workspace_id: str = "default",
        model: str | None = None,
        session_state: SessionState | None = None,
        prefer_low_latency: bool = True,
        input_mode: str = "text",
    ) -> PreparedTurn:
        persona_profile = self.persona_registry.get_profile(persona_id)
        response_mode = "chat"
        cognitive_persona_id = persona_id
        if session_state is not None:
            response_mode = str(getattr(session_state, "response_mode", None) or session_state.metadata.get("response_mode") or "chat")
            dialogue_state = getattr(session_state, "dialogue_state", {}) or {}
            cognitive_persona_id = str(dialogue_state.get("cognitive_persona_id") or session_state.metadata.get("cognitive_persona_id") or persona_id)
        anchor_runtime_block, effective_query_text, anchor_bound, anchor_terms = _build_anchor_runtime_block(session_state=session_state, user_text=text)
        task_plan = self.task_planner.build_plan(effective_query_text, response_mode=response_mode)
        cognitive_profile = self.persona_registry.get_profile(cognitive_persona_id)
        assessment = self.classifier.assess(text, source_type=SourceType.USER)

        user_env = Envelope(
            type=EnvelopeType.USER_MESSAGE,
            content=text,
            provenance=Provenance(source_type=SourceType.USER, source_ref=session_id),
            governance=GovernanceInfo(
                privacy_level=assessment.level,
                trust_level=assessment.trust_level,
                egress_cap=EgressLevel.LOCAL_ONLY,
                allow_logging=assessment.recommended_log_mode,
            ),
            tags=assessment.tags,
        ).ensure_hash()

        request_event = self.event_log.append(
            kind="request_received",
            session_id=session_id,
            workspace_id=workspace_id,
            persona_id=persona_id,
            envelope=user_env,
            payload={"assessment": assessment.model_dump(mode="json")},
        )

        last_snapshot = self.snapshots.load(scope="session", key=session_id)

        decision_ctx = DecisionContext(
            session_id=session_id,
            workspace_id=workspace_id,
            persona_id=persona_id,
            destination_egress=EgressLevel.LOCAL_ONLY,
            meta={
                "is_omniscient": persona_profile.is_omniscient,
                "persona_display_name": persona_profile.display_name,
                "cross_persona_read_mode": persona_profile.memory_behavior.cross_persona_read_mode,
                "private_memory_exposure_policy": persona_profile.memory_behavior.private_memory_exposure_policy,
            },
        )
        memory_context, used_memories = self.memory_retriever.build_context(
            query=effective_query_text,
            ctx=decision_ctx,
            limit=(3 if persona_profile.is_omniscient else 2) if prefer_low_latency else (6 if persona_profile.is_omniscient else 5),
            max_chars=(720 if persona_profile.is_omniscient else 480) if prefer_low_latency else (1500 if persona_profile.is_omniscient else 1200),
        )
        if _is_social_mode(response_mode):
            memory_context = ""
            used_memories = []
        if response_mode == 'factual_explain':
            memory_context = ""
            used_memories = []

        recent_transcript_context = ""
        recent_transcript_items_used = 0
        if self.transcript_store is not None:
            recent_limit = 1 if (prefer_low_latency and persona_id == "companion_main") else (2 if prefer_low_latency else 4)
            recent_max_chars = 320 if (prefer_low_latency and persona_id == "companion_main") else (420 if prefer_low_latency else 1200)
            if session_state is not None and list(getattr(session_state, 'dialogue_state', {}).get('session_notes') or []):
                recent_limit = max(1, recent_limit - 1)
                recent_max_chars = max(180, int(recent_max_chars * 0.7))
            explicit_recall = any(token in text for token in ['刚才', '上一句', '前面', '你刚刚', '还记得'])
            if response_mode in {"reply_clarification", "user_correction", "social_boundary_feedback", "analysis", "task", "debug_explain", "system_explain", "factual_explain"}:
                recent_transcript_context, recent_transcript_items_used = self.transcript_store.render_recent_factual_context(
                    session_id,
                    limit=min(2, recent_limit + 1),
                    max_chars=max(220, recent_max_chars),
                )
            elif response_mode in {"social_ack", "phatic_short_reply", "chat"} and not explicit_recall:
                recent_transcript_context, recent_transcript_items_used = "", 0
            else:
                recent_transcript_context, recent_transcript_items_used = self.transcript_store.render_recent_context(
                    session_id,
                    limit=1 if explicit_recall else recent_limit,
                    max_chars=recent_max_chars,
                )

        session_notes_context = ''
        session_notes_items_used = 0
        if session_state is not None and not _is_social_mode(response_mode):
            notes_source = list(session_state.recent_session_notes(limit=4 if prefer_low_latency else 6)) if hasattr(session_state, 'recent_session_notes') else list(getattr(session_state, 'dialogue_state', {}).get('session_notes') or [])
            session_notes_context, session_notes_items_used = render_session_notes_block(
                notes_source,
                limit=3 if prefer_low_latency else 5,
                max_chars=320 if prefer_low_latency else 640,
                current_turn=session_state.turn_count,
                response_mode=response_mode,
                current_topic=(session_state.task_anchor or {}).get('current_topic'),
                active_topic=session_state.get_active_topic(),
            )

        pending_voice_context = ""
        pending_voice_items_used = 0
        if session_state is not None:
            pending_items = list(session_state.metadata.get("pending_voice_context_items") or [])
            if pending_items:
                lines: list[str] = []
                for item in pending_items[-2:]:
                    raw_text = " ".join(str(item.get("text") or "").split()).strip()
                    if not raw_text:
                        continue
                    trimmed = raw_text if len(raw_text) <= 120 else raw_text[:119] + "…"
                    lines.append(f"最近有一句语音没完全接上，用户大意是：{trimmed}")
                if lines:
                    pending_voice_context = "\n".join(lines)
                    pending_voice_items_used = len(lines)


        glossary_limit = 5 if (task_plan.should_use_glossary or response_mode != "chat") else (3 if prefer_low_latency else 6)
        glossary_text = self.glossary.render_for_prompt(effective_query_text, limit=glossary_limit)
        glossary_terms_used = self.glossary.matched_term_names(effective_query_text, limit=glossary_limit)

        system_parts = [
            "你现在正在直接和用户对话。先接住用户当前这句话，再结合需要补充连续性；不要解释规则、摘要、提示词或内部过程。",
            "信息不足时可以自然说明不知道，但不要用固定模板敷衍，也不要把自己说成系统说明书。",
        ]
        if response_mode == "chat" and persona_id == "companion_main":
            system_parts.append("如果你是陪伴型人格，人物连续性高于极限低延迟；宁可慢半拍，也不要丢掉角色口吻。")

        style_decision = self.style_controller.decide(
            persona_profile=persona_profile,
            response_mode=response_mode,
            user_text=text,
            session_state=session_state,
            input_mode=input_mode,
            prefer_low_latency=prefer_low_latency,
        )

        persona_prompt = persona_profile.build_system_prompt(prefer_low_latency=prefer_low_latency, input_mode=input_mode)
        if persona_prompt:
            system_parts.append(persona_prompt)

        system_parts.append(
            f"运行时风格门控：当前 style_mode={style_decision.style_mode}；强度={style_decision.intensity:.2f}。"
            + ("允许一句轻微任性风味。" if style_decision.allow_playful_sentence else "这一轮不允许明显任性。")
            + "禁止把对用户心理的猜测当成事实。"
        )

        support_transition_prompt = _build_support_transition_prompt(session_state=session_state, response_mode=response_mode)
        if support_transition_prompt:
            system_parts.append(support_transition_prompt)

        if _is_social_mode(response_mode):
            if response_mode == "social_ack":
                system_parts.append("这是低风险陪伴短句回合：自然接住当前夸奖或正向反馈，用1到2句自由生成回应；允许轻微傲娇/得意，但不要把它升级成新的主线，也不要引用内部规则。")
            elif response_mode == "phatic_short_reply":
                system_parts.append("这是轻接话回合：简短回应即可，不要扩展，不要自动续写上一主题。")
            elif response_mode == "affective_ack":
                system_parts.append("这是情绪/关系线程里的最小回应承接：用户刚刚只给了一个很短的回应，但这句回应默认是接在你上一句情绪表达后面的。不要重新判断用户是不是有事，不要说“怎么突然这么简短”，而是顺着你上一句已经建立的情绪和人格继续接下去。")
            elif response_mode == "social_boundary_feedback":
                system_parts.append("这是边界反馈回合：用户在提示你刚才的口气或理解方式让他不舒服。先收一下、轻微致歉或承认偏了，再把选择权还给用户；禁止反问用户是不是心情不好，禁止继续沿旧社交锚点发挥。")
        elif response_mode != "chat":
            cognitive_prompt = cognitive_profile.build_system_prompt(prefer_low_latency=False, input_mode=input_mode)
            if cognitive_prompt and cognitive_persona_id != persona_id:
                system_parts.append("认知执行人格补充（用于完成任务正文）：\n" + cognitive_prompt)
            system_parts.append(task_plan.as_prompt_block())
            system_parts.append(
                self.grounding_builder.build(
                    session_state=session_state,
                    last_snapshot=last_snapshot,
                    task_plan=task_plan,
                    user_text=text,
                )
            )
            if persona_id == "companion_main":
                system_parts.append("允许保留一句轻微陪伴口吻作为开头或结尾，但正文必须以主助手式结构完成任务，禁止整段撒娇、打岔或只做气口铺垫。")
            if response_mode == "system_explain":
                system_parts.append("这是当前项目/文件架构解释回合：优先引用事实锚点里的真实目录快照和已知模块；禁止退回通用语音助手模板。")
            if response_mode in {"reply_clarification", "user_correction"}:
                system_parts.append("这是纠错/澄清回合：先校正事实，再给修正表达。允许带一句轻微道歉口吻，但禁止把纠错请求改写成新的关系剧情或错误主题。")
            system_parts.append("当前如果用户在问项目/架构/代码/控制面/short-term state/task anchor/session note/session compaction，一律只围绕当前用户句子、任务锚点和高信号会话摘要回答；禁止带入夸奖、养猫、关系玩笑、生活话题或 assistant 自己上一轮的联想。")

        if glossary_text and not _is_social_mode(response_mode) and (task_plan.should_use_glossary or glossary_terms_used):
            system_parts.append(glossary_text)

        if session_notes_context and not _is_social_mode(response_mode):
            system_parts.append(
                "线程级会话摘要（高信号压缩版，仅用于保持当前任务连续性，禁止逐字复述）：\n"
                + session_notes_context
            )

        if pending_voice_context and not _is_social_mode(response_mode):
            system_parts.append(
                "语音连续性提示（内部摘要，仅用于补足刚才没完全接上的那句，禁止逐字复述或解释这段摘要）：\n"
                + pending_voice_context
            )

        if recent_transcript_context and not (response_mode in {"social_ack", "phatic_short_reply"}):
            system_parts.append(
                "最近会话上下文（内部摘要，仅用于保持连续性，禁止逐字复述或解释这段摘要）：\n"
                + recent_transcript_context
            )

        if memory_context:
            system_parts.append("可用记忆（已通过治理过滤）：\n" + memory_context)

        system_prompt = "\n\n".join(system_parts)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": text},
        ]

        self.event_log.append(
            kind="context_assembled",
            session_id=session_id,
            workspace_id=workspace_id,
            persona_id=persona_id,
            payload={
                "memory_items_used": len(used_memories),
                "recent_transcript_items_used": recent_transcript_items_used,
                "pending_voice_items_used": pending_voice_items_used,
                "session_notes_items_used": session_notes_items_used,
                "had_prior_snapshot": last_snapshot is not None,
                "persona_is_omniscient": persona_profile.is_omniscient,
                "voice_profile_id": persona_profile.voice_profile.voice_profile_id if persona_profile.voice_profile else None,
                "glossary_terms_used": glossary_terms_used,
                "response_mode": response_mode,
                "task_contract": task_plan.required_sections,
                "cognitive_persona_id": cognitive_persona_id,
                "session_turn_count": session_state.turn_count if session_state is not None else None,
                "style_decision": style_decision.to_dict(),
            },
        )

        model_name = model or self.default_model
        return PreparedTurn(
            session_id=session_id,
            text=text,
            persona_id=persona_id,
            workspace_id=workspace_id,
            model_name=model_name,
            persona_profile=persona_profile,
            assessment=assessment,
            request_event=request_event,
            user_envelope_hash=user_env.hash,
            last_snapshot=last_snapshot,
            used_memories=used_memories,
            recent_transcript_items_used=recent_transcript_items_used,
            glossary_terms_used=glossary_terms_used,
            response_mode=response_mode,
            task_plan=task_plan,
            messages=messages,
            prefer_low_latency=prefer_low_latency,
            input_mode=input_mode,
            session_state=session_state,
            style_decision=style_decision.to_dict(),
        )

    def finalize_turn(
        self,
        *,
        prepared: PreparedTurn,
        reply_text: str,
        remember: bool = False,
        auto_candidate: bool = True,
        llm_options: dict[str, Any] | None = None,
    ) -> dict:
        allow_light_emotion = prepared.input_mode in {"voice", "audio"} or prepared.prefer_low_latency
        raw_reply_text = (reply_text or "").strip()
        reply_text = _soften_voice_reply_text(raw_reply_text, allow_light_emotion=allow_light_emotion)

        dialogue_state = getattr(prepared.session_state, 'dialogue_state', {}) if prepared.session_state is not None else {}
        reasoning_tier = str(dialogue_state.get('reasoning_tier') or 'lite')
        grounding_required = bool(dialogue_state.get('grounding_required', False))
        persona_scope = str(dialogue_state.get('persona_scope') or ('task_wrap_only' if prepared.response_mode != 'chat' else 'full_social'))
        carryover_mode = str(dialogue_state.get('carryover_mode') or ('task_only' if prepared.response_mode != 'chat' else 'none'))
        style_decision = dict(prepared.style_decision or {})
        dual_stage_modes = {'analysis', 'task', 'debug_explain', 'system_explain', 'factual_explain'}
        dual_stage_enabled = prepared.response_mode in dual_stage_modes

        if _looks_meta_reply(reply_text):
            self.event_log.append(
                kind="meta_reply_suppressed",
                session_id=prepared.session_id,
                workspace_id=prepared.workspace_id,
                persona_id=prepared.persona_id,
                payload={"reply_preview": reply_text[:240]},
            )
            reply_text = _persona_rescue_reply(
                persona_id=prepared.persona_id,
                user_text=prepared.text,
                prefer_low_latency=prepared.prefer_low_latency,
                input_mode=prepared.input_mode,
            )

        if dual_stage_enabled:
            core_text = extract_task_core(
                reply_text=reply_text,
                required_sections=(prepared.task_plan.required_sections if prepared.task_plan is not None else None),
            )
            if core_text and core_text != reply_text:
                self.event_log.append(
                    kind='task_core_extracted',
                    session_id=prepared.session_id,
                    workspace_id=prepared.workspace_id,
                    persona_id=prepared.persona_id,
                    payload={'before_preview': reply_text[:200], 'after_preview': core_text[:200], 'response_mode': prepared.response_mode},
                )
            reply_text = self.response_renderer.render(
                persona_id=prepared.persona_id,
                base_answer=core_text or reply_text,
                task_mode=prepared.response_mode,
                persona_scope=persona_scope,
                reasoning_tier=reasoning_tier,
                input_mode=prepared.input_mode,
                prefer_low_latency=prepared.prefer_low_latency,
                context={'required_sections': prepared.task_plan.required_sections if prepared.task_plan is not None else []},
                style_decision=style_decision,
            )

        if prepared.response_mode in {'reply_clarification', 'user_correction', 'repair'}:
            reply_text = extract_task_core(
                reply_text=reply_text,
                required_sections=(prepared.task_plan.required_sections if prepared.task_plan is not None else None),
            )
            if prepared.persona_id == 'companion_main':
                rendered_correction = self.response_renderer.render(
                    persona_id=prepared.persona_id,
                    base_answer=reply_text,
                    task_mode=prepared.response_mode,
                    persona_scope='task_wrap_only',
                    reasoning_tier=reasoning_tier,
                    input_mode=prepared.input_mode,
                    prefer_low_latency=prepared.prefer_low_latency,
                    context={'required_sections': prepared.task_plan.required_sections if prepared.task_plan is not None else []},
                    style_decision=style_decision,
                )
                if rendered_correction:
                    reply_text = rendered_correction

        if prepared.persona_id == "companion_main" and _is_social_mode(prepared.response_mode):
            reply_text = _shape_social_reply(
                reply_text=reply_text,
                response_mode=prepared.response_mode,
                input_mode=prepared.input_mode,
                prefer_low_latency=prepared.prefer_low_latency,
            )
        elif prepared.persona_id == "companion_main" and prepared.response_mode == "chat":
            reply_text = _shape_companion_reply(
                reply_text=reply_text,
                prefer_low_latency=prepared.prefer_low_latency,
                input_mode=prepared.input_mode,
            )

        if not reply_text:
            reply_text = _persona_rescue_reply(
                persona_id=prepared.persona_id,
                user_text=prepared.text,
                prefer_low_latency=prepared.prefer_low_latency,
                input_mode=prepared.input_mode,
            )

        if prepared.session_state is not None:
            prepared.session_state.set_style_state(
                style_mode=str(style_decision.get('style_mode') or 'strict'),
                intensity=float(style_decision.get('intensity') or 0.0),
                reason=str(style_decision.get('reason') or 'finalize_turn'),
                allow_playful_sentence=bool(style_decision.get('allow_playful_sentence', False)),
                max_visible_playful_sentences=int(style_decision.get('max_visible_playful_sentences') or 0),
                user_repair_increment=1 if prepared.response_mode in {'reply_clarification', 'user_correction', 'social_boundary_feedback'} else 0,
                low_confidence_increment=0,
            )

        persona_guard_report = self.persona_guard.evaluate(
            persona_id=prepared.persona_id,
            user_text=prepared.text,
            reply_text=reply_text,
            response_mode=prepared.response_mode,
            persona_scope=persona_scope,
        )
        if persona_guard_report.action == "replace":
            self.event_log.append(
                kind="persona_baseline_guard_triggered",
                session_id=prepared.session_id,
                workspace_id=prepared.workspace_id,
                persona_id=prepared.persona_id,
                payload={
                    "severity": persona_guard_report.severity,
                    "flags": persona_guard_report.flags,
                    "reply_preview": reply_text[:240],
                },
            )
            reply_text = _persona_rescue_reply(
                persona_id=prepared.persona_id,
                user_text=prepared.text,
                prefer_low_latency=prepared.prefer_low_latency,
                input_mode=prepared.input_mode,
            )
            if prepared.persona_id == "companion_main" and prepared.response_mode == "chat":
                reply_text = _shape_companion_reply(
                    reply_text=reply_text,
                    prefer_low_latency=prepared.prefer_low_latency,
                    input_mode=prepared.input_mode,
                )
            persona_guard_report = self.persona_guard.evaluate(
                persona_id=prepared.persona_id,
                user_text=prepared.text,
                reply_text=reply_text,
                response_mode=prepared.response_mode,
                persona_scope=persona_scope,
            )

        reply_guard_report = self.reply_guard.evaluate(
            task_plan=prepared.task_plan or TaskPlan(),
            persona_id=prepared.persona_id,
            user_text=prepared.text,
            reply_text=reply_text,
            response_mode=prepared.response_mode,
            persona_scope=persona_scope,
        )

        memory_command_detected = remember or self._is_explicit_memory_command(prepared.text)
        memory_written_id: str | None = None
        memory_kind: str | None = None
        memory_layer: str | None = None
        memory_scope: str | None = None
        memory_rationale: str | None = None
        candidate_captured = False
        candidate_promoted = False
        candidate_memory_id: str | None = None
        memory_write_outcome: str | None = None

        if memory_command_detected:
            memory_payload = self._extract_memory_payload(prepared.text)
            memory_assessment = self.classifier.assess(memory_payload, source_type=SourceType.USER)
            mem_env = Envelope(
                type=EnvelopeType.MEMORY_ITEM,
                content=memory_payload,
                provenance=Provenance(source_type=SourceType.USER, source_ref=prepared.request_event.event_id),
                governance=GovernanceInfo(
                    privacy_level=memory_assessment.level,
                    trust_level=memory_assessment.trust_level,
                    egress_cap=EgressLevel.LOCAL_ONLY,
                    allow_logging=memory_assessment.recommended_log_mode,
                ),
                tags=memory_assessment.tags,
            ).ensure_hash()

            memory_decision, written, classification = self.memory_manager.save_explicit_memory(
                envelope=mem_env,
                session_id=prepared.session_id,
                workspace_id=prepared.workspace_id,
                persona_id=prepared.persona_id,
                source_event_id=prepared.request_event.event_id,
            )
            memory_kind = classification.kind.value
            memory_layer = classification.layer.value
            memory_scope = classification.scope.value
            memory_rationale = classification.rationale

            self.event_log.append(
                kind="memory_write_attempted",
                session_id=prepared.session_id,
                workspace_id=prepared.workspace_id,
                persona_id=prepared.persona_id,
                envelope=mem_env,
                decision=memory_decision,
                payload={
                    "write_reason": "explicit_user_memory_command",
                    "success": written is not None,
                    "kind": classification.kind.value,
                    "layer": classification.layer.value,
                    "scope": classification.scope.value,
                    "confidence": classification.confidence,
                    "rationale": classification.rationale,
                },
            )

            if written is not None:
                memory_written_id = written.memory_id
                memory_write_outcome = "written"
                reply_text = (
                    f"已记录这条信息。memory_id={memory_written_id}；kind={classification.kind.value}；"
                    f"scope={classification.scope.value}；layer={classification.layer.value}"
                )
            elif classification.should_write:
                memory_write_outcome = "denied"
                reply_text = "收到这条记忆请求，但它没有通过写入策略，所以没有被写入记忆层。"
            else:
                memory_write_outcome = "skipped"
                reply_text = "收到这条记忆请求，但当前内容过空或不够稳定，所以没有写入。"

        elif auto_candidate:
            candidate_assessment = self.classifier.assess(prepared.text, source_type=SourceType.USER)
            candidate_env = Envelope(
                type=EnvelopeType.MEMORY_ITEM,
                content=prepared.text,
                provenance=Provenance(source_type=SourceType.USER, source_ref=prepared.request_event.event_id),
                governance=GovernanceInfo(
                    privacy_level=candidate_assessment.level,
                    trust_level=candidate_assessment.trust_level,
                    egress_cap=EgressLevel.LOCAL_ONLY,
                    allow_logging=candidate_assessment.recommended_log_mode,
                ),
                tags=candidate_assessment.tags,
            ).ensure_hash()
            candidate_decision, candidate_record, classification, capture = self.memory_manager.capture_candidate_from_turn(
                envelope=candidate_env,
                session_id=prepared.session_id,
                workspace_id=prepared.workspace_id,
                persona_id=prepared.persona_id,
                source_event_id=prepared.request_event.event_id,
            )
            if candidate_record is not None:
                candidate_captured = True
                candidate_memory_id = candidate_record.memory_id
                candidate_promoted = candidate_record.layer.value != "candidate"
                self.event_log.append(
                    kind="memory_candidate_captured",
                    session_id=prepared.session_id,
                    workspace_id=prepared.workspace_id,
                    persona_id=prepared.persona_id,
                    envelope=candidate_env,
                    decision=candidate_decision,
                    payload={
                        "candidate_memory_id": candidate_record.memory_id,
                        "kind": classification.kind.value,
                        "scope": classification.scope.value,
                        "candidate_hits": candidate_record.candidate_hits,
                        "promoted": candidate_promoted,
                        "rationale": capture.rationale,
                    },
                )

        if not memory_command_detected:
            recent_assistant_texts: list[str] = []
            if self.transcript_store is not None:
                recent_assistant_texts = self.transcript_store.recent_assistant_texts(prepared.session_id, limit=3)
            varied_reply_text = diversify_reply_text(
                persona_id=prepared.persona_id,
                user_text=prepared.text,
                reply_text=reply_text,
                recent_assistant_texts=recent_assistant_texts,
            )
            if prepared.response_mode in {'reply_clarification', 'user_correction', 'repair'}:
                correction_text = extract_task_core(
                    reply_text=varied_reply_text or reply_text,
                    required_sections=(prepared.task_plan.required_sections if prepared.task_plan is not None else None),
                )
                if prepared.persona_id == 'companion_main':
                    rendered_correction = self.response_renderer.render(
                        persona_id=prepared.persona_id,
                        base_answer=correction_text,
                        task_mode=prepared.response_mode,
                        persona_scope='task_wrap_only',
                        reasoning_tier=reasoning_tier,
                        input_mode=prepared.input_mode,
                        prefer_low_latency=prepared.prefer_low_latency,
                        context={'required_sections': prepared.task_plan.required_sections if prepared.task_plan is not None else []},
                    )
                    if rendered_correction:
                        varied_reply_text = rendered_correction
                    else:
                        varied_reply_text = correction_text
                else:
                    varied_reply_text = correction_text

            if prepared.persona_id == "companion_main" and _is_social_mode(prepared.response_mode):
                varied_reply_text = _shape_social_reply(
                    reply_text=varied_reply_text,
                    response_mode=prepared.response_mode,
                    input_mode=prepared.input_mode,
                    prefer_low_latency=prepared.prefer_low_latency,
                )
            elif prepared.persona_id == "companion_main" and prepared.response_mode == "chat":
                varied_reply_text = _shape_companion_reply(
                    reply_text=varied_reply_text,
                    prefer_low_latency=prepared.prefer_low_latency,
                    input_mode=prepared.input_mode,
                )
            if varied_reply_text and varied_reply_text != reply_text:
                self.event_log.append(
                    kind="reply_variation_applied",
                    session_id=prepared.session_id,
                    workspace_id=prepared.workspace_id,
                    persona_id=prepared.persona_id,
                    payload={
                        "before_preview": reply_text[:200],
                        "after_preview": varied_reply_text[:200],
                        "recent_assistant_count": len(recent_assistant_texts),
                    },
                )
                reply_text = varied_reply_text

        speech_style = _derive_speech_style(reply_text=reply_text, prepared=prepared)
        model_assessment = self.classifier.assess(reply_text or " ", source_type=SourceType.SYSTEM)
        reply_env = Envelope(
            type=EnvelopeType.MODEL_OUTPUT,
            content=reply_text,
            provenance=Provenance(source_type=SourceType.SYSTEM, source_ref=prepared.model_name),
            governance=GovernanceInfo(
                privacy_level=model_assessment.level,
                trust_level=model_assessment.trust_level,
                egress_cap=EgressLevel.LOCAL_ONLY,
                allow_logging=model_assessment.recommended_log_mode,
            ),
            tags=model_assessment.tags,
        ).ensure_hash()

        response_event = self.event_log.append(
            kind="response_emitted",
            session_id=prepared.session_id,
            workspace_id=prepared.workspace_id,
            persona_id=prepared.persona_id,
            envelope=reply_env,
            payload={
                "model": prepared.model_name,
                "memory_items_used": len(prepared.used_memories),
                "memory_command_detected": memory_command_detected,
                "candidate_captured": candidate_captured,
                "speech_style": speech_style,
            },
        )

        snapshot = SnapshotRecord(
            scope="session",
            key=prepared.session_id,
            state={
                "last_request_event_id": prepared.request_event.event_id,
                "last_response_event_id": response_event.event_id,
                "last_user_envelope_hash": prepared.user_envelope_hash,
                "last_reply_envelope_hash": reply_env.hash,
                "persona_id": prepared.persona_id,
                "persona_display_name": prepared.persona_profile.display_name,
                "voice_profile_id": prepared.persona_profile.voice_profile.voice_profile_id if prepared.persona_profile.voice_profile else None,
                "workspace_id": prepared.workspace_id,
                "memory_items_used": len(prepared.used_memories),
                "last_memory_write_id": memory_written_id,
                "memory_command_detected": memory_command_detected,
                "last_memory_kind": memory_kind,
                "last_memory_layer": memory_layer,
                "last_memory_scope": memory_scope,
                "last_candidate_memory_id": candidate_memory_id,
                "candidate_captured": candidate_captured,
                "candidate_promoted": candidate_promoted,
                "recent_transcript_items_used": prepared.recent_transcript_items_used,
                "glossary_terms_used": prepared.glossary_terms_used,
                "response_mode": prepared.response_mode,
                "task_contract": prepared.task_plan.required_sections if prepared.task_plan is not None else [],
                "reasoning_tier": reasoning_tier,
                "grounding_required": grounding_required,
                "persona_scope": persona_scope,
                "carryover_mode": carryover_mode,
                "speech_style": speech_style,
                "input_mode": prepared.input_mode,
            },
            base_event_id=response_event.event_id,
        )
        self.snapshots.save(snapshot)

        return {
            "reply": reply_text,
            "session_id": prepared.session_id,
            "persona_id": prepared.persona_id,
            "workspace_id": prepared.workspace_id,
            "user_privacy_level": prepared.assessment.level.value,
            "reply_privacy_level": model_assessment.level.value,
            "memory_items_used": len(prepared.used_memories),
            "memory_command_detected": memory_command_detected,
            "memory_write_outcome": memory_write_outcome,
            "memory_write_id": memory_written_id,
            "snapshot_base_event_id": response_event.event_id,
            "memory_kind": memory_kind,
            "memory_layer": memory_layer,
            "memory_scope": memory_scope,
            "memory_rationale": memory_rationale,
            "candidate_captured": candidate_captured,
            "candidate_memory_id": candidate_memory_id,
            "candidate_promoted": candidate_promoted,
            "persona_display_name": prepared.persona_profile.display_name,
            "voice_profile_id": prepared.persona_profile.voice_profile.voice_profile_id if prepared.persona_profile.voice_profile else None,
            "recent_transcript_items_used": prepared.recent_transcript_items_used,
            "glossary_terms_used": prepared.glossary_terms_used,
            "response_mode": prepared.response_mode,
            "task_contract": prepared.task_plan.required_sections if prepared.task_plan is not None else [],
            "reasoning_tier": reasoning_tier,
            "grounding_required": grounding_required,
            "persona_scope": persona_scope,
            "carryover_mode": carryover_mode,
            "speech_style": speech_style,
            "persona_guard": persona_guard_report.to_public_dict(),
            "reply_guard": reply_guard_report.to_public_dict(),
        }

    def handle_user_message(
        self,
        *,
        session_id: str,
        text: str,
        persona_id: str = "core",
        workspace_id: str = "default",
        model: str | None = None,
        remember: bool = False,
        auto_candidate: bool = True,
        session_state: SessionState | None = None,
        prefer_low_latency: bool = True,
        input_mode: str = "text",
        llm_options: dict[str, Any] | None = None,
    ) -> dict:
        prepared = self.prepare_turn(
            session_id=session_id,
            text=text,
            persona_id=persona_id,
            workspace_id=workspace_id,
            model=model,
            session_state=session_state,
            prefer_low_latency=prefer_low_latency,
            input_mode=input_mode,
        )
        result = self.ollama.chat(model=prepared.model_name, messages=prepared.messages, options=llm_options)
        reply_text = result.get("message", {}).get("content", "")
        task_guard_report = self.task_guard.evaluate(
            task_plan=prepared.task_plan or TaskPlan(),
            user_text=prepared.text,
            reply_text=reply_text,
        )
        if task_guard_report.action == "retry":
            self.event_log.append(
                kind="task_guard_retry_triggered",
                session_id=prepared.session_id,
                workspace_id=prepared.workspace_id,
                persona_id=prepared.persona_id,
                payload={
                    "response_mode": prepared.response_mode,
                    "flags": task_guard_report.flags,
                    "coverage_hits": task_guard_report.coverage_hits,
                    "coverage_total": task_guard_report.coverage_total,
                },
            )
            retry_instruction = self.task_guard.build_retry_instruction(
                task_plan=prepared.task_plan or TaskPlan(),
                user_text=prepared.text,
                previous_reply=reply_text,
            )
            retry_messages = list(prepared.messages) + [{"role": "assistant", "content": reply_text}, {"role": "system", "content": retry_instruction}]
            retry_result = self.ollama.chat(model=prepared.model_name, messages=retry_messages, options=llm_options)
            retry_reply = retry_result.get("message", {}).get("content", "")
            if retry_reply:
                reply_text = retry_reply
        return self.finalize_turn(
            prepared=prepared,
            reply_text=reply_text,
            remember=remember,
            auto_candidate=auto_candidate,
        )

    def _is_explicit_memory_command(self, text: str) -> bool:
        lowered = unicodedata.normalize("NFKC", text).strip().lower()
        patterns = [
            r"^(请记住|帮我记住|记住|保存这个偏好|把这个记下来|remember this|please remember|save this to memory)",
            r"^(记一下|记住一下)",
        ]
        return any(re.search(pattern, lowered) for pattern in patterns)

    def _extract_memory_payload(self, text: str) -> str:
        normalized = unicodedata.normalize("NFKC", text).strip()
        prefixes = [
            "请记住", "帮我记住", "记住", "保存这个偏好", "把这个记下来", "记一下", "记住一下",
            "remember this", "please remember", "save this to memory",
        ]
        lowered = normalized.lower()
        for prefix in prefixes:
            if lowered.startswith(prefix.lower()):
                payload = normalized[len(prefix):].lstrip(" ：:，,")
                return payload or normalized
        return normalized
