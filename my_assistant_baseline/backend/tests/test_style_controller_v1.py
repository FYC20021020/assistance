from backend.app.control.style_controller import StyleController
from backend.app.core.session_state import SessionState
from backend.app.persona.profile import PersonaProfile, StyleBehavior


def test_companion_persona_can_enter_playful_mode_when_cooldown_open():
    controller = StyleController()
    state = SessionState(session_id='s1', active_persona_id='companion_main')
    state.persona_state['style_state']['last_playful_turn'] = -999
    profile = PersonaProfile(
        persona_id='companion_main',
        display_name='陪伴角色',
        style_behavior=StyleBehavior(defiance_base=0.36, playful_cooldown_turns=5),
    )
    decision = controller.decide(
        persona_profile=profile,
        response_mode='social_ack',
        user_text='你真的很棒',
        session_state=state,
        input_mode='voice',
        prefer_low_latency=True,
    )
    assert decision.style_mode in {'soft', 'playful'}
    assert decision.intensity > 0.0


def test_recent_repair_forces_strict_mode_even_for_companion():
    controller = StyleController()
    state = SessionState(session_id='s2', active_persona_id='companion_main')
    state.persona_state['style_state']['recent_user_repair_count'] = 1
    profile = PersonaProfile(
        persona_id='companion_main',
        display_name='陪伴角色',
        style_behavior=StyleBehavior(defiance_base=0.36, playful_cooldown_turns=5),
    )
    decision = controller.decide(
        persona_profile=profile,
        response_mode='chat',
        user_text='继续说吧',
        session_state=state,
        input_mode='text',
        prefer_low_latency=True,
    )
    assert decision.style_mode == 'strict'
    assert decision.allow_playful_sentence is False


def test_relation_correction_phrase_should_be_treated_as_user_correction():
    from backend.app.control.turn_classifier import TurnClassifier

    classifier = TurnClassifier()
    assert classifier.infer_response_mode('我没敷衍她') == 'user_correction'
