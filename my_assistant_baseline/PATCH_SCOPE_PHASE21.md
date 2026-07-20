# Phase 2.1 Patch Scope

## 定位
这是插在第二阶段（Voice Pipeline v1）之后的小修阶段，目标不是继续加新能力，而是把“上下文稳定性”和“污染隔离”往前拉一截。

## 本包重点
1. 新增 `reply_clarification` 与 `user_correction` 两类高优先级 mode。
2. 在 `SessionState.dialogue_state` 中补 `correction_ledger` 与 `last_turn_summary`。
3. clarification / correction 场景优先使用更事实化的 recent transcript 上下文，而不是继续沿用偏人格化的会话延续。
4. medium 置信但文本异常的 ASR 结果也会进入确认链。
5. 修正“metadata 写了 needs_confirmation=false 就被直接放行”的低置信规则漏洞。

## 本包不解决的内容
1. queued / overlap 的 turn-token 级硬隔离还没有做完。
2. explain/debug 场景的 grounding 仍建议继续加更硬的事实源绑定。
3. 不包含 ToolBus、Resident Runtime、browser/system control 的任何新能力。

## 适用前提
- 已应用第一阶段补丁（Control Plane v1）
- 已应用第二阶段补丁（Voice Pipeline v1）
