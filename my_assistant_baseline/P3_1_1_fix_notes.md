# P3.1.1 Fix Notes

## Root cause
Tests failed because `backend/app/config.py` had been changed to prefer `data/personas` and `data/voices`, but those directories existed and were empty in the current project package. The actual persona/voice JSON files still lived under `backend/data/personas` and `backend/data/voices`.

That caused `/chat` to initialize `PersonaRegistry` against an empty `data/personas` directory. When it tried to resolve `core`, it fell back to `core.json` in that empty directory and raised `FileNotFoundError`.

## What this patch changes
1. `backend/app/config.py`
   - Makes persona/voice directory resolution robust.
   - Prefers a populated `data/personas` or `data/voices` directory.
   - Falls back to `backend/data/personas` and `backend/data/voices` if the new directories exist but are empty.

2. Adds resource files to the new runtime-facing locations:
   - `data/personas/core.json`
   - `data/personas/companion_main.json`
   - `data/personas/omniscient.json`
   - `data/voices/core_default.json`
   - `data/voices/companion_main_v2.json`
   - `data/voices/omniscient_observer_v2.json`

## Expected result
After applying the patch:
- `python -m pytest -q` should pass.
- `/chat` should no longer fail on missing `data/personas/core.json`.
