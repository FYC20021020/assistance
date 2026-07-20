from __future__ import annotations

import re
import unicodedata

from backend.app.control.context_binding import extract_focus_topic, extract_topic_from_text, looks_action_planning_followup
from backend.app.control.turn_contract import TurnContract


class TurnClassifier:
    PROJECT_TERMS = [
        'transcript', 'session state', 'persona registry', 'orchestrator', 'ws', 'websocket',
        'wake word', 'tts', 'stt', 'router', 'companion', 'main_assistant', 'core', 'memory',
        '日志', '路由', '人设', '智慧层', '任务层', '架构', '语音', '会话', '转写',
    ]
    SOCIAL_ACK_PATTERNS = ['你真的很棒', '你真棒', '真棒', '很棒', '好棒', '真厉害', '厉害', '不错', '挺好', '真好', '可以可以', '可以', '看起来不错', '听起来不错', '还不错', '真赞', '很赞', '棒']
    SOCIAL_BOUNDARY_PATTERNS = ['我也没在夸', '我没在夸', '你这样会让我感觉不舒服', '你这样让我不舒服', '不舒服', '不好', '你有点太自恋', '别这样说', '有点过了', '别这么说', '不是这个意思', '不是在夸你', '不是夸你', '你别这么自恋']
    PHATIC_SHORT_PATTERNS = ['嗯', '嗯嗯', '哦', '好', '好的', '行', '行吧', '在', '收到', '知道了', '好哦', '对', '对的', '是的', '没错']
    SHORT_CORRECTION_PATTERNS = ['说清楚', '讲清楚', '重说', '太乱了', '你跑题了', '哪里不对', '这不对', '这个不对', '你讲错了', '不对']
    SHORT_CLARIFY_PATTERNS = ['说人话', '讲清楚点', '具体点', '别绕', '讲一下', '说一下', '简单讲', '简单讲一下', '简单点', '再简单点', '展开一下', '项目', '项目呢', '这个项目', '那个项目', '这个呢', '那个呢']
    RELATION_VERBS = ['敷衍', '骂', '嫌弃', '骗', '夸', '凶', '怪', '误会']
    FACTUAL_HINTS = ['介绍一下', '介绍', '讲讲', '讲一下', '科普一下', '了解一下', '说说', '聊聊', '是什么', '是啥', '怎么养', '能养吗', '可以养吗', '当宠物养']
    TECHNICAL_CONTINUE_HINTS = ['展开', '详细', '简单', '解释', '说', '讲', '分工', '优先', '不稳', '最关键', '最容易做坏', '先动哪块', '总结成三条', '继续说', '继续讲']
    ACTION_PLANNING_HINTS = ['先动哪块', '先改哪块', '先补哪块', '优先做什么', '先做什么', '怎么下手', '怎么测试', '测试指令', '从哪开始', '下一步']
    COMFORT_REQUEST_PATTERNS = ['我需要你安慰我', '需要你安慰我', '你安慰我', '安慰我一下', '哄我', '哄哄我', '陪陪我']

    @staticmethod
    def _norm(text: str) -> str:
        return unicodedata.normalize('NFKC', text or '').strip().lower()

    def should_use_glossary(self, text: str) -> bool:
        normalized = self._norm(text)
        return any(term in normalized for term in self.PROJECT_TERMS)

    def _is_social_ack(self, normalized: str) -> bool:
        compact = normalized.replace(' ', '')
        if compact in {item.replace(' ', '') for item in self.SOCIAL_ACK_PATTERNS}:
            return True
        if len(compact) <= 8 and any(token in compact for token in ['真棒', '很棒', '不错', '真赞', '厉害']):
            return True
        return False

    def _is_social_boundary_feedback(self, normalized: str) -> bool:
        compact = normalized.replace(' ', '')
        if compact in {item.replace(' ', '') for item in self.SOCIAL_BOUNDARY_PATTERNS}:
            return True
        return any(token.replace(' ', '') in compact for token in self.SOCIAL_BOUNDARY_PATTERNS)

    def _is_phatic_short_reply(self, normalized: str) -> bool:
        compact = normalized.replace(' ', '')
        if compact in {item.replace(' ', '') for item in self.PHATIC_SHORT_PATTERNS}:
            return True
        return len(compact) <= 4 and compact in {'嗯', '哦', '好', '行', '在', '收到'}

    def _looks_relation_correction(self, normalized: str) -> bool:
        compact = normalized.replace(' ', '')
        verbs = '|'.join(self.RELATION_VERBS)
        patterns = [rf'我(没|没有|不是).{{0,8}}({verbs}).{{0,6}}(他|她|你)', rf'不是我.{{0,6}}({verbs}).{{0,6}}(他|她|你)', rf'我说的不是.{{0,10}}({verbs})']
        return any(re.search(pattern, compact) for pattern in patterns)

    def _looks_factual_explain(self, normalized: str) -> bool:
        if not normalized or self.should_use_glossary(normalized):
            return False
        if any(token in normalized for token in ['架构', '系统', '日志', '代码', '脚本', '项目', '后端', '模型', 'router', 'orchestrator']):
            return False
        topic = extract_topic_from_text(normalized)
        if topic and any(hint in normalized for hint in self.FACTUAL_HINTS):
            return True
        return bool(re.search(r'[一-鿿A-Za-z0-9]{2,12}(是什么|是啥|怎么养|能养吗|可以养吗)', normalized))

    def _looks_project_thread_followup(self, normalized: str) -> bool:
        if not normalized:
            return False
        if not self.should_use_glossary(normalized) and extract_focus_topic(normalized) is None:
            return False
        return any(token in normalized for token in self.TECHNICAL_CONTINUE_HINTS)

    def infer_response_mode(self, text: str) -> str:
        normalized = self._norm(text)
        compact = normalized.replace(' ', '')
        if not normalized:
            return 'chat'
        if self._is_social_boundary_feedback(normalized):
            return 'social_boundary_feedback'
        if any(token in compact for token in [item.replace(' ', '') for item in self.COMFORT_REQUEST_PATTERNS]):
            return 'comfort_request'
        if self._is_social_ack(normalized):
            return 'social_ack'
        if self._is_phatic_short_reply(normalized):
            return 'phatic_short_reply'
        short_correction = len(compact) <= 12 and any(token in compact for token in [item.replace(' ', '') for item in self.SHORT_CORRECTION_PATTERNS])
        short_clarify = len(compact) <= 12 and any(token in compact for token in [item.replace(' ', '') for item in self.SHORT_CLARIFY_PATTERNS])
        if any(token in normalized for token in ['我没有说', '不是这个意思', '你听错', '听错了', '前面还有', '我前面说的是', '不是说']) or short_correction or self._looks_relation_correction(normalized):
            return 'user_correction'
        if any(token in normalized for token in ['你刚才', '上一句', '怎么说一半', '没说完', '什么意思', '重新说一遍', '再读一遍']) or short_clarify:
            return 'reply_clarification'
        if any(token in normalized for token in ['报错', 'traceback', 'exception', 'error', '修复', '补丁', '改代码']):
            return 'repair'
        if any(token in normalized for token in ['为什么会这样', '当前的问题', '看一下日志', '现在的问题', '根据日志', '结合日志']):
            return 'debug_explain'
        if any(token in normalized for token in ['文件架构', '项目架构', '目录结构', '文件结构', '项目结构', 'backend/app', '仓库结构', '模块结构']):
            return 'system_explain'
        if self._looks_factual_explain(normalized):
            return 'factual_explain'
        if looks_action_planning_followup(normalized) or (any(token in normalized for token in self.ACTION_PLANNING_HINTS) and (self.should_use_glossary(normalized) or extract_focus_topic(normalized) is not None or '代码' in normalized)):
            return 'task'
        if self._looks_project_thread_followup(normalized):
            return 'analysis'
        if any(token in normalized for token in ['架构', '分析', '设计', '为什么', '原理', '区别', '总结', '解释', '说明']):
            return 'analysis'
        if any(token in normalized for token in ['怎么改', '怎么做', '给出步骤', '实现', '规划', '修改', '重构']):
            return 'task'
        return 'chat'

    def build_contract(self, text: str, *, response_mode: str | None = None, cognitive_persona_id: str | None = None) -> TurnContract:
        mode = response_mode or self.infer_response_mode(text)
        normalized = self._norm(text)
        if mode == 'affective_ack':
            return TurnContract(response_mode='affective_ack', task_contract=['先承接上一句已经建立的情绪/关系状态', '不要把短回应误判成新的社交开场', '按当前人格自然续上，而不是重开判断用户是不是有事'], should_use_glossary=False, should_be_structured=False, cognitive_persona_id=cognitive_persona_id, reasoning_tier='standard', grounding_required=False, persona_scope='full_social', carryover_mode='none')
        if mode == 'ack_continuation':
            return TurnContract(response_mode='ack_continuation', task_contract=['只用一句轻确认承接当前主线', '不要把短回应扩展成新的社交判断', '保持线程，等待用户下一句继续推进'], should_use_glossary=self.should_use_glossary(text), should_be_structured=False, cognitive_persona_id=cognitive_persona_id, reasoning_tier='standard', grounding_required=True, persona_scope='task_wrap_only', carryover_mode='task_only')
        if mode == 'chat':
            return TurnContract(response_mode='chat', should_use_glossary=self.should_use_glossary(text), cognitive_persona_id=cognitive_persona_id, reasoning_tier='lite', grounding_required=False, persona_scope='full_social', carryover_mode='none')
        if mode == 'social_ack':
            return TurnContract(response_mode='social_ack', task_contract=['先接住这句赞许或正向反馈', '用1到2句自然回应', '不要把当前短句扩展成新的主线'], should_use_glossary=False, should_be_structured=False, cognitive_persona_id=cognitive_persona_id, reasoning_tier='lite', grounding_required=False, persona_scope='full_social', carryover_mode='none')
        if mode == 'phatic_short_reply':
            return TurnContract(response_mode='phatic_short_reply', task_contract=['只做轻接话', '保持简短', '不要自动续写上一大主题'], should_use_glossary=False, should_be_structured=False, cognitive_persona_id=cognitive_persona_id, reasoning_tier='lite', grounding_required=False, persona_scope='social_light', carryover_mode='none')
        if mode == 'social_boundary_feedback':
            return TurnContract(response_mode='social_boundary_feedback', task_contract=['先收一下刚才的口气', '轻微致歉或承认刚才偏了', '把选择权还给用户，不继续沿旧社交锚点发挥'], should_use_glossary=False, should_be_structured=False, cognitive_persona_id=cognitive_persona_id, reasoning_tier='standard', grounding_required=False, persona_scope='social_light', carryover_mode='none')
        if mode == 'comfort_request':
            return TurnContract(response_mode='comfort_request', task_contract=['先确认用户是在要你安慰ta，而不是ta要来安慰你', '先接住用户当前感受', '默认先安抚，不要先讲道理也不要先把话题转成任务分析'], should_use_glossary=False, should_be_structured=False, cognitive_persona_id=cognitive_persona_id, reasoning_tier='strong_local', grounding_required=False, persona_scope='full_social', carryover_mode='none')
        if mode == 'reply_clarification':
            return TurnContract(response_mode='reply_clarification', task_contract=['直接回答当前补充问题', '如果用户要求简化就给更短版本', '不要追问用户有没有听懂，也不要长篇自我辩解'], should_use_glossary=self.should_use_glossary(text), should_be_structured=True, cognitive_persona_id=cognitive_persona_id, reasoning_tier='strong_local', grounding_required=True, persona_scope='task_wrap_only', carryover_mode='task_only')
        if mode == 'user_correction':
            return TurnContract(response_mode='user_correction', task_contract=['先确认用户纠正了什么', '再修正当前理解', '禁止继续沿错误线发挥'], should_use_glossary=self.should_use_glossary(text), should_be_structured=True, cognitive_persona_id=cognitive_persona_id, reasoning_tier='strong_local', grounding_required=True, persona_scope='task_wrap_only', carryover_mode='task_only')
        if mode == 'system_explain':
            return TurnContract(response_mode='system_explain', task_contract=['先给目录级判断', '再按真实模块说明职责', '缺失处直接说明不知道'], should_use_glossary=True, should_be_structured=True, cognitive_persona_id=cognitive_persona_id, reasoning_tier='strong_local', grounding_required=True, persona_scope='task_wrap_only', carryover_mode='task_only')
        if mode == 'factual_explain':
            return TurnContract(response_mode='factual_explain', task_contract=['先概括当前主题', '再回答用户最关心的问题', '不确定的地方直接说明'], should_use_glossary=False, should_be_structured=True, cognitive_persona_id=cognitive_persona_id, reasoning_tier='standard', grounding_required=True, persona_scope='task_wrap_only', carryover_mode='task_only')
        required_sections: list[str] = []
        if '架构' in normalized:
            required_sections.extend(['当前架构', '关键模块', '当前问题', '修正方案'])
        if any(token in normalized for token in ['语音', 'stt', 'tts', 'wake', '录音', '音频']):
            required_sections.append('语音链路')
        if any(token in normalized for token in ['日志', '输出日志', '观测', 'debug', '调试']):
            required_sections.append('日志与观测')
        if any(token in normalized for token in ['补丁', '怎么改', '修正', '方案', '修改', '实现']):
            required_sections.append('落地修改')
        if looks_action_planning_followup(normalized) or any(token in normalized for token in ['先动哪块', '先改哪块', '先补哪块', '优先做什么', '怎么下手', '怎么测试', '测试指令']):
            required_sections.extend(['当前问题', '下一步', '最小改动', '测试验证'])
        if any(token in normalized for token in ['人设', '智慧层', '任务层', '主助手', '陪伴']):
            required_sections.append('人格层与任务层')
        if not required_sections:
            required_sections.extend(['问题', '方案'])
        required_sections = list(dict.fromkeys(section for section in required_sections if section))
        return TurnContract(response_mode=mode, task_contract=required_sections, should_use_glossary=self.should_use_glossary(text), should_be_structured=(mode != 'chat'), cognitive_persona_id=cognitive_persona_id, reasoning_tier='strong_local' if mode in {'analysis', 'task', 'repair', 'debug_explain'} else 'standard', grounding_required=mode in {'analysis', 'task', 'repair', 'debug_explain', 'factual_explain'}, persona_scope='task_wrap_only' if mode != 'chat' else 'full_social', carryover_mode='task_only' if mode != 'chat' else 'none')

    def looks_complex(
        self,
        text: str,
        *,
        keywords: list[str],
        complexity_phrases: list[str],
        length_threshold: int,
        multiline_threshold: int,
        keyword_score_threshold: int,
    ) -> bool:
        raw = text or ''
        normalized = self._norm(raw)
        if len(raw) >= length_threshold:
            return True
        if raw.count('\n') + 1 >= multiline_threshold:
            return True
        keyword_score = sum(1 for kw in keywords if kw.lower() in normalized)
        if keyword_score >= keyword_score_threshold:
            return True
        if any(phrase.lower() in normalized for phrase in complexity_phrases):
            return True
        return False
