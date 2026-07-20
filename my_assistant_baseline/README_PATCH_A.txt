Patch A - Persona/Reasoning Boundary + State Fields

Changed runtime/code files:
- backend/app/control/turn_contract.py
- backend/app/control/turn_classifier.py
- backend/app/control/continuation.py
- backend/app/core/session_state.py
- backend/app/core/router.py
- backend/app/models/router.py
- backend/app/runtime/turn_runner.py
- backend/app/schemas/chat.py

Changed/added tests:
- backend/tests/test_control_plane_state_domains.py
- backend/tests/test_router_structured_carryover.py
- backend/tests/test_turn_classifier_v1.py
- backend/tests/test_p3_routing_and_transcript.py

Verified with:
- pytest -q backend/tests/test_control_plane_state_domains.py backend/tests/test_turn_classifier_v1.py backend/tests/test_router_structured_carryover.py backend/tests/test_p3_routing_and_transcript.py backend/tests/test_phase22_architecture_grounding.py
- pytest -q
