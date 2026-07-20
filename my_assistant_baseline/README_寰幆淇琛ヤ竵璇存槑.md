# 循环修复补丁说明

基线：`my_assistant_baseline_极大bug.zip`

这份补丁不是继续堆新的上下文层，而是专门切断以下循环链：

1. 旧 `task_anchor` 没有真正过期
2. social 回合不清/不降权旧 anchor
3. 短句太容易被判断为 follow-up，从而再次从 `session_state` 恢复旧主题
4. `recent_transcript_context` 会把旧 assistant 话语继续喂回模型，形成自我强化

## 这次改了什么

### 1. `backend/app/core/session_state.py`
- 给 `task_anchor` 增加 `resume_count` 和 `non_task_turns`
- 新增：
  - `weaken_task_anchor()`：非任务回合后降权/清空旧 anchor
  - `note_anchor_resume()`：记录 anchor 被恢复过几次
  - `should_block_anchor_resume()`：阻止旧 anchor 反复复活

### 2. `backend/app/models/router.py`
- `_should_resume_from_task_anchor()` 现在必须满足：
  - anchor 足够新（`max_turn_gap=1`）
  - 不是 social/phatic 回合
  - 不是低置信确认回合
  - anchor 没被 social 污染，也没有连续恢复过
- `_looks_anchor_followup()` 大幅收窄：
  - 去掉 `好/嗯/收到/没关系` 这类容易误判的短句
  - 去掉 `方案/怎么做/能养吗` 这类宽泛触发
  - 只保留真正的显式 follow-up 词，或明确重复当前 topic
- 当路由是 `triggered_by=session_state` 时，会调用 `session_state.note_anchor_resume()`

### 3. `backend/app/runtime/turn_runner.py`
- `social_ack/phatic_short_reply` 不再只是写 `social_residue`，还会对旧 `task_anchor` 做衰减
- 连续两轮 social 后，旧 anchor 会被清空
- `social_boundary_feedback` 更激进：一轮就可清掉旧 anchor
- 非 task 回合也会对旧 anchor 做衰减
- task_only 回合继续更新 anchor，但 anchor_strength 更保守

### 4. `backend/app/core/orchestrator.py`
- `recent_transcript_context` 不再默认用于所有 chat 回合
- 只在这些模式下注入：
  - `reply_clarification`
  - `user_correction`
  - `social_boundary_feedback`
  - `analysis/task/debug_explain/system_explain/factual_explain`
- 普通 `chat` 只在用户明确提到“刚才/上一句/还记得/前面”这类回忆提示词时，才注入最近 transcript

### 5. `backend/app/control/response_renderer.py`
- 防止 correction 前缀重复，例如：`我直接改正。我直接改正。`
- 额外过滤几类会放大串台的元句：
  - “刚才那个回复是不是有点奇怪了”
  - “我也没想到会突然串台”
  - “那我重新讲一下”
  - “你不是最想听这个的吗”

### 6. `backend/tests/test_loop_guard_regression_v1.py`
新增 3 个回归测试：
- 夸奖类短句不会从旧 task anchor 续接
- 连续两个 social turn 会清掉旧 anchor
- correction 前缀不会重复

## 为什么这样改

这次不是“加更多记忆”，而是把上下文恢复改成：
- **只在真正需要时恢复**
- **恢复后不能反复无限续命**
- **social 回合不能一直给旧任务续命**
- **当前用户句子优先于旧状态**

## 已做的检测

在基线工程上覆盖这 6 个文件后，已执行：

```bash
PYTHONPATH=. pytest -q
```

结果：**全通过**（只有 1 个 warning，无失败）。

## 建议手测场景

1. 先讲一段架构，然后发：`你很厉害`
   - 预期：走 social，不要继续回旧架构
2. 连续两轮：`嗯` / `好`
   - 预期：旧 task anchor 逐渐失效
3. 明确 follow-up：`然后呢` / `再说一遍`
   - 预期：允许继续接上一轮任务
4. correction：`不是这个` / `不对`
   - 预期：不重复 `我直接改正。`
