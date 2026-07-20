Patch name: state_first_model_interface_v0_1
Scope: combine the first few planned steps into one minimal infrastructure patch

Included work
1. Model capability abstraction scaffold
   - Added backend/app/models/capabilities.py
   - Added ModelCapabilityProfile
   - Added normalized reasoning tier mapping

2. Turn-state structured intermediate layer
   - Added backend/app/control/turn_state_parser.py
   - Added TurnStateSchema
   - Added bootstrap parser for:
     * comfort_request direction
     * affective ack resume from residue
     * task / weak action follow-up subthread tagging

3. Main-chain integration point
   - TurnRunner now parses and stores latest turn state during prepare_routed_turn
   - Transcript metadata now carries turn_state
   - SessionState now stores latest_turn_state

4. Router / model profile compatibility prep
   - ModelProfile now supports capability_profile
   - default model profiles now include capability metadata

5. Minimal contract extension
   - TurnClassifier now recognizes comfort_request
   - comfort_request gets a dedicated contract instead of falling back to plain chat/social flow

Files changed
- backend/app/models/capabilities.py
- backend/app/control/turn_state_parser.py
- backend/app/control/turn_classifier.py
- backend/app/models/router.py
- backend/app/core/session_state.py
- backend/app/runtime/turn_runner.py
- backend/tests/test_turn_state_parser_v1.py

What this patch IS
- infrastructure patch
- state-first migration entry point
- model-interface preparation patch
- minimal comfort-request direction fix at the classifier/state layer

What this patch is NOT yet
- full model-backed structured-output parser
- full replacement of existing heuristics
- complete rewrite of fresh_question_override / action cursor behavior
- stronger model switch implementation
- full behavioral cleanup of surface style leakage

Validation run
- backend/tests/test_turn_state_parser_v1.py
- backend/tests/test_turn_classifier_v1.py
- backend/tests/test_step3e_dual_track_continuity.py
- backend/tests/test_control_plane_state_domains.py
- backend/tests/test_step12_task_anchor_and_session_notes.py
- backend/tests/test_step3b_fresh_question_override.py
- backend/tests/test_step3d_ack_zero_weight_and_weak_action.py
- backend/tests/test_router_structured_carryover.py

Result
- all selected tests passed in the patch workspace
