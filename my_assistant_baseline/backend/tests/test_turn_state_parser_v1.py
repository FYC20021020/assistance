
from backend.app.control.turn_state_parser import parse_turn_state
from backend.app.core.session_state import SessionState


def test_turn_state_parser_marks_support_request_direction():
    result = parse_turn_state("你安慰安慰我吧")
    assert result.user_intent == 'support_request'
    assert result.user_target == 'user'
    assert result.interaction_directive['action'] == 'comfort'
    assert result.reply_contract == 'comfort_first'


def test_turn_state_parser_generalizes_uplift_request_without_new_mode_per_phrase():
    result = parse_turn_state("你逗逗我开心嘛")
    assert result.user_intent == 'support_request'
    assert result.interaction_directive['action'] in {'uplift', 'playful'}
    assert result.task_anchor['task_mode'] == 'supportive_social'


def test_turn_state_parser_recovers_support_carryover_from_pending_directive():
    state = SessionState(session_id="test-session")
    state.set_interaction_directive(
        {
            'requested': True,
            'raw_phrase': '安慰我',
            'action': 'comfort',
            'style_hint': 'warm',
            'target': 'user',
            'source': 'explicit',
            'persist': True,
        }
    )
    result = parse_turn_state('嗯', session_state=state)
    assert result.user_intent == 'support_request'
    assert result.continuation_mode == 'directive_carryover'
    assert result.interaction_directive['source'] == 'carryover'
    assert 'directive_carryover' in result.evidence


def test_turn_state_parser_does_not_misread_user_helping_other_as_assistant_directive():
    result = parse_turn_state('我想去安慰她一下')
    assert result.user_intent != 'support_request'
    assert result.interaction_directive == {}
