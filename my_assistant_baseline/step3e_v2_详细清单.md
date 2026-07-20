# 3E v2 详细清单

## 目标
本轮只收三条主线：
1. 情绪/关系线程里的最小回应承接（affective ack continuity）
2. 连续“下一步 / 再然后 / 具体测什么 / 先测哪个”的步骤推进（action progression state）
3. 前台文本表面的继续去模板化与术语粘连修正（response surface naturalization）

## 这次改动的核心判断
- 不是把 “嗯 / 对的 / 好的” 一刀切成零语义。
- 在任务线程里，这些短句大多数只应保持线程，不应误触发新的社交判断。
- 在情绪线程里，这些短句应当接着上一轮助手已经建立的情绪状态继续说，而不是重开一轮“你是不是怎么了”的判断。
- 连续“下一步”不能每次都重吐一份总括计划，而要沿显式步骤栈推进。

## 文件级修改
### 1. backend/app/control/context_binding.py
- 扩展 weak action follow-up 词表：
  - 具体测什么
  - 先测哪个
  - 再然后呢
  - 下一步呢
  - 接下来呢

### 2. backend/app/control/turn_classifier.py
- 新增 response_mode：
  - affective_ack
  - ack_continuation
- affective_ack：用于情绪/关系线程里的最小回应承接
- ack_continuation：用于任务线程里的轻确认，不重开新话题

### 3. backend/app/models/router.py
- 新增 affective_ack_resume 分支：
  - 当短确认出现在近期活跃的情绪线程里，不再走 social_rebalance
- 新增 ack_continuation 分支：
  - 当短确认出现在近期活跃的技术线程里，不再误判成新的社交输入
- fresh_question_override 会合并 action_plan_state 的当前 step / next step
- _should_task_ack_continue 不再只看 task_anchor，也会回看 metadata/dialogue_state 中的结构化 task-only 模式

### 4. backend/app/core/session_state.py
- 新增 action_plan_state：
  - steps
  - cursor
  - kind
  - updated_turn
- 新增方法：
  - set_action_plan
  - advance_action_plan
  - clear_action_plan
  - current_action_step
  - next_action_step
- 扩展 social_residue：
  - thread_mode
  - bid_active
  - affective_need
  - last_assistant_act
  - updated_turn

### 5. backend/app/runtime/turn_runner.py
- social_ack / phatic_short_reply / affective_ack 的写回逻辑分流：
  - affective_ack 或检测到情绪 bid 时，保留 affective social_residue
  - 普通 phatic/social ack 不再默认留下新的 social residue
- 新增 _update_action_progression：
  - 怎么测试 -> 测试目标
  - 具体测什么 -> 具体测试项
  - 先测哪个 -> 测试优先级
  - 那下一步呢 / 接下来呢 / 再然后呢 -> 推进 action cursor
- _infer_next_step 现在会优先读取 action_plan_state
- affective_ack / ack_continuation 不写 session note

### 6. backend/app/memory/session_notes.py
- distill_session_note 过滤：
  - affective_ack
  - ack_continuation
- 避免把最小确认/承接回合写进高信号摘要层

### 7. backend/app/control/response_renderer.py
- 继续压平默认动作卡片腔：
  - 当前目标
  - 下一步建议
  - 最小改动
  - 测试验证
- 清理技术回答里错误带入的社交开头：
  - 怎么突然这么简短
  - 怎么了是不是……
  - 不过既然你这么说……
  - 那我先确认一下……
- 规范常见粘连术语：
  - short-term state
  - long-term state
  - task anchor
  - session note
  - session compaction

### 8. backend/app/core/orchestrator.py
- 将 affective_ack 纳入 social mode
- 为 affective_ack 单独加系统提示：
  - 短回应默认接在上一轮情绪表达之后
  - 禁止重新判断“用户是不是有事”

## 这次没有彻底收的部分
- 前端/总线层的 delta 与 final 聚合一致性只做了术语/表面清洗，没有重写 WebSocket/SSE 的 chunk merger。
- 如果后续仍存在“显示少词 / 粘词 / final 与 delta 不一致”，下一步应该单独开一个 stream/final consistency patch。

## 本轮新增/调整测试
- 情绪线程中的最小回应承接
- 任务线程中的 ack_continuation
- 连续“下一步”推动 action_plan_state
- action surface 去模板化与术语粘连修正

## 建议的下一轮人工验证重点
1. 情绪线程：
   - 助手先轻微生气/撒娇
   - 用户只回“嗯”
   - 看是否继续承接，而不是重开社交误判
2. 任务线程：
   - 如果下一步补代码先动哪块
   - 那下一步呢
   - 再然后呢
   - 看是否沿步骤栈推进
3. 测试线程：
   - 怎么测试
   - 具体测什么
   - 先测哪个
   - 看是否进入测试子线程，而不是掉 companion fallback
