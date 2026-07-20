from backend.app.control.reply_guard import ReplyGuard
from backend.app.core.persona_guard import PersonaGuard
from backend.app.core.task_guard import TaskGuard
from backend.app.core.task_planner import TaskPlan
from backend.app.persona.registry import PersonaRegistry
from backend.app.persona.baseline_registry import PersonaBaselineRegistry


def test_reply_guard_combines_task_and_persona_risks():
    registry = PersonaRegistry('data/personas', 'data/voices')
    baseline_registry = PersonaBaselineRegistry(registry.persona_dir)
    guard = ReplyGuard(task_guard=TaskGuard(), persona_guard=PersonaGuard(baseline_registry))

    report = guard.evaluate(
        task_plan=TaskPlan(response_mode='analysis', required_sections=['结论', '问题', '方案'], must_cover_keywords=['问题', '方案']),
        persona_id='companion_main',
        user_text='分析一下现在的问题并给方案',
        reply_text='首先，用户说了一个问题。',
    )

    assert report.action in {'retry', 'replace'}
    assert report.severity in {'medium', 'high', 'critical'}
    assert report.task_guard is not None
    assert report.persona_guard is not None
