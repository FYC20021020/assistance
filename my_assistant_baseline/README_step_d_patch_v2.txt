Step D patch v2

Changed files:
- backend/app/control/context_binding.py
- backend/app/memory/session_notes.py
- backend/app/core/orchestrator.py
- backend/app/runtime/turn_runner.py
- backend/tests/test_step12_task_anchor_and_session_notes.py

What changed:
1. Added anchor age gating for implicit generic/action-planning followups.
2. Added scoped and topic-aware session note selection for prompt injection.
3. Passed current turn / response mode / active topic into session note rendering.
4. Prevented social-like turns from inheriting prior task topic as current note topic.
5. Added tests for stale-anchor rejection and scoped note filtering.

Validation run:
pytest -q backend/tests/test_context_binding_followup_v2.py \
         backend/tests/test_step_b_task_anchor_followup_v1.py \
         backend/tests/test_step3d_ack_zero_weight_and_weak_action.py \
         backend/tests/test_step12_task_anchor_and_session_notes.py
