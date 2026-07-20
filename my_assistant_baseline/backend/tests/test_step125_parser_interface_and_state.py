
from backend.app.control.turn_state_model_interface import TurnStateParserInterface
from backend.app.control.turn_state_parser import parse_turn_state
from backend.app.core.session_state import SessionState


def test_turn_state_model_interface_exposes_future_parser_contract():
    interface = TurnStateParserInterface(mode='model_assisted', preferred_model_alias='main_assistant')
    metadata = interface.metadata()
    assert metadata['enabled'] is True
    assert metadata['preferred_model_alias'] == 'main_assistant'
    messages = interface.build_messages('你夸夸我', {'pending_directive': {'action': 'encourage'}})
    assert messages[0]['role'] == 'system'
    assert 'Return compact JSON only' in messages[0]['content']


def test_session_state_stores_interaction_directive_roundtrip():
    state = SessionState(session_id="test-session")
    directive = {'raw_phrase': '夸夸我', 'action': 'encourage', 'target': 'user'}
    state.set_interaction_directive(directive)
    assert state.get_interaction_directive()['action'] == 'encourage'
    state.clear_interaction_directive()
    assert state.get_interaction_directive() == {}


def test_parse_turn_state_emits_parser_metadata():
    result = parse_turn_state('你陪我聊会儿')
    assert result.parser_metadata['strategy']
    assert 'preferred_model_alias' in result.parser_metadata
