from __future__ import annotations

from dataclasses import dataclass, field
import re
import unicodedata

from backend.app.control.context_binding import extract_topic_from_text

ResponseMode = str
RELATION_VERBS = ['敷衍', '骂', '嫌弃', '骗', '夸', '凶', '怪', '误会']

_SOCIAL_ACT_HINTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ('humor_relief', ('讲笑话', '说笑话', '来个笑话', '给我讲个笑话', '逗我开心', '逗逗我', '逗我一下', '逗一下我', '让我开心点', '来点搞笑的', '讲个段子', '整点乐子')),
    ('gentle_comfort', ('安慰我', '哄我', '抱抱我', '抱抱', '陪陪我', '陪我一下', '安抚我', '让我缓缓', '让我冷静一下')),
    ('encouragement', ('鼓励我', '夸夸我', '夸我', '给我打打气', '给我点动力', '给我点信心', '给我一点信心')),
    ('reassurance', ('让我安心一点', '稳住我', '让我安心', '告诉我会好的', '别凶我', '不要凶我')),
)

_NEGATIVE_AFFECT_HINTS: tuple[str, ...] = ('不开心', '难受', '焦虑', '烦', '烦死了', '压力大', '崩溃', '丧', '低落', 'emo', '委屈', '心累', '难过')
_CAREER_HINTS: tuple[str, ...] = ('找工作', '求职', '简历', '面试', '投递', 'offer', '实习', '岗位', '秋招', '春招')


@dataclass
class TaskPlan:
    response_mode: ResponseMode = 'chat'
    contract_name: str = 'chat_default'
    required_sections: list[str] = field(default_factory=list)
    must_cover_keywords: list[str] = field(default_factory=list)
    should_use_glossary: bool = False
    should_be_structured: bool = False
    directness_hint: str = ''
    assistant_act: str = ''

    def as_prompt_block(self) -> str:
        if self.response_mode == 'chat' and not self.assistant_act and not self.required_sections:
            return ''
        sections = '\n'.join(f'- {item}' for item in self.required_sections) or '- 直接回答问题'
        keywords = '、'.join(self.must_cover_keywords) if self.must_cover_keywords else '问题核心'
        directness = self.directness_hint or '不要只做情绪铺垫或角色起手，必须进入正文。'
        act_line = f'- 优先执行的互动动作：{self.assistant_act}\n' if self.assistant_act else ''
        return (
            '任务回答约束（高优先级，覆盖人物风格约束）：\n'
            f'- 当前回答模式：{self.response_mode}\n'
            f'- 输出契约：{self.contract_name}\n'
            f'{act_line}'
            f'- {directness}\n'
            f'- 必须覆盖关键词：{keywords}\n'
            '- 推荐结构：\n'
            f'{sections}\n'
            '- 若存在多个问题，先给最关键判断，再按模块展开。'
        )


def _norm(text: str) -> str:
    return unicodedata.normalize('NFKC', text or '').strip().lower()


def _looks_relation_correction(normalized: str) -> bool:
    compact = normalized.replace(' ', '')
    verbs = '|'.join(RELATION_VERBS)
    patterns = [
        rf'我(没|没有|不是).{{0,8}}({verbs}).{{0,6}}(他|她|你)',
        rf'不是我.{{0,6}}({verbs}).{{0,6}}(他|她|你)',
        rf'我说的不是.{{0,10}}({verbs})',
    ]
    return any(re.search(pattern, compact) for pattern in patterns)


def _looks_factual_explain(normalized: str) -> bool:
    if not normalized:
        return False
    if any(token in normalized for token in ['架构', '系统', '日志', '代码', '脚本', '项目', '后端', '模型']):
        return False
    topic = extract_topic_from_text(normalized)
    factual_markers = ['介绍一下', '介绍', '讲讲', '讲一下', '科普一下', '了解一下', '是什么', '是啥', '怎么养', '能养吗', '可以养吗']
    return bool(topic and any(token in normalized for token in factual_markers))


def infer_response_mode(text: str) -> ResponseMode:
    normalized = _norm(text)
    compact = normalized.replace(' ', '')
    if not normalized:
        return 'chat'
    if any(token in normalized for token in ['我也没在夸', '我没在夸', '你这样会让我感觉不舒服', '你这样让我不舒服', '你有点太自恋', '别这样说', '不好', '不是夸你']):
        return 'social_boundary_feedback'
    if compact in {'你真的很棒', '你真棒', '真棒', '很棒', '不错', '挺好', '真好', '可以可以', '看起来不错', '听起来不错', '还不错'}:
        return 'social_ack'
    if compact in {'嗯', '嗯嗯', '哦', '好', '好的', '行', '行吧', '在', '收到', '知道了', '好哦'}:
        return 'phatic_short_reply'
    if any(token in normalized for token in ['我没有说', '不是这个意思', '你听错', '听错了', '前面还有', '我前面说的是', '不是说']) or _looks_relation_correction(normalized):
        return 'user_correction'
    if any(token in normalized for token in ['你刚才', '上一句', '怎么说一半', '没说完', '什么意思', '重新说一遍', '再读一遍']):
        return 'reply_clarification'
    if any(token in normalized for token in ['报错', 'traceback', 'exception', 'error', '修复', '补丁', '改代码']):
        return 'repair'
    if any(token in normalized for token in ['文件架构', '项目架构', '目录结构', '文件结构', '项目结构', 'backend/app', '仓库结构', '模块结构']):
        return 'system_explain'
    if _looks_factual_explain(normalized):
        return 'factual_explain'
    if any(token in normalized for token in ['架构', '分析', '方案', '设计', '为什么', '原理', '区别', '总结']):
        return 'analysis'
    if any(token in normalized for token in ['怎么改', '怎么做', '给出步骤', '实现', '规划']):
        return 'task'
    return 'chat'


