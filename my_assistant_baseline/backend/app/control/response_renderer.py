from __future__ import annotations

import re
import unicodedata
from typing import Any


def _norm(text: str) -> str:
    return unicodedata.normalize('NFKC', text or '').strip()


def _strip_over_persona_preface(text: str) -> str:
    cleaned = _norm(text)
    patterns = [
        r'^啊[……\.，, ]*你说认真的[？?][。！？!? ]*',
        r'^啊[……\.，, ]*',
        r'^哼[，, ]*',
        r'^好[，, ]*我直接按正题给你拆[。！？!? ]*',
        r'^行[，, ]*这次我直接给你修正后的说法[。！？!? ]*',
        r'^不过[，, ]*你要是真的认真[，, ]*那我也没必要再确定什么啦[。！？!? ]*',
        r'^那我刚才是不是有点敷衍了[？?][。！？!? ]*',
        r'^我可没那么专业啦[～~!！。 ]*',
        r'^我倒是可以给你点小建议哦[。！？!? ]*',
        r'^好[，, ]*我按块说[。！？!? ]*',
        r'^行[，, ]*我按块说[。！？!? ]*',
        r'^我按块说[。！？!? ]*',
        r'^好[，, ]*我先改正[。！？!? ]*',
        r'^好[，, ]*我改正一下[。！？!? ]*',
        r'^好的[，, ]*我按块说[。！？!? ]*',
        r'^(?:好的|对的|没错|是的|嗯+|行)[，, ]+',
        r'^好的[，, ]*我按三条(?:总结|展开)?[^：:]*[:：]?\s*',
        r'^好[，, ]*我按三条(?:总结|展开)?[^：:]*[:：]?\s*',
        r'^(结论|先说结论|当前结论)[:：]\s*',
    ]
    for pattern in patterns:
        cleaned = re.sub(pattern, '', cleaned)
    cleaned = re.sub(r'^(不过|然后|那)[，, ]*', '', cleaned)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip(' ，,；;')
    return cleaned


def _split_sentences(text: str) -> list[str]:
    parts = [part.strip() for part in re.split(r'(?<=[。！？!?])', text) if part.strip()]
    return parts or ([text.strip()] if text.strip() else [])


def _is_meta_persona_sentence(sentence: str) -> bool:
    normalized = _norm(sentence)
    if not normalized:
        return False
    patterns = [
        r'你突然问这个',
        r'是不是觉得我刚才说得不够详细',
        r'我刚才确实有点激动',
        r'让我重新整理一下',
        r'不过没关系',
        r'其实我是在解释',
        r'你这么一说',
        r'我好像有点跑题了',
        r'说了一堆没说完的话',
        r'你这是在考验我吗',
        r'我倒是想看看你能不能接住我接下来的吐槽',
        r'你总喜欢',
        r'你是不是.*(心情|在意|不满|试探|敷衍|生气|认真)',
        r'你明明.*(生气|在意|不满|试探)',
        r'你其实.*(在意|试探|生气|不满)',
        r'我可没闲工夫陪你玩这种套路',
        r'别以为我不知道你在',
        r'你不是最想听这个的吗',
        r'我也没想到会突然串台',
        r'刚才那个回复是不是有点奇怪',
        r'那我重新讲一下',
        r'那我先确认一下',
        r'我有点不确定你是不是真的听进去了',
        r'你这样点头',
        r'我这边还好啦，就是有点卡在',
    ]
    return any(re.search(pattern, normalized) for pattern in patterns)


def _filter_task_sentences(text: str) -> str:
    sentences = _split_sentences(text)
    kept = [s for s in sentences if not _is_meta_persona_sentence(s)]
    if not kept:
        kept = sentences
    cleaned = ''.join(kept).strip()
    cleaned = re.sub(r'\s+', ' ', cleaned).strip(' ，,；;')
    return cleaned


