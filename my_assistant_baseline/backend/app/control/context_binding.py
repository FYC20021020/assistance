from __future__ import annotations

import re
import unicodedata
from typing import Any


def normalize_text(text: str | None) -> str:
    return unicodedata.normalize("NFKC", text or "").strip()


def compact_text(text: str | None) -> str:
    return re.sub(r"\s+", "", normalize_text(text)).lower()


def _strip_edges(text: str) -> str:
    cleaned = re.sub(r"^[\s，。！？、,.!?:：;；'\"“”‘’()（）【】\[\]<>《》]+", "", text)
    cleaned = re.sub(r"[\s，。！？、,.!?:：;；'\"“”‘’()（）【】\[\]<>《》]+$", "", cleaned)
    previous = None
    while previous != cleaned:
        previous = cleaned
        cleaned = re.sub(r"^(你能|能不能|可以|可不可以|请问|麻烦你|能给我|给我|帮我|想问下|想问问|那|这)", "", cleaned)
        cleaned = re.sub(r"^(一下|一个|关于|这个|那个)", "", cleaned)
        cleaned = re.sub(r"^(介绍一下|介绍下|介绍|讲讲|讲一下|说说|聊聊|科普一下|了解一下|认识一下)", "", cleaned)
    cleaned = re.sub(r"(可以养吗|能养吗|怎么养|能不能养|当宠物养|怎么回事|是什么|是啥|到底是什么|能养|可以养)$", "", cleaned)
    cleaned = re.sub(r"(吗|么|吧|呀|啊|呢)$", "", cleaned)
    return cleaned.strip()


def _clean_referent_label(label: str | None) -> str:
    cleaned = normalize_text(label)
    cleaned = re.sub(r"^(帮我|给我|来个|来一个|整一个|整个|弄个|弄一个|就按|就照|围绕)", "", cleaned)
    cleaned = re.sub(r"^(一下|一个|这|那)", "", cleaned)
    cleaned = re.sub(r"(吧|呢|呀|啊|吗)$", "", cleaned)
    cleaned = re.sub(r"\s+", "", cleaned)
    return cleaned[:40]


_GENERIC_STOP_TOPICS = {'为什么', '为啥', '怎么', '然后', '接下来', '下一步', '后面', '这个', '那个', '这里', '那里', '具体', '详细'}

def extract_topic_from_text(text: str | None) -> str | None:
    normalized = normalize_text(text)
    if not normalized:
        return None
    patterns = [
        r"(?:你能|能不能|可以|请问|麻烦你|能给我|给我|帮我)?(?:介绍一下|介绍|讲讲|讲一下|说说|聊聊|科普一下|了解一下|认识一下|介绍下)(?P<topic>[\u4e00-\u9fffA-Za-z0-9]{1,16})",
        r"关于(?P<topic>[\u4e00-\u9fffA-Za-z0-9]{1,16})(?:你知道|你了解|你能|你会|可以|可行)?",
        r"(?P<topic>[\u4e00-\u9fffA-Za-z0-9]{1,16})(?:是什么|是啥|到底是什么|怎么回事)",
        r"(?P<topic>[\u4e00-\u9fffA-Za-z0-9]{1,16})(?:可以养吗|能养吗|怎么养|能不能养|当宠物养)",
    ]
    for pattern in patterns:
        m = re.search(pattern, normalized)
        if m:
            topic = _strip_edges(m.group('topic'))
            if 1 <= len(topic) <= 16 and topic not in _GENERIC_STOP_TOPICS and len(topic) >= 2:
                return topic
    cleaned = _strip_edges(normalized)
    if 2 <= len(cleaned) <= 12 and re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9]+", cleaned) and cleaned not in _GENERIC_STOP_TOPICS and len(cleaned) >= 2:
        return cleaned
    return None


def extract_entities(text: str | None, *, preferred_topic: str | None = None) -> list[str]:
    entities: list[str] = []
    topic = _strip_edges(preferred_topic or "")
    if topic:
        entities.append(topic)
    normalized = normalize_text(text)
    if normalized:
        patterns = [
            r"[\u4e00-\u9fff]{2,8}(?:鱼|魚|鲸|鯨|猫|狗|鸟|鳥|宠物|寵物|架构|架構|项目|項目|日志|日誌|方案|补丁|補丁|面试|簡歷|简历|测试|測試|笑话)",
            r"[A-Za-z][A-Za-z0-9_./:-]{2,24}",
        ]
        for pattern in patterns:
            for hit in re.findall(pattern, normalized):
                candidate = _strip_edges(hit)
                if 2 <= len(candidate) <= 24 and candidate not in entities:
                    entities.append(candidate)
                if len(entities) >= 6:
                    break
            if len(entities) >= 6:
                break
    return entities[:6]


