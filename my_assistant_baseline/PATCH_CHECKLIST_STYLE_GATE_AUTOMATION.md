# style_gate_automation_v1

## What this patch changes

### 1. Automatic style gating
Added a runtime `StyleController` that decides per turn whether the active persona should be:
- `strict`
- `soft`
- `playful`

The decision is based on:
- response mode
- recent user correction pressure
- low-confidence / confirmation pressure
- persona profile baseline
- cooldown since last visible playful turn

### 2. Persona-linked frequency and intensity
Each persona now has `style_behavior` parameters.
This means:
- `companion_main` can keep a low-dose tsundere /任性 flavor
- `core` remains almost always restrained
- `omniscient` stays light and low-frequency

### 3. Better boundary between flavor and judgment
The patch does **not** delete personality.
It does:
- keep mild flavor in safe windows
- suppress strong second-person mind-reading in task / correction flows
- force strict mode after recent correction or low-confidence turns

### 4. “结论” cleanup
Structured task answers still keep internal structure, but the patch removes hard literal `结论:` injection from rendered output.
This directly addresses the “why is it saying 结论” problem.

### 5. Relation-correction detection
`TurnClassifier` and `TaskPlanner` now catch relation-reversal corrections such as:
- `我没敷衍她`
- similar `我没/不是 + 关系动词 + 他/她/你`

This reduces the chance that those turns fall back into companion-default social misread.

## Why this patch is the right next step

This patch does **not** try to solve everything at once.
It is intentionally placed between:
- your earlier task-anchor / short-context fixes
- and later factual-grounding / provenance work

Reason:
- right now the assistant still needs some human-like flavor
- but the flavor must be state-driven, not always-on
- and it must not override correction, explanation, or factual reliability

So this patch focuses on **style control as infrastructure**.

## Included files
- backend/app/control/style_controller.py
- backend/app/persona/profile.py
- backend/app/core/session_state.py
- backend/app/control/response_renderer.py
- backend/app/control/turn_classifier.py
- backend/app/core/task_planner.py
- backend/app/core/orchestrator.py
- backend/tests/test_patch_b1_render_and_router.py
- backend/tests/test_style_controller_v1.py
- data/personas/*.json
- backend/data/personas/*.json

## Tests I ran successfully
```bash
pytest -q backend/tests/test_patch_b1_render_and_router.py backend/tests/test_style_controller_v1.py backend/tests/test_task_anchor_v1.py backend/tests/test_phase23r_constrained_social_generation.py
pytest -q backend/tests/test_turn_classifier_v1.py backend/tests/test_router_structured_carryover.py backend/tests/test_control_plane_state_domains.py
```

## Recommended local verification order

### A. Naturalness regression
1. Ask for architecture explanation again.
2. Confirm the reply no longer starts with hard `结论:`.
3. Confirm it sounds structured but more like spoken Chinese.

### B. Correction regression
1. Send: `我没敷衍她`.
2. Confirm it routes like correction / clarification rather than ordinary companion chat.
3. Confirm it no longer flips subject/object into `你在敷衍我` style framing.

### C. Style automation regression
1. Use relaxed social turns and praise.
2. Check that companion can show a little mild任性.
3. Immediately follow with correction / clarification.
4. Check that visible 任性 drops sharply on the next turn.

### D. Low-confidence safety
1. Reproduce an ASR confirmation case.
2. Confirm the next turn style is restrained rather than playful.

## What this patch does not solve yet
- full factual-answer routing
- provenance badges like grounded / free-chat / memory-only
- session compaction
- stronger factual anti-hallucination policy for animal / science / knowledge turns

## Next plan after this patch

### P1
- Add `factual_answer` response mode.
- Show explicit answer basis in transcript / dev UI.

### P1.5
- Bind task-anchor priority harder over social residue in correction / factual turns.

### P2
- Add session notes / compaction so style remains stable over longer dialogs.
