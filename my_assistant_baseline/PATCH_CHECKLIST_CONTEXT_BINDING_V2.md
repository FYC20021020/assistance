# Context Binding v2 Patch Checklist

## This patch fixes
- Recent topic not being locked as the active thread anchor
- Generic follow-up questions (e.g. “能给我一个可行的方案吗”) jumping back to older unresolved topics
- Voice ASR drift around the current topic (e.g. 鲸鱼 -> 鲜鱼 / 模样) being passed straight through without a soft confirmation
- Factual/topic explanation turns being treated as ordinary companion chat

## Changed files
- `backend/app/control/context_binding.py`
- `backend/app/control/turn_classifier.py`
- `backend/app/core/task_planner.py`
- `backend/app/control/style_controller.py`
- `backend/app/core/session_state.py`
- `backend/app/storage/transcript_store.py`
- `backend/app/models/router.py`
- `backend/app/runtime/turn_runner.py`
- `backend/app/audio/confirmation.py`
- `backend/app/audio/asr_pipeline.py`
- `backend/app/main.py`
- `backend/app/core/orchestrator.py`
- `backend/app/control/response_renderer.py`
- `backend/app/core/persona_guard.py`
- `backend/tests/test_context_binding_followup_v2.py`

## What changed
1. Added `factual_explain` as a dedicated response mode.
2. Added thread-level topic binding helpers.
3. Added active task anchor strengthening for factual/topic turns.
4. Added generic follow-up rebinding logic in router.
5. Added topic-filtered recent factual transcript context.
6. Added session notes to session state.
7. Added anchor-aware ASR soft confirmation for medium-confidence topic drift.
8. Kept style control constrained on factual turns.

## Apply order
1. Replace the listed files.
2. Run `PYTHONPATH=. pytest -q backend/tests/test_context_binding_followup_v2.py`
3. Run `PYTHONPATH=. pytest -q`

## Verified in this patch workspace
- `PYTHONPATH=. pytest -q backend/tests/test_context_binding_followup_v2.py backend/tests/test_task_anchor_v1.py backend/tests/test_turn_classifier_v1.py backend/tests/test_audio_confirmation_rebalance.py`
- `PYTHONPATH=. pytest -q`
