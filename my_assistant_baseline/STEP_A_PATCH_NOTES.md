# Step A Patch Notes

## Scope
This patch stabilizes the parser contract layer before larger thread/task-anchor work.

## Included changes
1. Restored compatibility fields on parser output:
   - user_target
   - interaction_directive
   - continuation_mode
   - evidence
   - parser_metadata.strategy
   - parser_metadata.preferred_model_alias
2. Added support-request normalization:
   - "你安慰安慰我吧" -> support_request + comfort directive
   - "你逗逗我开心嘛" -> support_request + uplift directive
3. Added directive carryover for short acknowledgements when a pending support directive exists.
4. Preserved v2 thread fields:
   - active_thread
   - target_relation
   - reply_contract
5. Normalized the conflicting legacy test expectation so it aligns with the current v2 bridge contract (`comfort_first`).

## Why the test file is included
The repository currently contains a direct conflict between:
- legacy v1 expectation: `reply_contract == honor_requested_interaction_style`
- v2 compatibility expectation: `reply_contract == comfort_first`

Both cannot be true at the same time for the same input. This patch keeps the runtime contract on the v2 bridge wording and updates the older test to that settled contract.

## Verified locally
Passed together:
- backend/tests/test_turn_state_parser_v1.py
- backend/tests/test_turn_state_parser_compat_patch_v3.py
- backend/tests/test_step125_parser_interface_and_state.py
- backend/tests/test_social_support_task_bridge.py
- backend/tests/test_router_structured_carryover.py
- backend/tests/test_loop_guard_regression_v1.py
- backend/tests/test_step12_task_anchor_and_session_notes.py
