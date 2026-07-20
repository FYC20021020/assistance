from backend.app.audio.voice_ingress import VoiceIngressPolicy, VoiceIngressConfig


def test_voice_ingress_allows_when_explicit_wake_word_matches():
    policy = VoiceIngressPolicy(
        VoiceIngressConfig(wake_word_enabled=True, wake_words=("星黎",), owner_phrase_enabled=False)
    )
    decision = policy.evaluate_text(
        "星黎，帮我整理今天的安排。",
        requested_auto_respond=True,
        wake_word_override="星黎",
    )
    assert decision.should_auto_respond is True
    assert decision.gate_reason == "allow"
    assert decision.matched_wake_word == "星黎"
    assert decision.normalized_text == "帮我整理今天的安排。"


def test_voice_ingress_blocks_when_explicit_wake_word_missing():
    policy = VoiceIngressPolicy(
        VoiceIngressConfig(wake_word_enabled=True, wake_words=("星黎",), owner_phrase_enabled=False)
    )
    decision = policy.evaluate_text(
        "帮我整理今天的安排。",
        requested_auto_respond=True,
        wake_word_override="星黎",
    )
    assert decision.should_auto_respond is False
    assert decision.gate_reason == "missing_wake_word"


def test_voice_ingress_owner_phrase_gate():
    policy = VoiceIngressPolicy(
        VoiceIngressConfig(
            wake_word_enabled=True,
            wake_words=("星黎",),
            owner_phrase_enabled=True,
            owner_phrases=("是我",),
        )
    )
    blocked = policy.evaluate_text(
        "星黎，帮我整理今天的安排。",
        requested_auto_respond=True,
        wake_word_override="星黎",
        owner_phrase_override="是我",
        require_owner_phrase=True,
    )
    assert blocked.should_auto_respond is False
    assert blocked.gate_reason == "missing_owner_phrase"

    allowed = policy.evaluate_text(
        "星黎，是我，帮我整理今天的安排。",
        requested_auto_respond=True,
        wake_word_override="星黎",
        owner_phrase_override="是我",
        require_owner_phrase=True,
    )
    assert allowed.should_auto_respond is True
    assert allowed.matched_owner_phrase == "是我"
    assert allowed.normalized_text == "帮我整理今天的安排。"


def test_voice_ingress_fuzzy_wake_word_match():
    policy = VoiceIngressPolicy(
        VoiceIngressConfig(wake_word_enabled=True, wake_words=("小助手",), owner_phrase_enabled=False)
    )
    decision = policy.evaluate_text(
        "找助手你在吗",
        requested_auto_respond=True,
        wake_word_override="小助手",
    )
    assert decision.should_auto_respond is True
    assert decision.matched_wake_word == "小助手"




def test_voice_ingress_generic_alias_map_is_config_driven():
    policy = VoiceIngressPolicy(
        VoiceIngressConfig(
            wake_word_enabled=True,
            wake_words=("晨光",),
            wake_aliases={"晨光": ("小星", "阿星")},
            owner_phrase_enabled=False,
        )
    )
    decision = policy.evaluate_text(
        "小星你在吗",
        requested_auto_respond=True,
        wake_word_override="晨光",
    )
    assert decision.should_auto_respond is True
    assert decision.matched_wake_word == "晨光"


def test_voice_ingress_override_without_alias_map_still_requires_exact_or_fuzzy_self_match():
    policy = VoiceIngressPolicy(
        VoiceIngressConfig(wake_word_enabled=True, wake_words=(), wake_aliases={}, owner_phrase_enabled=False)
    )
    decision = policy.evaluate_text(
        "小星你在吗",
        requested_auto_respond=True,
        wake_word_override="晨光",
    )
    assert decision.should_auto_respond is False
    assert decision.gate_reason == "missing_wake_word"


def test_voice_ingress_active_session_soft_allow_without_wake_word():
    policy = VoiceIngressPolicy(
        VoiceIngressConfig(wake_word_enabled=True, wake_words=("星黎",), owner_phrase_enabled=False)
    )
    decision = policy.evaluate_text(
        "而且它好像不太行",
        requested_auto_respond=True,
        wake_word_override="星黎",
        session_is_active=True,
        stt_confidence=0.69,
    )
    assert decision.should_auto_respond is True
    assert decision.gate_reason == "active_session_soft_allow"