def _de_template_task_surface(text: str) -> str:
    cleaned = _norm(text)
    if not cleaned:
        return cleaned
    replacements = [
        (r'^(?:\*\*)?(问题|问题如下)(?:\*\*)?[:：]\s*', ''),
        (r'(^|[。！？!?])\s*(?:\*\*)?问题(?:\*\*)?[:：]\s*', r'\1'),
        (r'(^|[。！？!?])\s*(?:\*\*)?方案(?:\*\*)?[:：]\s*', r'\1更合适的做法是：'),
        (r'(^|[。！？!?])\s*(?:\*\*)?建议(?:\*\*)?[:：]\s*', r'\1更合适的做法是：'),
        (r'^(?:\*\*)?当前目标(?:\*\*)?[:：]\s*', ''),
        (r'(^|[。！？!?])\s*(?:\*\*)?当前目标(?:\*\*)?[:：]\s*', r'\1'),
        (r'^(?:\*\*)?下一步建议(?:\*\*)?[:：]\s*', '先做 '),
        (r'(^|[。！？!?])\s*(?:\*\*)?下一步建议(?:\*\*)?[:：]\s*', r'\1先做 '),
        (r'^(?:\*\*)?最小改动(?:\*\*)?[:：]\s*', '第一刀放在 '),
        (r'(^|[。！？!?])\s*(?:\*\*)?最小改动(?:\*\*)?[:：]\s*', r'\1第一刀放在 '),
        (r'^(?:\*\*)?测试验证(?:\*\*)?[:：]\s*', '测试先看 '),
        (r'(^|[。！？!?])\s*(?:\*\*)?测试验证(?:\*\*)?[:：]\s*', r'\1测试先看 '),
        (r'(^|[。！？!?])\s*(?:\*\*)?下一步(?:\*\*)?[:：]\s*', r'\1先做 '),
        (r'(^|[。！？!?])\s*(?:\*\*)?测试(?:\*\*)?[:：]\s*', r'\1测试先看 '),
    ]
    for pattern, repl in replacements:
        cleaned = re.sub(pattern, repl, cleaned)
    cleaned = re.sub(r'\*\*', '', cleaned)
    cleaned = re.sub(r'^(怎么突然这么简短[^。！？!?]*[。！？!?]?|怎么了[？?]?是不是[^。！？!?]*[。！？!?]?|不过既然你这么说[，, ]*|那我先确认一下[—-]*|那我先说清楚[。！？!? ]*)', '', cleaned).strip()
    token_replacements = [
        (r'(?i)short\s*-?\s*term\s*state', 'short-term state'),
        (r'(?i)long\s*-?\s*term\s*state', 'long-term state'),
        (r'(?i)task\s*anchor', 'task anchor'),
        (r'(?i)session\s*note', 'session note'),
        (r'(?i)session\s*compaction', 'session compaction'),
        (r'(?i)sessioncompaction', 'session compaction'),
        (r'(?i)sessionnote', 'session note'),
        (r'(?i)taskanchor', 'task anchor'),
    ]
    for pattern, repl in token_replacements:
        cleaned = re.sub(pattern, repl, cleaned)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip(' ，,；;')
    return cleaned


def extract_task_core(*, reply_text: str, required_sections: list[str] | None = None) -> str:
    cleaned = _strip_over_persona_preface(reply_text)
    cleaned = _filter_task_sentences(cleaned)
    cleaned = re.sub(r'我可没那么专业啦[～~!！。 ]*', '', cleaned)
    cleaned = re.sub(r'毕竟我可是很在意你的coding风格的呢[！!。 ]*', '', cleaned)
    cleaned = re.sub(r'(^|[。！？!?])\s*(结论|先说结论|当前结论)[:：]\s*', r'\1', cleaned)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip(' ，,；;')
    if not cleaned:
        cleaned = reply_text.strip()
    return cleaned.strip()


class ResponseRenderer:
    def render(
        self,
        *,
        persona_id: str,
        base_answer: str,
        task_mode: str,
        persona_scope: str,
        reasoning_tier: str,
        input_mode: str = 'text',
        prefer_low_latency: bool = True,
        context: dict[str, Any] | None = None,
        style_decision: dict[str, Any] | None = None,
    ) -> str:
        text = _norm(base_answer)
        if not text:
            return text
        if persona_scope in {'neutral', 'task_wrap_only'}:
            return self._render_task_wrap(
                persona_id=persona_id,
                base_answer=text,
                task_mode=task_mode,
                reasoning_tier=reasoning_tier,
                input_mode=input_mode,
                prefer_low_latency=prefer_low_latency,
                style_decision=style_decision or {},
            )
        return self._render_social_surface(
            persona_id=persona_id,
            base_answer=text,
            task_mode=task_mode,
            style_decision=style_decision or {},
        )

    def _render_social_surface(
        self,
        *,
        persona_id: str,
        base_answer: str,
        task_mode: str,
        style_decision: dict[str, Any],
    ) -> str:
        if persona_id != 'companion_main':
            return base_answer
        cleaned = _filter_task_sentences(_strip_over_persona_preface(base_answer))
        if not cleaned:
            cleaned = base_answer
        if style_decision.get('style_mode') == 'strict':
            cleaned = re.sub(r'^(哼|欸|诶)[，, ]*', '', cleaned).strip()
        return cleaned

    def _render_task_wrap(
        self,
        *,
        persona_id: str,
        base_answer: str,
        task_mode: str,
        reasoning_tier: str,
        input_mode: str,
        prefer_low_latency: bool,
        style_decision: dict[str, Any],
    ) -> str:
        text = _filter_task_sentences(_strip_over_persona_preface(base_answer))
        text = re.sub(r'^(结论|先说结论|当前结论)[:：]\s*', '', text).strip()
        if not text:
            return text
        if persona_id != 'companion_main':
            return text

        style_mode = str(style_decision.get('style_mode') or 'strict')
        allow_playful = bool(style_decision.get('allow_playful_sentence', False))

        prefix = ''
        suffix = ''
        # 2026-04-10 3C: 默认不要把内部控制模式外显成“我按块说/我先改正/问题：方案：”
        text = _de_template_task_surface(text)
        text = re.sub(r'^(好的|对的|没错|是的|嗯+|行)[，, ]*', '', text).strip()
        if task_mode in {'reply_clarification', 'user_correction', 'repair'}:
            text = re.sub(r'^(我换个更清楚的说法[。！？!? ]*)', '', text).strip()
        text = re.sub(r'^(对的|好的|明白了|嗯+)[，, ]*', '', text).strip()
        text = re.sub(r'^(对的|好的|明白了|嗯+)[，, ]*', '', text).strip()
        if prefix and text.startswith(prefix):
            prefix = ''
        rendered = ''.join(part for part in [prefix, text, suffix] if part)
        rendered = re.sub(r'\s+', ' ', rendered).strip()
        return rendered
