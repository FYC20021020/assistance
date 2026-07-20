from backend.app.control.turn_state_parser import parse_turn_state


class DummyState:
    def __init__(self):
        self.latest_turn_state = None
        self.interaction_directive = None

    def get_interaction_directive(self):
        return self.interaction_directive


def test_parse_turn_state_emits_parser_metadata():
    result = parse_turn_state('你陪我聊会儿')
    assert result.parser_metadata
    assert result.parser_metadata['parser'] == 'turn_state_parser_v2'


def test_turn_state_parser_marks_support_request_direction():
    result = parse_turn_state('你安慰安慰我吧')
    assert result.active_thread == 'affective'
    assert result.target_relation == 'assistant_supports_user'
    assert result.reply_contract == 'comfort_first'


def test_turn_state_parser_generalizes_uplift_request_without_new_mode_per_phrase():
    result = parse_turn_state('你逗逗我开心嘛')
    assert result.active_thread == 'affective'
    assert result.target_relation == 'assistant_supports_user'
    assert result.reply_contract == 'comfort_first'


def test_turn_state_parser_recovers_support_carryover_from_pending_directive():
    state = DummyState()
    state.interaction_directive = {
        'requested': True,
        'raw_phrase': '安慰我',
        'action': 'comfort',
        'style_hint': 'warm',
        'target': 'user',
        'source': 'explicit',
        'persist': True,
    }
    result = parse_turn_state('嗯', session_state=state)
    assert result.active_thread == 'affective'
    assert result.target_relation == 'assistant_supports_user'
    assert result.reply_contract == 'comfort_first'


def test_turn_state_parser_does_not_misread_user_helping_other_as_assistant_directive():
    result = parse_turn_state('我想去安慰她一下')
    assert result.requested_assistant_act is None
    assert result.target_relation is None