class TaskPlanner:
    PROJECT_TERMS = [
        'transcript', 'session state', 'persona registry', 'orchestrator', 'ws', 'websocket',
        'wake word', 'tts', 'stt', 'router', 'companion', 'main_assistant', 'core', 'memory',
        '日志', '路由', '人设', '智慧层', '任务层', '架构', '语音', '会话', '转写'
    ]

    def build_plan(self, text: str, *, response_mode: ResponseMode | None = None) -> TaskPlan:
        mode = response_mode or infer_response_mode(text)
        normalized = _norm(text)
        social_act = self._infer_social_act(normalized)
        if mode == 'chat':
            chat_plan = self._build_chat_plan(normalized=normalized, social_act=social_act)
            if chat_plan is not None:
                return chat_plan
            return TaskPlan(response_mode='chat', contract_name='chat_default')
        if mode == 'social_ack':
            return TaskPlan(
                response_mode='social_ack',
                contract_name='social_ack',
                required_sections=['接住当前赞许', '1到2句自然回应'],
                must_cover_keywords=['赞许', '回应'],
                should_use_glossary=False,
                should_be_structured=False,
                directness_hint='这是低风险陪伴短句：自然接住，不要转成新的任务主线。',
            )
        if mode == 'phatic_short_reply':
            return TaskPlan(
                response_mode='phatic_short_reply',
                contract_name='phatic_short_reply',
                required_sections=['轻接话'],
                must_cover_keywords=['接话'],
                should_use_glossary=False,
                should_be_structured=False,
                directness_hint='这是轻接话回合：简短回应，不要自动续写上一主题。',
            )
        if mode == 'social_boundary_feedback':
            return TaskPlan(
                response_mode='social_boundary_feedback',
                contract_name='social_boundary_feedback',
                required_sections=['先收一下口气', '轻微承认刚才偏了', '把选择权还给用户'],
                must_cover_keywords=['收一下', '承认', '用户'],
                should_use_glossary=False,
                should_be_structured=False,
                directness_hint='这是边界反馈回合：不要顶嘴，不要分析用户心理，不要继续沿旧社交锚点发挥。',
            )
        if mode == 'reply_clarification':
            return TaskPlan(
                response_mode='reply_clarification',
                contract_name='reply_clarification',
                required_sections=['直接回答当前补充问题', '必要时给更短版本'],
                must_cover_keywords=['当前补充问题'],
                should_use_glossary=False,
                should_be_structured=True,
                directness_hint='这是上一轮回复澄清：直接继续当前点，不要先长篇自我解释，不要脑补用户情绪。',
            )
        if mode == 'system_explain':
            return TaskPlan(
                response_mode='system_explain',
                contract_name='system_explain',
                required_sections=['目录级判断', '真实目录快照', '关键模块职责', '当前局限'],
                must_cover_keywords=['backend/app', '真实目录', '模块职责'],
                should_use_glossary=True,
                should_be_structured=True,
                directness_hint='如果用户问当前项目或文件架构，只能按真实目录快照回答；快照里没有就直接说不知道。',
            )
        if mode == 'user_correction':
            return TaskPlan(
                response_mode='user_correction',
                contract_name='user_correction',
                required_sections=['先确认用户纠正内容', '再修正当前理解'],
                must_cover_keywords=['纠正', '修正'],
                should_use_glossary=False,
                should_be_structured=True,
                directness_hint='优先纠错，禁止沿错误识别继续发挥。',
            )
        if mode == 'factual_explain':
            topic = extract_topic_from_text(text) or '当前主题'
            return TaskPlan(
                response_mode='factual_explain',
                contract_name='factual_explain',
                required_sections=[f'围绕“{topic}”直接说明', '先概括主题，再回答用户最关心的问题', '不确定的地方直接说明'],
                must_cover_keywords=[topic, '关键信息', '不确定处'],
                should_use_glossary=False,
                should_be_structured=True,
                directness_hint='这是事实/主题解释回合：优先贴着当前主题回答，不要跳回更早的话题，也不要自由脑补。',
            )
        required_sections: list[str] = []
        must_cover_keywords: list[str] = []
        if '架构' in normalized:
            required_sections.extend(['当前架构', '关键模块', '当前局限', '下一步建议'])
            must_cover_keywords.extend(['架构', '路由', '任务', '日志'])
        if any(token in normalized for token in ['语音', 'stt', 'tts', 'wake', '录音', '音频']):
            required_sections.append('语音链路')
            must_cover_keywords.extend(['语音', '转写', '队列'])
        if any(token in normalized for token in ['日志', '输出日志', '观测', 'debug', '调试']):
            required_sections.append('日志与观测')
            must_cover_keywords.extend(['日志', '观测'])
        if any(token in normalized for token in ['补丁', '怎么改', '修正', '修改']):
            required_sections.append('落地修改')
            must_cover_keywords.extend(['改动', '修正'])
        if any(token in normalized for token in ['先动哪块', '先改哪块', '先补哪块', '优先做什么', '先做什么', '怎么下手', '怎么测试', '测试指令', '那下一步呢', '接下来呢']):
            required_sections.extend(['当前目标', '下一步建议', '最小改动', '测试验证'])
            must_cover_keywords.extend(['下一步', '改动', '测试'])
        if any(token in normalized for token in ['人设', '智慧层', '任务层', '主助手', '陪伴']):
            required_sections.append('人格层与任务层')
            must_cover_keywords.extend(['人设', '任务', '主助手'])
        if any(token in normalized for token in _CAREER_HINTS):
            required_sections.append('实际求职问题')
            must_cover_keywords.extend(['找工作', '下一步'])
        if not must_cover_keywords:
            must_cover_keywords.extend(['当前问题'])
            required_sections.extend(['直接回答当前问题', '必要时补充原因', '必要时给下一步建议'])
        required_sections = list(dict.fromkeys(required_sections))
        must_cover_keywords = list(dict.fromkeys(must_cover_keywords))
        assistant_act = 'practical_support' if any(token in normalized for token in _CAREER_HINTS) else ''
        return TaskPlan(
            response_mode=mode,
            contract_name=f'{mode}_default',
            required_sections=required_sections,
            must_cover_keywords=must_cover_keywords,
            should_use_glossary=(mode in {'analysis', 'task', 'system_explain'} or any(term in normalized for term in self.PROJECT_TERMS)),
            should_be_structured=(mode != 'chat'),
            directness_hint='先回答任务本体，再决定是否需要少量人物语气包裹。',
            assistant_act=assistant_act,
        )

    def _build_chat_plan(self, *, normalized: str, social_act: str | None) -> TaskPlan | None:
        if social_act == 'humor_relief':
            return TaskPlan(
                response_mode='chat',
                contract_name='chat_humor_relief',
                required_sections=['先轻接用户情绪', '给一个简短笑点或俏皮转折'],
                must_cover_keywords=['轻松', '接住情绪'],
                should_use_glossary=False,
                should_be_structured=False,
                directness_hint='用户在要一个轻松互动动作：不要端着分析，也不要把笑话讲得太长。',
                assistant_act='humor_relief',
            )
        if social_act in {'gentle_comfort', 'encouragement', 'reassurance'}:
            section = {
                'gentle_comfort': '给简短安抚',
                'encouragement': '给一句提气的话',
                'reassurance': '给一句稳定情绪的话',
            }[social_act]
            return TaskPlan(
                response_mode='chat',
                contract_name=f'chat_{social_act}',
                required_sections=['先接住当前状态', section],
                must_cover_keywords=['当前状态'],
                should_use_glossary=False,
                should_be_structured=False,
                directness_hint='这是轻社交支持，不要上升为说教，不要强行分析。',
                assistant_act=social_act,
            )
        has_negative_affect = any(token in normalized for token in _NEGATIVE_AFFECT_HINTS)
        has_career_topic = any(token in normalized for token in _CAREER_HINTS)
        if has_negative_affect and has_career_topic:
            return TaskPlan(
                response_mode='chat',
                contract_name='chat_practical_support',
                required_sections=['先简短共情', '立刻切到一个可执行的求职下一步'],
                must_cover_keywords=['找工作', '下一步'],
                should_use_glossary=False,
                should_be_structured=True,
                directness_hint='用户是在情绪里提实际问题：共情只能短，正文要快进到可执行建议。',
                assistant_act='practical_support',
            )
        if has_negative_affect:
            return TaskPlan(
                response_mode='chat',
                contract_name='chat_gentle_comfort',
                required_sections=['先接住情绪'],
                must_cover_keywords=['情绪'],
                should_use_glossary=False,
                should_be_structured=False,
                directness_hint='用户在表达情绪，不要马上变成任务清单，也不要用模板化的安慰腔。',
                assistant_act='gentle_comfort',
            )
        return None

    def _infer_social_act(self, normalized: str) -> str | None:
        for act, patterns in _SOCIAL_ACT_HINTS:
            if any(token in normalized for token in patterns):
                return act
        return None

    build = build_plan