_GENERIC_FOLLOWUP_PATTERNS = [
    '然后呢', '接着呢', '继续', '继续说', '继续讲', '接下来', '再往下', '往下说', '往下讲',
    '再说一遍', '再解释一下', '具体点', '详细点', '展开一下', '这个呢', '那个呢', '这一块呢', '那一块呢',
    '后面那个', '前面那个', '怎么分工', '先动哪块', '最关键', '总结成三条',
    '讲清楚', '说清楚', '什么意思', '哪里不对',
]


_GENERIC_TOPIC_FALLBACKS = {
    '问题', '方案', '步骤', '模块', '当前架构', '关键模块', '当前问题',
    '落地修改', '先概括当前主题', '再回答用户最关心的问题', '不确定的地方直接说明',
}

_ACTION_PLANNING_PATTERNS = [
    '如果下一步补代码先动哪块', '下一步补代码先动哪块', '下一步先动哪块', '下一步先改哪块', '下一步先补哪块',
    '那下一步呢', '接下来呢', '然后先做什么', '然后先改哪块', '然后先补哪块', '先动哪块', '先改哪块', '先补哪块',
    '优先做什么', '先做什么', '怎么下手', '怎么开始', '从哪开始', '那怎么测', '接下来怎么测',
    '怎么测试', '测试指令', '先跑哪些测试', '先改哪里', '先修哪里', '具体测什么', '先测哪个', '再然后呢', '下一步呢', '接下来呢',
    '第一步怎么做', '第二步怎么做', '第三步怎么做', '第一步呢', '第二步呢', '第三步呢', '后一步呢', '下一层呢', '再往后呢',
]

_ACK_ONLY_PATTERNS = {'好的', '好', '对的', '对', '是的', '嗯', '嗯嗯', '没错', '行', '知道了', '收到', '真不错', '不错', '可以', '可以的'}
_REFERENTIAL_SHORT_EXACT = {
    '这个', '那个', '这个呢', '那个呢', '这个吧', '那个吧', '这个来一个', '那个来一个',
    '来一个', '来个', '整一个', '来一版', '来一份', '就这个', '就那个', '按这个', '按那个',
}
_REFERENTIAL_PREFIXES = ('来一个', '来个', '整一个', '来一版', '来一份', '这个', '那个', '就这个', '就那个', '按这个', '按那个')
_STEP_TOKEN_MAP = {
    '第一步': 0, '第1步': 0, '第一层': 0, '第1层': 0, '第一个': 0,
    '第二步': 1, '第2步': 1, '第二层': 1, '第2层': 1, '第二个': 1,
    '第三步': 2, '第3步': 2, '第三层': 2, '第3层': 2, '第三个': 2,
    '第四步': 3, '第4步': 3, '第四层': 3, '第4层': 3, '第四个': 3,
}


def extract_focus_topic(text: str | None) -> str | None:
    normalized = normalize_text(text)
    if not normalized:
        return None
    patterns = [
        r'(?:详细讲一下|讲一下|讲讲|展开|展开一下|继续说|继续讲|说说|解释一下|分析一下|总结一下|聊一下|聊聊)(?P<topic>[\u4e00-\u9fffA-Za-z0-9_./\- ]{2,32}?)(?:为什么|怎么|是啥|是什么|优先|不稳|呢|吧|吗|呀|啊|$)',
        r'(?P<topic>[\u4e00-\u9fffA-Za-z0-9_./\- ]{2,32}?)(?:为什么优先|为什么不稳|怎么分工|最关键|最容易做坏|先动哪块|总结成三条)',
        r'(?P<topic>task anchor|session note|session compaction|short-term state|control plane|session state|router|orchestrator|current topic|task thread)',
        r'(?P<topic>控制面|短期状态|任务锚点|会话摘要|会话压缩|线程状态|文件架构|项目架构|目录结构|当前项目控制面)',
    ]
    for pattern in patterns:
        m = re.search(pattern, normalized, flags=re.IGNORECASE)
        if not m:
            continue
        topic = _strip_edges(m.group('topic'))
        topic = re.sub(r'^(当前项目的?|这个项目的?|那|这)', '', topic).strip()
        topic = re.sub(r'(能养|可以养|怎么养|能不能养|当宠物养|怎么做|怎么改|怎么处理|能不能)$', '', topic).strip()
        if 2 <= len(topic) <= 32 and topic not in _GENERIC_TOPIC_FALLBACKS and topic not in _GENERIC_STOP_TOPICS:
            return topic
    return None


