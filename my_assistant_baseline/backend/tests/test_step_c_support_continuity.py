from types import SimpleNamespace

from backend.app.control.turn_state_parser import parse_turn_state
from backend.app.core.orchestrator import _build_support_transition_prompt
from backend.app.core.session_state import SessionState
from backend.app.runtime.turn_runner import _update_social_residue_after_turn


def test_turn_state_parser_detects_humor_relief_request():
    state = parse_turn_state('我今天有点难受，你先逗我一下吧')
    assert state.requested_assistant_act == 'humor_relief'
    assert state.interaction_directive.get('requested') is True
    assert state.user_intent == 'support_request'


def test_turn_state_parser_does_not_misclassify_outbound_support():
    state = parse_turn_state('我想去安慰她一下，怎么安慰比较好')
    assert state.requested_assistant_act is None
    assert state.interaction_directive == {}


def test_social_residue_decays_on_task_shift_instead_of_hard_clear():
    session = SessionState(session_id='test-session', turn_count=3)
    session.set_social_residue(
        response_mode='affective_ack',
        summary='support turn',
        thread_mode='affective',
        bid_active=True,
        affective_need='comfort',
        last_assistant_act='gentle_comfort',
        updated_turn=2,
        carryover_strength=1.0,
        requested_assistant_act='gentle_comfort',
        bridge_hint='comfort_first',
    )
    routing = SimpleNamespace(
        response_mode='analysis',
        carryover_mode='task_only',
        task_contract=['analyze'],
        reasoning_tier='deep',
        grounding_required=False,
        persona_scope='main',
    )
    turn_state = {
        'user_intent': 'topic_continue',
        'task_anchor': {'bound': True},
        'requested_assistant_act': None,
    }

    _update_social_residue_after_turn(
        state=session,
        turn_state=turn_state,
        user_text='那下一步怎么修',
        reply_text='先改路由，再补测试。',
        routing_decision=routing,
    )

    residue = session.social_residue
    assert residue['active'] is True
    assert 0.5 < float(residue['carryover_strength']) < 0.7
    assert residue['turns_since_peak'] == 1
    assert residue['bridge_hint'] == 'comfort_first'


def test_support_transition_prompt_reflects_strength():
    session = SessionState(session_id='test-session-2')
    session.set_social_residue(
        response_mode='affective_ack',
        summary='support turn',
        thread_mode='affective',
        bid_active=True,
        affective_need='comfort',
        last_assistant_act='gentle_comfort',
        updated_turn=1,
        carryover_strength=0.8,
        requested_assistant_act='gentle_comfort',
        bridge_hint='comfort_first',
    )

    prompt = _build_support_transition_prompt(session_state=session, response_mode='analysis')
    assert prompt is not None
    assert '先用一句接住对方' in prompt
