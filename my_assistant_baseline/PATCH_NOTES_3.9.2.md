# 3.9.2 integrated patch notes

This patch bundle applies the following grouped fixes:

## Phase 1 — voice / websocket stabilization
- push-to-talk audio commits no longer require wake-word hits by default
- audio commit buffering changed from single pending slot to FIFO queue
- ambient mode still supports wake-word gating
- dev startup uses more forgiving websocket ping settings

## Phase 2 — task-first cognitive routing
- complex companion turns now carry response_mode / task_contract metadata
- companion persona can hand off cognition to core for analysis / repair / task replies
- route payloads and final responses expose response_mode and task_contract

## Phase 3 — task execution and observability
- added TaskPlanner and TaskGuard
- task replies receive stronger structured prompt contracts
- insufficient task replies trigger one retry with stricter instruction
- dev realtime console now logs summarized events instead of raw base64 floods

## Validation
- `PYTHONPATH=. pytest -q` -> all tests passed in the patched workspace