def looks_action_planning_followup(text: str | None) -> bool:
    compact = compact_text(text)
    if not compact:
        return False
    return any(compact_text(pattern) in compact for pattern in _ACTION_PLANNING_PATTERNS)


def parse_requested_step_index(text: str | None) -> int | None:
    compact = compact_text(text)
    if not compact:
        return None
    for token, idx in _STEP_TOKEN_MAP.items():
        if compact_text(token) in compact:
            return idx
    return None


def looks_weak_action_progression_request(text: str | None) -> bool:
    compact = compact_text(text)
    if not compact:
        return False
    if looks_action_planning_followup(text):
        return True
    if parse_requested_step_index(text) is not None:
        return True
    weak_tokens = ['然后', '接下来', '后面', '往后', '下一层', '后一层', '再往后', '继续往下', '下一步', '后一步']
    return any(token in compact for token in weak_tokens)


def is_acknowledgement_only(text: str | None) -> bool:
    compact = compact_text(text)
    if not compact:
        return False
    return compact in {compact_text(item) for item in _ACK_ONLY_PATTERNS}


def looks_generic_followup(text: str | None) -> bool:
    compact = compact_text(text)
    if not compact:
        return False
    if compact in {'然后呢', '继续', '具体点', '详细点', '什么意思'}:
        return True
    return any(pattern in compact for pattern in _GENERIC_FOLLOWUP_PATTERNS)


def looks_short_referential_followup(text: str | None) -> bool:
    compact = compact_text(text)
    if not compact or len(compact) > 16:
        return False
    if compact in {compact_text(item) for item in _REFERENTIAL_SHORT_EXACT}:
        return True
    return any(compact.startswith(compact_text(prefix)) for prefix in _REFERENTIAL_PREFIXES)


def topic_terms_from_anchor(anchor: dict[str, Any] | None) -> list[str]:
    raw = dict(anchor or {})
    topic = _strip_edges(str(raw.get('current_topic') or ''))
    entities = [_strip_edges(str(item)) for item in list(raw.get('entities') or []) if _strip_edges(str(item))]
    terms: list[str] = []
    for item in [topic, *entities]:
        if item and item not in terms:
            terms.append(item)
    return terms[:6]


def text_relates_to_terms(text: str | None, terms: list[str] | tuple[str, ...] | None) -> bool:
    normalized = compact_text(text)
    if not normalized:
        return False
    cleaned_terms = [compact_text(item) for item in list(terms or []) if compact_text(item)]
    if not cleaned_terms:
        return False
    return any(term in normalized or normalized in term for term in cleaned_terms)


def _recent_referent_from_state(
    referent_state: dict[str, Any] | None,
    *,
    current_turn: int | None = None,
    max_turn_gap: int = 2,
) -> dict[str, Any] | None:
    state = dict(referent_state or {})
    recent = list(state.get('recent') or [])
    pending = state.get('pending_offer')
    if isinstance(pending, dict):
        recent = [pending, *recent]
    cleaned: list[dict[str, Any]] = []
    for item in recent:
        if not isinstance(item, dict):
            continue
        label = _clean_referent_label(item.get('label') or item.get('text'))
        if not label:
            continue
        turn = item.get('turn')
        if current_turn is not None and isinstance(turn, int) and max_turn_gap >= 0:
            if max(0, current_turn - turn) > max_turn_gap:
                continue
        copied = dict(item)
        copied['label'] = label
        cleaned.append(copied)
    if not cleaned:
        return None
    cleaned.sort(key=lambda item: (1 if item.get('kind') == 'offer' else 0, float(item.get('priority') or 0.0), int(item.get('turn') or 0)), reverse=True)
    return cleaned[0]


