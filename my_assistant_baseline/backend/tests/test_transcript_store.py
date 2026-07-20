from backend.app.storage.transcript_store import TranscriptStore


def test_transcript_store_append_and_list(tmp_path):
    store = TranscriptStore(tmp_path)
    record = store.append_turn(
        session_id="s1",
        turn_index=1,
        workspace_id="default",
        persona_id="core",
        persona_display_name="主助手",
        model_alias="main_assistant",
        model_name="qwen3:8b",
        model_tier="strong",
        route_reason="test",
        user_text="你好",
        assistant_text="你好，我在。",
    )
    rows = store.list_by_session("s1")
    assert len(rows) == 1
    assert rows[0]["transcript_id"] == record.transcript_id
    assert rows[0]["assistant_text"] == "你好，我在。"


def test_recent_context_skips_guard_fallback_lines(tmp_path):
    store = TranscriptStore(tmp_path)
    store.append_turn(
        session_id="s1",
        turn_index=1,
        workspace_id="default",
        persona_id="companion_main",
        persona_display_name="陪伴角色",
        model_alias="fast_persona",
        model_name="qwen3:4b",
        model_tier="fast",
        route_reason="default",
        user_text="测试一下",
        assistant_text="收到。你接着说，我跟着你。",
    )
    store.append_turn(
        session_id="s1",
        turn_index=2,
        workspace_id="default",
        persona_id="companion_main",
        persona_display_name="陪伴角色",
        model_alias="fast_persona",
        model_name="qwen3:4b",
        model_tier="fast",
        route_reason="default",
        user_text="你好啊",
        assistant_text="嗯，听见了。你好呀。",
    )
    context, used = store.render_recent_context("s1", limit=4, max_chars=500)
    assert used == 1
    assert "收到。你接着说，我跟着你。" not in context
    assert "自然回了招呼" in context


def test_recent_context_uses_continuity_style_for_companion(tmp_path):
    store = TranscriptStore(tmp_path)
    store.append_turn(
        session_id="s2",
        turn_index=1,
        workspace_id="default",
        persona_id="companion_main",
        persona_display_name="陪伴角色",
        model_alias="main_assistant",
        model_name="qwen3:8b",
        model_tier="strong",
        route_reason="persona_priority",
        user_text="我刚才有点烦。",
        assistant_text="我在，你先慢一点说。",
    )
    context, used = store.render_recent_context("s2", limit=2, max_chars=300)
    assert used == 1
    assert "延续感提示" in context
    assert "用户刚才更在意的是" in context
    assert "你上一句先稳住了语气" in context
    assert "刚才用户主要在说" not in context
    assert "我在，你先慢一点说。" not in context
