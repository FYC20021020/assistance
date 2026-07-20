# Stage A+B+C patch

## Included
- Stage A: recent referent state + near-turn binding
- Stage B: procedural step-chain parsing + weak progression carryover
- Stage C: recent-offer acceptance routing + anchor/runtime prompt strengthening

## Replace files
Copy the `backend/` subtree in this zip over your project root.

## Quick verify
```powershell
cd F:\assistant\my_assistant_baseline
$env:PYTHONPATH='.'
python -m pytest -q
```

## Real environment smoke cases
1. Assistant says: `要不要我给你来个没那么冷的笑话？`
   User says: `来一个`
   Expected: continue with a joke, not jump back to an older task topic.

2. Assistant gives a 3-step patch plan.
   User says: `第二步呢`
   Expected: expand step 2 directly.

3. Assistant asks: `要不要我帮你拆一下下一步？`
   User says: `可以的`
   Expected: directly continue with the offered breakdown, not repeat the same confirmation question.
