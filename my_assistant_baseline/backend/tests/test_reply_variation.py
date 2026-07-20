from backend.app.core.reply_variation import diversify_reply_text


def test_diversify_reply_rotates_repeated_tail_for_companion():
    reply = "哼，那就好。我可是很在意你感受的哦。"
    recent = [
        "嗯，那就这样。我可是很在意你感受的哦。",
        "行，你接着说。",
    ]
    varied = diversify_reply_text(
        persona_id="companion_main",
        user_text="感觉还不错",
        reply_text=reply,
        recent_assistant_texts=recent,
    )
    assert varied != reply
    assert "在意你感受的哦" not in varied


def test_diversify_reply_dedupes_adjacent_sentences():
    reply = "我在。 我在。你说吧。"
    varied = diversify_reply_text(
        persona_id="companion_main",
        user_text="在吗",
        reply_text=reply,
        recent_assistant_texts=[],
    )
    assert varied.count("我在") == 1
