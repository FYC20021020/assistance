# Phase 0 Golden Scenarios

> 更新日期：2026-07-27  
> 文档状态：Phase 0 验证基线  
> 原则：结构化决策严格断言，自然语言表达允许受控变化

## 1. 目的

Golden Scenarios 用来回答：

- 重构前后任务语义是否保持；
- 不同入口是否做出相同控制决策；
- 正确的状态和 Evidence 是否在渲染、流式传输或汇总中丢失；
- 哪些场景已经有自动测试，哪些仍是明确缺口。

## 2. 断言等级

### A：必须完全一致

- response/task mode；
- route/model tier；
- carryover/persona scope；
- Task Anchor 主题、目标、open loop、pending step；
- state delta 类型；
- Artifact ID、schema、payload hash、source refs；
- transcript/checkpoint/trace 引用；
- permission/guard 结果。

### B：语义一致

- Task Contract 必需章节；
- Context included/omitted 类型；
- Grounding 和 Memory 来源；
- 用户纠错后的修正方向。

### C：允许变化

- 具体措辞；
- Persona 表达；
- 句子数量；
- 非事实性的过渡语。

任何 C 级变化都不能修改 A/B 级事实。

## 3. 场景矩阵

| ID | 场景 | 关键断言 | 当前覆盖 | 当前状态 |
|---|---|---|---|---|
| GS-001 | HTTP `/chat` 基础闭环 | route、reply、transcript、session snapshot | `test_chat_flow.py`、`test_p3_routing_and_transcript.py` | `COVERED` |
| GS-002 | “然后呢/继续”续接未完成任务 | 复用 prior goal/open loop/answer depth | `test_step_b_task_anchor_followup_v1.py`、`test_topic_hygiene_soft_resume_v2.py` | `COVERED` |
| GS-003 | 显式新话题覆盖旧 Task Anchor | 不恢复 stale anchor，active topic 切换 | `test_topic_hygiene_v1.py`、`test_step3b_fresh_question_override.py` | `COVERED` |
| GS-004 | 用户纠错 | mode=correction/repair，旧误解不继续，style 收紧 | `test_phase21_context_guard.py`、`test_style_controller_v1.py` | `COVERED` |
| GS-005 | 社交短句不抢占任务 | social residue 与 task anchor 分轨 | `test_loop_guard_regression_v1.py`、`test_step1_repair_and_step3a_thread_protection.py` | `COVERED` |
| GS-006 | `enable_transcript=False` 仍演进任务状态 | Task Anchor/Topic/Notes 与 transcript 开关解耦 | 尚无测试；当前代码存在耦合 | `GAP` |
| GS-007 | HTTP、SSE、WS 控制决策一致 | 相同 state/input 得到相同 contract、route、state delta | 各入口分别有测试，缺少跨入口差分测试 | `PARTIAL` |
| GS-008 | 流式失败/取消回滚 | 新 session 不残留，已有 session 恢复 previous state | `test_chat_stream.py`、`test_chat_websocket.py` | `COVERED` |
| GS-009 | Voice → Text 共享 SessionState | 可靠语音输入后文本继续同一状态 | `test_voice_pipeline_v1.py`、`test_voice_chat_bridge.py` | `COVERED` |
| GS-010 | 低置信语音确认 | 不进入 LLM，确认状态可追踪，不污染 Persona | `test_audio_confirmation_rebalance.py`、`test_ws_audio_input_stage2.py` | `COVERED` |
| GS-011 | 结构化 Artifact 保真 | Renderer/主 Agent 不覆盖 payload/hash/source | Contract 已冻结，尚无 Artifact 实现 | `BLOCKED_BY_PHASE_1_6` |
| GS-012 | Context 编译可解释 | included/omitted、budget、hash 可对比 | 当前只有 context_assembled 计数 | `BLOCKED_BY_PHASE_2` |

## 4. Phase 0 必跑验证集

```bash
pytest -q \
  backend/tests/test_chat_flow.py \
  backend/tests/test_step_b_task_anchor_followup_v1.py \
  backend/tests/test_topic_hygiene_v1.py \
  backend/tests/test_step3b_fresh_question_override.py \
  backend/tests/test_phase21_context_guard.py \
  backend/tests/test_chat_stream.py \
  backend/tests/test_chat_websocket.py \
  backend/tests/test_voice_pipeline_v1.py \
  backend/tests/test_audio_confirmation_rebalance.py
```

Windows PowerShell 可以将文件列表写在同一命令行执行。

完整基线仍然是：

```bash
pytest -q
```

## 5. Phase 1 新增验证

TurnTrace 接入后必须增加：

1. `/chat` 成功、失败各产生一个 trace；
2. trace 关联 state_before、contract、route、guard、state_delta、state_after；
3. 敏感内容按现有 redaction policy 脱敏；
4. `artifact_refs` 字段稳定存在，允许第一版为空；
5. SSE 和 WS 使用与 HTTP 相同的 trace_id 语义；
6. GS-007 升级为跨入口差分测试；
7. GS-006 先形成失败证据，状态解耦留到 Unified Turn Lifecycle；
8. Trace 写入失败不得破坏原始对话响应，但必须产生可观测告警。

## 6. Phase 2 新增验证

Context Engine 接入后必须增加：

1. 相同输入和 state 可以比较 `context_hash`；
2. Task Anchor、Memory、Transcript、Persona 各自有 source ref；
3. 超预算裁剪进入 omitted blocks；
4. STRICT_PRIVATE 内容不会进入不允许的模型目标；
5. Persona block 不覆盖 TaskState、Evidence 或权限；
6. “然后呢”、新话题、显式回看、社交短句分别得到预期 ContextBundle。

## 7. 验收规则

- `COVERED`：已有自动测试验证关键 A/B 级断言；
- `PARTIAL`：入口各自有测试，但缺少统一差分或跨层验证；
- `GAP`：当前行为或测试不满足目标，需要明确进入后续阶段；
- `BLOCKED_BY_PHASE_N`：契约已冻结，但依赖能力尚未实现；
- Phase 0 不通过修改 Golden 期望来掩盖回归；
- 发现当前缺口时先记录事实，不在工程治理阶段进行无边界重写。

## 8. 最近验证记录

```text
Date: 2026-07-27
Python: 3.11.15
Golden selection: 26 passed
Full suite: 180 passed
External model required: no
```

本次在受限 Windows 环境中使用工作区内显式 `--basetemp`。第一次运行的 8 个 setup error 来自系统临时目录拒绝访问，不是测试逻辑失败；更换为工作区 basetemp 后全部通过。
