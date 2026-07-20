
# Patch batch 1+2+5 manifest

## Included goals
- Step 1: replace rigid `comfort_request` parsing with generalized support-directive decomposition.
- Step 2: persist short-horizon interaction directives in session state so short follow-ups continue the same requested social mode.
- Step 5: add a future model-assisted turn-state parser interface and configuration scaffold.

## Changed files
- `backend/app/control/turn_state_parser.py`
- `backend/app/control/turn_state_model_interface.py` (new)
- `backend/app/config.py`
- `backend/app/models/capabilities.py`
- `backend/app/core/session_state.py`
- `backend/app/runtime/turn_runner.py`
- `backend/app/control/turn_classifier.py`
- `backend/app/core/task_planner.py`
- `backend/app/models/router.py`
- `backend/tests/test_turn_state_parser_v1.py`
- `backend/tests/test_step125_parser_interface_and_state.py` (new)

## Focused success criteria
1. Explicit user asks such as `你安慰我`, `你逗逗我开心`, `你夸夸我`, `你陪我聊会儿` all map to `support_request` rather than requiring one enum per phrase.
2. Short carry-over turns such as `嗯`, `对`, `继续` inherit the pending interaction directive instead of falling back to generic social rebalance.
3. Parser output carries `interaction_directive` and `parser_metadata` so a stronger parser model can be attached later without changing the response contract again.
