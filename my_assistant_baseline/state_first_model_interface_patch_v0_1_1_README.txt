state_first_model_interface_patch_v0_1_1_compat_fix

Fix scope:
- restore backward-compatible public reasoning_tier values
- keep existing tests/contracts expecting: lite / standard / strong_local / external

Root cause:
- v0.1 normalized outward reasoning_tier to light/default/strong/external
- existing routing/transcript tests still assert strong_local

Files included:
- backend/app/models/capabilities.py
