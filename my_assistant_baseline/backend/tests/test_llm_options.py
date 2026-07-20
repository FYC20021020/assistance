from backend.app.main import _llm_options_for_turn


def test_llm_options_treat_audio_as_voice_for_low_latency():
    options = _llm_options_for_turn(model_name="qwen3:4b", prefer_low_latency=True, input_mode="audio")
    assert options["num_predict"] == 96


def test_llm_options_text_keeps_larger_budget():
    options = _llm_options_for_turn(model_name="qwen3:4b", prefer_low_latency=True, input_mode="text")
    assert options["num_predict"] == 128
