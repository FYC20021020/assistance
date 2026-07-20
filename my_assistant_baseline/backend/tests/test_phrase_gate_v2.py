from backend.app.control.response_renderer import ResponseRenderer


def test_task_wrap_renderer_no_longer_leaks_fixed_phrase():
    renderer = ResponseRenderer()
    rendered = renderer.render(
        persona_id='companion_main',
        base_answer='你突然问这个,是不是觉得我刚才说得不够详细?结论：当前架构分为语音输入输出、路由和记忆。',
        task_mode='analysis',
        persona_scope='task_wrap_only',
        reasoning_tier='strong_local',
        input_mode='text',
        prefer_low_latency=True,
        context={},
        style_decision={'style_mode': 'strict', 'allow_playful_sentence': False},
    )
    assert '我直接说重点' not in rendered
    assert '当前架构' in rendered


def test_social_surface_stays_clean_without_meta_prefix():
    renderer = ResponseRenderer()
    rendered = renderer.render(
        persona_id='companion_main',
        base_answer='哼，你突然问这个是不是觉得我刚才说得不够详细？其实没有。好。',
        task_mode='social_ack',
        persona_scope='full_social',
        reasoning_tier='lite',
        style_decision={'style_mode': 'strict', 'allow_playful_sentence': False},
    )
    assert '是不是觉得我刚才说得不够详细' not in rendered
