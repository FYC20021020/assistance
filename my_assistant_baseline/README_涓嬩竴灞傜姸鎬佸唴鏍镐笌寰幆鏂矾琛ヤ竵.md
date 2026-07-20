# 下一层状态内核与循环断路补丁

适用基线：`my_assistant_baseline_极大bug.zip`

## 这次补丁解决什么

这次不是继续堆更多上下文层，而是专门切断这条状态循环链：

1. 旧 `task_anchor` 过期太慢，甚至跨多轮仍能复活
2. `social_ack / phatic` 回合只写 `social_residue`，不会给旧任务锚点降权
3. 短句 follow-up 识别过宽，像“嗯”“好”“很厉害”这类也容易被误认成继续刚才任务
4. assistant 自己上一轮的说法会通过 recent transcript 再喂回去，形成自我强化
5. correction 回合会叠加模板或重新拉回旧话题

## 文件级改动

### 1. `backend/app/core/session_state.py`
新增线程级最小循环控制：
- `loop_guard`
- `task_anchor.resume_count`
- `task_anchor.non_task_turns`
- `weaken_task_anchor()`
- `note_anchor_resume()`
- `should_block_anchor_resume()`
- `note_reply_pattern()`

思路：
- 旧 anchor 连续被 social 污染后降权/清空
- 同一类 assistant 回复连续重复时，触发 loop guard，并清掉旧 anchor / social residue

### 2. `backend/app/models/router.py`
收窄旧 anchor 恢复条件：
- `max_turn_gap` 从宽松恢复改成只允许最近 1 轮
- 新增 `should_block_anchor_resume()` 检查
- 只有真正明确的 follow-up 才允许从旧 anchor 恢复
- 移除“嗯 / 好 / 没关系 / 收到 / 方案吗 / 可行吗”这类会误绑的短句恢复

### 3. `backend/app/runtime/turn_runner.py`
把 social 回合变成“只消费上下文，不给旧任务续命”：
- `social_ack / phatic_short_reply`：写 social residue 后，衰减旧 task anchor
- `social_boundary_feedback`：更强地衰减/清理旧 task anchor
- 每轮写 transcript 后调用 `note_reply_pattern()`，让重复模板能触发 loop guard

### 4. `backend/app/core/orchestrator.py`
收窄 recent transcript 注入范围：
- 普通 chat 不再默认注入 recent transcript
- 只有显式回忆信号（刚才 / 上一句 / 前面 / 还记得）或 task/correction/factual 类回合才注入
- 关闭强 query rewrite 的 anchor runtime block，避免旧锚点直接改写当前用户句子

### 5. `backend/app/control/response_renderer.py`
修 correction / 串台放大：
- 防止 correction 前缀重复叠加
- 过滤掉会放大串台的元句，比如：
  - “你不是最想听这个的吗”
  - “我也没想到会突然串台”
  - “刚才那个回复是不是有点奇怪了”

### 6. `backend/app/control/context_binding.py`
把 generic follow-up 缩回最小集合：
- 只保留真正明确的继续类短句
- 去掉“方案吗 / 可行吗 / 能养吗 / 怎么养 / 这个呢 / 那个呢”这类过宽绑定
- `_strip_edges()` 增加去掉前缀“这 / 那 / 这个 / 那个”

### 7. 测试
- 修改：`backend/tests/test_context_binding_followup_v2.py`
- 新增：`backend/tests/test_loop_guard_v2.py`

## 测试结果
在基线 `my_assistant_baseline_极大bug.zip` 上覆盖本补丁后，执行：

```powershell
$env:PYTHONPATH='.'
python -m pytest -q
```

结果：
- 全量通过
- 1 个 warning
- 0 个 failure

## 手工回归建议
优先验证这几组：

1. 先讲架构，再发“你很厉害 / 可以可以很厉害”
   - 预期：不要再被拉回旧架构

2. 连续两轮“嗯 / 好 / 收到”
   - 预期：旧 task anchor 应衰减或清空，不要继续强行续接

3. 明确 follow-up：“然后呢 / 再说一遍 / 具体点”
   - 预期：仍然可以继续刚才明确任务

4. 串台后发“不对 / 不是这个 / 串台了”
   - 预期：不要继续沿旧主题跑，要直接重锚定

## 与后续修改是否冲突
这版补丁是“减法修复”，不是新增更多上下文层。它主要建立：
- 更严格的旧锚点衰减
- 更窄的短句恢复
- 更轻的 transcript 注入
- 简单 loop guard

所以它和后续的：
- `answer_basis`
- `factual grounding`
- `session note distiller`
- `semantic continuity gate`

不冲突，反而是这些下一层能力的前置基础。
