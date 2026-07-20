# Step 1 + Step 2 Patch

## Covered scope
- Step 1: Task Anchor v1.1
- Step 2: Session compaction / session notes

## Changed files
- backend/app/control/context_binding.py
- backend/app/core/session_state.py
- backend/app/memory/session_notes.py
- backend/app/runtime/turn_runner.py
- backend/app/core/orchestrator.py
- backend/tests/test_step12_task_anchor_and_session_notes.py

## What changed
### Step 1 — Task Anchor v1.1
- Added anchor topic normalization for vague follow-up text such as “这个呢 / 那个呢”.
- Preserved previous high-signal anchor fields when new turn input is too vague to overwrite them.
- Added `pending_step` and synced it with `next_expected_step`.
- Improved current topic inference for short ambiguous follow-ups so the runner prefers the live task thread.
- Improved next-step inference so generic follow-ups can reuse the previous pending step.

### Step 2 — Session compaction / session notes
- Upgraded session-note distillation so low-signal social ack/phatic turns are skipped.
- Added note priority and TTL.
- Added note compaction/merge behavior for same-topic notes.
- Improved note rendering so only non-expired, higher-signal rows are injected.
- Switched orchestrator note injection to use compacted recent notes.

## Apply
Overlay these files onto the repo root.

## Recommended tests
### Full regression
python -m pytest -q

### Targeted verification
python -m pytest -q \
  backend/tests/test_step12_task_anchor_and_session_notes.py \
  backend/tests/test_task_anchor_v1.py \
  backend/tests/test_topic_hygiene_soft_resume_v2.py \
  backend/tests/test_topic_hygiene_v1.py \
  backend/tests/test_loop_guard_v2.py \
  backend/tests/test_loop_guard_regression_v1.py
