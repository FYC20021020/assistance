Patch name: state_first_model_interface_v0_1_2_explicit_trigger_fix

Root cause:
- message contains "深度分析"
- router matches explicit_main_triggers branch
- that branch hard-coded reasoning_tier='strong'
- therefore p3 routing test never used normalize_reasoning_tier in capabilities.py

Fix:
- change explicit main-trigger branch to reasoning_tier='strong_local'
- preserve current public test/runtime contract

Changed file:
- backend/app/models/router.py

Validation:
- pytest -q backend/tests/test_p3_routing_and_transcript.py
- pytest -q
- full suite passed in patch workspace