def bind_user_text_to_anchor(
    text: str,
    anchor: dict[str, Any] | None,
    *,
    current_turn: int | None = None,
    implicit_followup_max_age: int = 1,
    referent_state: dict[str, Any] | None = None,
    action_plan_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    anchor = dict(anchor or {})
    raw_text = normalize_text(text)
    compact = compact_text(raw_text)
    referent = _recent_referent_from_state(referent_state, current_turn=current_turn, max_turn_gap=2)

    if compact and referent and (looks_short_referential_followup(raw_text) or (is_acknowledgement_only(raw_text) and referent.get('kind') == 'offer')):
        label = str(referent.get('label') or '').strip()
        if compact.startswith('来') or '来一个' in compact or '来个' in compact:
            bound_text = f'来一个{label}'
        elif compact.startswith('这个') or compact.startswith('那个') or compact.startswith('就这个') or compact.startswith('就那个'):
            bound_text = f'就按{label}来'
        elif is_acknowledgement_only(raw_text):
            bound_text = f'就按{label}继续'
        else:
            bound_text = f'围绕{label}继续'
        return {
            'bound_text': bound_text,
            'bound_to_anchor': True,
            'topic': label,
            'reason': 'recent_referent_bound',
            'topic_terms': [label],
            'bound_referent': dict(referent),
        }

    plan = dict(action_plan_state or {})
    steps = [str(item).strip() for item in list(plan.get('steps') or []) if str(item).strip()]
    requested_idx = parse_requested_step_index(raw_text)
    if compact and steps and requested_idx is not None and 0 <= requested_idx < len(steps):
        step = steps[requested_idx]
        return {
            'bound_text': f'继续当前任务，重点展开第{requested_idx + 1}步：{step}',
            'bound_to_anchor': True,
            'topic': step,
            'reason': 'explicit_step_chain_bound',
            'topic_terms': [step],
        }
    if compact and steps and looks_weak_action_progression_request(raw_text):
        cursor = int(-1 if plan.get('cursor') is None else plan.get('cursor'))
        next_idx = min(max(cursor + 1, 0), len(steps) - 1)
        step = steps[next_idx]
        return {
            'bound_text': f'继续当前任务，往下推进到这一步：{step}',
            'bound_to_anchor': True,
            'topic': step,
            'reason': 'weak_step_chain_bound',
            'topic_terms': [step],
        }

    topic_terms = topic_terms_from_anchor(anchor)
    topic = topic_terms[0] if topic_terms else None
    if not topic:
        return {'bound_text': text, 'bound_to_anchor': False, 'topic': None, 'reason': None, 'topic_terms': []}
    if not compact:
        return {'bound_text': text, 'bound_to_anchor': False, 'topic': topic, 'reason': None, 'topic_terms': topic_terms}
    if text_relates_to_terms(raw_text, topic_terms):
        return {'bound_text': text, 'bound_to_anchor': False, 'topic': topic, 'reason': 'topic_already_explicit', 'topic_terms': topic_terms}
    if looks_generic_followup(raw_text) or looks_action_planning_followup(raw_text):
        updated_turn = anchor.get('updated_turn')
        if current_turn is not None and isinstance(updated_turn, int):
            age = max(0, current_turn - updated_turn)
            if age > implicit_followup_max_age:
                return {'bound_text': text, 'bound_to_anchor': False, 'topic': topic, 'reason': 'generic_followup_anchor_too_old', 'topic_terms': topic_terms}
        return {'bound_text': f"围绕{topic}这个话题，{raw_text}", 'bound_to_anchor': True, 'topic': topic, 'reason': 'generic_followup_bound_to_active_topic', 'topic_terms': topic_terms}
    if any(token in compact for token in ['宠物', '寵物', '养', '養', '方案', '可行', '怎么做', '如何', '然后']):
        return {'bound_text': f"围绕{topic}这个话题，用户现在想问：{raw_text}", 'bound_to_anchor': True, 'topic': topic, 'reason': 'entity_light_followup_bound_to_active_topic', 'topic_terms': topic_terms}
    return {'bound_text': text, 'bound_to_anchor': False, 'topic': topic, 'reason': None, 'topic_terms': topic_terms}
