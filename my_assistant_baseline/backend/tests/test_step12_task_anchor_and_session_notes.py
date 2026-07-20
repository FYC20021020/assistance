from backend.app.control.context_binding import bind_user_text_to_anchor
from backend.app.core.session_state import SessionState
from backend.app.memory.session_notes import distill_session_note, render_session_notes_block
from backend.app.runtime.turn_runner import TurnRunner


def _noop(*args, **kwargs):
    return None


class _DummyTranscriptStore:
    def append_turn(self, **kwargs):
        class _T:
            transcript_id = 'tx-1'
        return _T()


class _DummyRouter:
    pass


class _DummyOrchestrator:
    pass


def _read_runtime(*args, **kwargs):
    return None, False, False, None


def test_task_anchor_v11_normalizes_vague_topic_and_preserves_pending_fields():
    state = SessionState(session_id='s-anchor', workspace_id='default', active_persona_id='companion_main', turn_count=5)
    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['当前架构', '关键模块', '下一步'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='当前架构',
        user_goal='解释当前架构',
        next_expected_step='关键模块',
        unresolved_question='当前架构怎么拆',
        answer_depth='structured',
        anchor_strength=3,
        updated_turn=5,
    )

    state.set_task_anchor(
        response_mode='analysis',
        task_contract=['当前架构', '关键模块', '下一步'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='这个呢',
        user_goal=' ',
        next_expected_step='那个',
        unresolved_question=None,
        answer_depth=None,
        anchor_strength=3,
        updated_turn=6,
    )

    anchor = state.task_anchor
    assert anchor.get('current_topic') == '当前架构'
    assert anchor.get('next_expected_step') == '关键模块'
    assert anchor.get('pending_step') == '关键模块'
    assert anchor.get('unresolved_question') == '当前架构怎么拆'
    assert anchor.get('answer_depth') == 'structured'
    assert anchor.get('created_turn') == 5


def test_turn_runner_prefers_prior_anchor_topic_for_short_vague_followup():
    state = SessionState(session_id='s-runner', workspace_id='default', active_persona_id='companion_main')
    state.set_task_anchor(
        response_mode='system_explain',
        task_contract=['文件架构', '真实目录结构'],
        reasoning_tier='strong_local',
        grounding_required=True,
        persona_scope='task_wrap_only',
        current_topic='文件架构',
        next_expected_step='真实目录结构',
        anchor_strength=3,
    )

    assert TurnRunner._infer_current_topic('这个呢', [], 'system_explain', session_state=state) == '文件架构'
    assert TurnRunner._infer_next_step([], session_state=state, user_text='这个呢') == '真实目录结构'


def test_session_notes_compaction_merges_same_topic_and_preserves_latest_open_loop():
    state = SessionState(session_id='s-note', workspace_id='default', active_persona_id='companion_main', turn_count=4)
    state.append_session_note(
        topic='当前架构',
        response_mode='analysis',
        user_goal='解释当前架构',
        open_loop='关键模块',
        note='先讲了总览',
        updated_turn=1,
        ttl=8,
        priority=0.9,
    )
    state.append_session_note(
        topic='当前架构',
        response_mode='analysis',
        user_goal='解释当前架构',
        open_loop='目录结构',
        pending_step='目录结构',
        note='后面补目录结构',
        resolved_items=['总览'],
        updated_turn=4,
        ttl=8,
        priority=0.85,
    )

    notes = state.recent_session_notes(limit=4)
    assert len(notes) == 1
    note = notes[0]
    assert note.get('topic') == '当前架构'
    assert note.get('open_loop') == '目录结构'
    assert note.get('pending_step') == '目录结构'
    assert '总览' in ''.join(note.get('resolved_items') or [])


def test_render_session_notes_block_skips_expired_and_prefers_high_signal_rows():
    block, used = render_session_notes_block(
        [
            {'topic': '旧话题', 'user_goal': '旧目标', 'open_loop': '旧问题', 'updated_turn': 1, 'ttl': 1, 'priority': 0.9},
            {'topic': '当前架构', 'user_goal': '解释当前架构', 'pending_step': '关键模块', 'updated_turn': 5, 'ttl': 8, 'priority': 0.95},
        ],
        limit=3,
        max_chars=220,
        current_turn=6,
    )

    assert used == 1
    assert '当前架构' in block
    assert '关键模块' in block
    assert '旧话题' not in block


def test_distill_session_note_uses_task_anchor_pending_step_and_skips_social_ack():
    anchor = {'current_topic': '文件架构', 'pending_step': '真实目录结构', 'user_goal': '解释文件架构'}
    note = distill_session_note(
        user_text='这个呢',
        reply_text='嗯，当前主要先看目录结构。',
        response_mode='system_explain',
        topic=None,
        entities=['文件架构'],
        turn_index=3,
        task_anchor=anchor,
    )
    assert note.get('topic') == '文件架构'
    assert note.get('pending_step') == '真实目录结构'
    assert note.get('open_loop') in {'这个呢', '真实目录结构'}

    social = distill_session_note(
        user_text='真棒',
        reply_text='谢谢。',
        response_mode='social_ack',
        topic='夸奖',
        entities=['夸奖'],
        turn_index=4,
        task_anchor=anchor,
    )
    assert social == {}


def test_render_session_notes_filters_cross_scope_social_noise_for_task_prompt() -> None:
    notes = [
        {
            'topic': '任务锚点',
            'user_goal': '修 step d',
            'pending_step': '先改 context binding',
            'priority': 0.9,
            'ttl': 8,
            'updated_turn': 7,
            'response_mode': 'analysis',
            'scope': 'task',
        },
        {
            'topic': '委屈',
            'user_goal': '想被安慰',
            'open_loop': '继续安慰',
            'priority': 0.3,
            'ttl': 8,
            'updated_turn': 8,
            'response_mode': 'support',
            'scope': 'social',
        },
    ]
    block, count = render_session_notes_block(
        notes,
        limit=2,
        current_turn=8,
        response_mode='analysis',
        current_topic='任务锚点',
        active_topic={'label': '任务锚点'},
    )
    assert count >= 1
    assert '修 step d' in block
    assert '想被安慰' not in block


def test_render_session_notes_keeps_topical_note_even_if_scope_differs() -> None:
    notes = [
        {
            'topic': '任务锚点',
            'user_goal': '先解释为什么优先',
            'open_loop': '下一步补代码先动哪块',
            'priority': 0.35,
            'ttl': 8,
            'updated_turn': 8,
            'response_mode': 'support',
            'scope': 'social',
        }
    ]
    block, count = render_session_notes_block(
        notes,
        limit=1,
        current_turn=8,
        response_mode='analysis',
        current_topic='任务锚点',
        active_topic={'label': '任务锚点'},
    )
    assert count == 1
    assert '先解释为什么优先' in block


def test_generic_followup_does_not_bind_to_stale_anchor() -> None:
    anchor = {
        'current_topic': 'task anchor',
        'entities': ['task anchor'],
        'updated_turn': 2,
    }
    result = bind_user_text_to_anchor('那下一步呢', anchor, current_turn=5)
    assert result['bound_to_anchor'] is False
    assert result['reason'] == 'generic_followup_anchor_too_old'
