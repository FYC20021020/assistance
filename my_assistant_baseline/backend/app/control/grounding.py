from __future__ import annotations

import unicodedata

from backend.app.core.task_planner import TaskPlan
from backend.app.core.session_state import SessionState
from backend.app.schemas.core import SnapshotRecord
from backend.app.utils.project_architecture import build_app_tree_snapshot, build_role_hints, should_attach_architecture_snapshot


class GroundingBuilder:
    def build(
        self,
        *,
        session_state: SessionState | None,
        last_snapshot: SnapshotRecord | None,
        task_plan: TaskPlan,
        user_text: str,
    ) -> str:
        sections: list[str] = []
        sections.append('事实锚点（高优先级，只允许基于这些事实组织回答；不知道就直接说不知道，禁止脑补未接入技术栈）：')
        sections.append(f'- 当前任务模式：{task_plan.response_mode}')
        if task_plan.required_sections:
            sections.append('- 当前任务应覆盖：' + '、'.join(task_plan.required_sections))
        if session_state is not None:
            dialogue_state = getattr(session_state, 'dialogue_state', {}) or {}
            persona_state = getattr(session_state, 'persona_state', {}) or {}
            input_state = getattr(session_state, 'input_state', {}) or {}
            sections.append(f"- 当前会话 persona：{persona_state.get('active_persona_id') or session_state.active_persona_id}")
            sections.append(f"- 当前模型别名：{persona_state.get('active_model_alias') or session_state.active_model_alias}")
            sections.append(f"- 当前会话 response_mode：{dialogue_state.get('response_mode') or session_state.metadata.get('response_mode') or 'chat'}")
            if dialogue_state.get('task_contract'):
                sections.append('- 当前会话 task_contract：' + '、'.join(str(x) for x in dialogue_state.get('task_contract') or []))
            if input_state.get('last_reliable_user_text'):
                sections.append(f"- 最近可靠用户输入：{str(input_state.get('last_reliable_user_text'))[:120]}")
            if input_state.get('last_turn_needs_confirmation'):
                sections.append('- 上一轮语音/输入存在待确认状态')
            correction_ledger = dialogue_state.get('correction_ledger') or []
            if correction_ledger:
                last_correction = correction_ledger[-1]
                sections.append(f"- 最近一条用户纠正：{str(last_correction.get('text') or '')[:120]}")
            if dialogue_state.get('last_turn_summary'):
                sections.append(f"- 上一轮任务摘要：{str(dialogue_state.get('last_turn_summary'))[:160]}")
        if last_snapshot is not None:
            snap = last_snapshot.state or {}
            if snap.get('response_mode'):
                sections.append(f"- 最近 snapshot response_mode：{snap.get('response_mode')}")
            if snap.get('task_contract'):
                sections.append('- 最近 snapshot task_contract：' + '、'.join(str(x) for x in snap.get('task_contract') or []))
        normalized = unicodedata.normalize('NFKC', user_text or '')
        if task_plan.response_mode in {'reply_clarification', 'user_correction'}:
            sections.append('- 当前是澄清/纠错回合：先纠正上一轮偏差，再给修正后的简洁表达；禁止关系化脑补。')
        if should_attach_architecture_snapshot(user_text) or task_plan.response_mode == 'system_explain':
            sections.append(build_app_tree_snapshot())
            sections.append(build_role_hints())
            sections.append('- 如果用户问的是当前项目/文件架构，只能优先引用上面的真实目录快照；快照里没有的内容不要编。')
        if any(token in normalized for token in ['日志', '报错', 'traceback', 'error', 'debug']):
            sections.append('- 用户当前问题与日志/报错/调试有关，应优先解释已观察到的问题与修正方向')
        return '\n'.join(sections)
