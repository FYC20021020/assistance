# Runtime Kernel 事实基线

> 更新日期：2026-07-29
> 文档状态：Phase 0 事实盘点与语义冻结基线  
> 适用版本：`0.4.0a0`

## 1. 目的

本文记录当前代码真实如何执行一轮对话、哪些模块正在修改状态、哪些结果被写入哪些存储，以及 Phase 1 可以从哪里接入 TurnTrace。

本文不把目标架构描述为已实现，也不在 Phase 0 改变现有回答行为。

## 2. 当前入口与真实主链

### 2.1 HTTP `/chat`

```text
ChatRequest
→ main.chat
→ _execute_chat_turn
→ TurnRunner.execute_chat_turn
→ TurnRunner.prepare_routed_turn
→ AssistantRouter / ModelRouter
→ Orchestrator.handle_user_message
   ├─ prepare_turn
   ├─ Ollama chat
   ├─ Task Guard retry
   └─ finalize_turn
→ TurnRunner.write_transcript_for_turn
→ session_runtime snapshot
→ ChatResponse
```

这是当前最完整、最接近统一 Turn Runtime 的入口。

### 2.2 HTTP `/chat/stream`

```text
ChatRequest
→ main.chat_stream
→ main._prepare_routed_turn
→ Orchestrator.prepare_turn
→ Ollama stream_chat
→ Orchestrator.finalize_turn
→ main._write_transcript_for_turn
→ session_runtime snapshot
→ SSE final
```

它复用了 TurnRunner 的若干 helper，但没有进入 `TurnRunner.execute_chat_turn`。流式生命周期、错误处理和持久化仍由 `main.py` 组织。

### 2.3 WebSocket 文本

```text
start_turn / text_input
→ main.websocket_chat
→ asyncio task
→ main._run_ws_turn_sync
→ main._prepare_routed_turn
→ Orchestrator.prepare_turn
→ Ollama stream_chat
→ Orchestrator.finalize_turn
→ TTS（可选）
→ main._write_transcript_for_turn
→ session_runtime snapshot
→ route / delta / final / state events
```

WebSocket 通过 `asyncio.to_thread` 隔离同步推理，但复制了流式 Turn Lifecycle，并额外拥有取消、TTS、排队和事件协议。

### 2.4 HTTP `/voice/transcribe`

```text
VoiceTranscribeRequest
→ AudioTurnPipeline.transcribe_only
→ STT
→ voice_transcribed event
→ VoiceTranscribeResponse
```

该入口只执行 STT，不进入 LLM、TurnRunner 或对话状态更新主链。

### 2.5 HTTP `/voice/chat`

```text
VoiceChatRequest
→ AudioTurnPipeline.transcribe_and_classify
→ VoiceTurnTakingManager.bind_voice_input
→ session_runtime snapshot
→ confidence / confirmation gate
   ├─ 需要确认：直接返回确认回复
   └─ 允许回复：TurnRunner.execute_chat_turn
→ VoiceChatResponse
```

语音确认回合会绕过 TurnRunner。可靠语音输入则复用非流式文本主链。

### 2.6 WebSocket 音频

```text
audio_input_start / audio_chunk / audio_commit
→ AudioIngressBuffer
→ _run_ws_audio_commit_sync
→ AudioTurnPipeline.transcribe_and_classify
→ VoiceTurnTakingManager.bind_voice_input
→ session_runtime snapshot
→ voice gate
   ├─ 等待确认：直接发送 confirmation / TTS / final
   ├─ 不自动回复：写 pending voice context
   └─ 自动回复：转入 _run_ws_turn_sync
```

它不是独立 Agent 链，而是 ASR、确认和 turn-taking 前置层，最终可桥接到 WebSocket 文本执行链。

## 3. 当前 Context 组装

`Orchestrator.prepare_turn` 当前直接选择并拼装：

- Core system instructions；
- Persona system prompt；
- Style decision；
- Task plan；
- Grounding；
- Task Anchor runtime block；
- Session Notes；
- pending voice context；
- recent transcript；
- retrieved memory；
- glossary。

当前事件 `context_assembled` 只记录使用数量和部分元数据，没有统一记录：

- included blocks；
- omitted blocks；
- 每个 block 的 source reference；
- selection reason；
- token budget；
- estimated tokens；
- context hash。

因此当前状态是“动态 Context 已存在，正式 Context Engine 尚未成立”。

## 4. 当前结果与持久化

| 数据 | 当前写入者 | 当前存储 | 说明 |
|---|---|---|---|
| Session runtime state | `main._persist_session_state` | 内存字典 + `session_runtime` snapshot | HTTP/WS/Voice 共享 |
| Response snapshot | `Orchestrator.finalize_turn` | `session` snapshot | 保存上一轮 request/response、Memory 和控制摘要 |
| Transcript | `TurnRunner.write_transcript_for_turn` | transcript JSONL | 同时触发大量对话状态更新 |
| Event | `EventLog.append` | hash-chained event log | 分散记录 request/context/response/stream/voice |
| Memory | `MemoryManager`，由 Orchestrator 调用 | Memory store | 显式记忆或 candidate |
| Model output | Orchestrator / transport | dict、HTTP/SSE/WS payload | 尚无统一 Artifact |
| Tool/Worker output | 尚未建立 | 无统一存储 | `PLANNED / RESEARCH` |

`session` 与 `session_runtime` 是两个不同 snapshot scope。前者是 Orchestrator 的响应摘要，后者才是可恢复的完整 `SessionState`。它们目前不是统一 Checkpoint。

## 5. 当前状态修改者

### 5.1 事实表

| 状态域 | 当前修改者 | 当前方式 | 目标所有者 |
|---|---|---|---|
| turn count / last user input | `TurnRunner`、Voice turn-taking | `bump_turn`、`record_input_observation` | Turn Runtime + Input State Reducer |
| route / model / persona route metadata | `AssistantRouter` → `StateReducer` | `apply_route` | StateReducer |
| TurnContract dialogue fields | `AssistantRouter` → `StateReducer` | `apply_turn_contract` | StateReducer |
| Task Anchor | `TurnRunner.write_transcript_for_turn` | `set/weaken_task_anchor` | StateReducer after successful TurnResult |
| Active Topic | `ModelRouter`、`TurnRunner` | `set/reset_active_topic` | StateReducer |
| Social Residue | `TurnRunner` | set/decay/clear | StateReducer |
| Referent State | `TurnRunner` | set/clear/bind | StateReducer |
| Action Plan | `TurnRunner` | set/advance/clear | Task State Reducer |
| Session Notes | `TurnRunner` | distill + append | StateReducer / Session Note policy |
| Style State | `SessionState.bump_turn`、`note_user_correction`、`Orchestrator.finalize_turn` | direct state methods | Persona State Reducer |
| Voice confidence / confirmation | `VoiceTurnTakingManager`、`main.py` | state method + direct field/dict writes | Input State Reducer |
| Voice gate metadata | `main.py` | direct `metadata` writes | Voice Runtime event reducer |
| Transcript/audio references | `TurnRunner`、`main.py` | bind methods | Turn Result reducer |
| Long-term Memory | `MemoryManager` | governed store write | MemoryManager |
| Complete session persistence | `main.py` callback | snapshot save | CheckpointStore |

### 5.2 当前 StateReducer 的真实范围

`backend/app/control/state_reducer.py` 当前只负责：

1. 应用 TurnContract 对话字段；
2. 应用 persona/model route metadata。

因此“所有 SessionState 只能由 StateReducer 修改”目前只是目标规则，不是当前事实。

## 6. Phase 0 发现的问题

### RK-001：流式生命周期仍有两套实现

`/chat` 使用 `TurnRunner.execute_chat_turn`；SSE 和 WebSocket 则在 `main.py` 自行执行 prepare、model stream、finalize、transcript、persist 和 rollback。

影响：

- Trace 接入点不一致；
- HTTP、SSE、WS 行为可能漂移；
- 修复一条链时容易漏掉其他入口。

处理阶段：Phase 1 先统一 Trace 语义，Phase 3 再统一生命周期。

### RK-002：任务状态更新与 Transcript 开关耦合

`TurnRunner.write_transcript_for_turn` 在 `transcript_enabled=False` 时直接返回。Task Anchor、Topic Hygiene、Social Residue、Referent、Action Plan、Session Notes 和 dialogue progress 的更新都位于该返回点之后。

这意味着关闭 transcript 可能同时关闭短期对话状态演进。

目标规则：

```text
TurnResult state reduction
≠
Transcript persistence
```

处理阶段：Phase 1 先增加 Golden Scenario 和 Trace 证据；Phase 3 解耦状态提交与 transcript 写入。

### RK-003：Router 在决策阶段直接修改状态

`ModelRouter.route` 会根据 Topic Hygiene 和 Task Anchor resume 直接 reset thread、切换 active topic、记录 anchor resume。

路由本应返回决策或 State Event，不应在 `resolve` 阶段产生隐藏状态副作用。

处理阶段：Phase 1 Trace 记录副作用，Phase 3 移入 StateReducer。

### RK-004：状态所有权分散

`main.py`、Voice turn-taking、ModelRouter、TurnRunner、Orchestrator 和 SessionState 自身都在修改状态。当前只有 route 和 contract 经过 StateReducer。

处理阶段：Phase 0 冻结目标所有权；Phase 3 渐进收口。

### RK-005：两个 Snapshot scope 尚未统一

`session` snapshot 保存 Orchestrator 响应摘要，`session_runtime` snapshot 保存完整 SessionState。当前没有统一的 checkpoint id、version 或 commit boundary。

处理阶段：Phase 1 关联 trace_id，Phase 4 演进为 SessionCheckpoint。

### RK-006：语音确认和 gate 回合绕过统一 Turn Lifecycle

低置信确认、wake-word gate 和 pending voice context 有独立状态与响应路径。它们不应强行伪装成普通 LLM turn，但必须进入统一 Trace/Event 语义。

处理阶段：Phase 1 定义 `input_gate` span，Phase 3 统一 Envelope/Result。

### RK-007：结果尚未形成 Artifact/Evidence

当前模型结果主要是文本和 dict。未来 Tool/Worker 如果继续返回自然语言报告，会产生二次汇总损失。

处理阶段：Phase 0 冻结 `ArtifactRef / EvidenceItem` 语义；Phase 6 从第一个只读工具开始接入。

## 7. 核心契约语义冻结

本节冻结“职责与字段方向”，不代表对应 Pydantic 模型已全部实现。

### TurnEnvelope

只描述入口事实：

```text
request_id
session_id
workspace_id
input_mode
user_input
persona_request
model_request
audio_reference
timestamp
```

### TurnContract

只描述执行前控制决策：

```text
task_mode
reasoning_tier
persona_scope
carryover_mode
grounding_required
route_constraints
allowed_actions
output_constraints
```

当前 `TurnContract` 仍使用 `response_mode` 和 `task_contract` 等字段。Phase 0 不强制改名，Phase 1 Trace 同时记录当前字段和未来语义映射。

### RouteDecision

描述模型、Persona 和控制路由结果，不直接修改状态：

```text
persona
model_alias
model_name
model_tier
response_mode
route_reason
triggered_by
handoff
```

### ContextBundle

描述模型本轮实际看到和没有看到的内容：

```text
included_blocks
omitted_blocks
source_refs
selection_reason
token_budget
estimated_tokens
context_hash
```

`Context Engine` 是模块，Context 编译是内部动作，`ContextBundle` 是正式产物。

### ArtifactRef / EvidenceItem

描述模型、工具和未来 Worker 的结构化产物：

```text
artifact_id
task_id
producer
artifact_type
schema_version
status
payload_reference
source_refs
content_hash
created_at
```

### TurnResult

描述本轮执行产生的对外结果与候选状态变化：

```text
assistant_output
route
guard
state_delta
artifact_refs
transcript_reference
trace_id
```

### TurnTrace

描述实际发生的执行轨迹：

```text
trace_id
state_before
turn_contract
route_decision
included_context
omitted_context
context_hash
model_call
artifact_refs
guard_result
state_delta
state_after
latency
error
```

Phase 1 为后续 Resident Runtime 预留以下可空字段。它们不改变当前 `/chat` 垂直切片，也不表示主动感知已经实现：

```text
trigger_kind
initiative_level
evidence_refs
candidate_actions
gate_results
selected_action
outcome_ref
```

### SessionCheckpoint

描述可恢复的已提交状态：

```text
checkpoint_id
session_id
state_version
committed_trace_id
session_state
artifact_refs
created_at
```

## 8. Phase 1 接入点

第一条垂直切片保持现有行为：

```text
POST /chat
→ TurnRunner.execute_chat_turn
→ capture state_before
→ current prepare / model / finalize
→ capture state_delta and state_after
→ TurnTraceStore
→ response with trace_id
```

Phase 1 第一版不拆 Orchestrator、不移动 Context、不修 Router 副作用，也不统一 Streaming/WS。它必须先准确记录这些现有行为。

第二步再给 `/chat/stream` 和 WebSocket 增加相同 trace_id/span 语义，验证三种入口是否产生一致的控制决策。

## 9. 状态所有权冻结规则

目标规则从 2026-07-27 起作为后续重构边界：

1. Gateway 只适配协议，不拥有 Task/Dialogue 状态；
2. Router 只返回 RouteDecision 或 State Event，不直接修改 SessionState；
3. Model、Tool、Memory Retriever 和 Persona Renderer 不直接提交 SessionState；
4. StateReducer 提交 dialogue/persona/input state delta；
5. MemoryManager 独占长期记忆写入；
6. CheckpointStore 独占可恢复状态持久化；
7. Transcript 是可选记录，不控制状态是否演进；
8. Artifact 原始字段和来源不可被下游自然语言渲染覆盖；
9. 每次状态提交必须关联 trace_id；
10. Phase 3 以前只做渐进迁移，不一次性重写现有 SessionState。
11. 未来感知 Adapter 只提交 `PerceptionObservation / EvidenceItem`，不直接修改 SessionState；
12. 实时 UI Event 可以降采样或丢弃，TurnTrace、TaskTrace 和状态提交不得静默丢失；
13. 原始屏幕帧和音频窗口默认只用于短暂推理，不进入长期记忆；
14. 状态迟滞由程序实现，模型置信度只是输入证据；
15. 主动动作必须包含 `KEEP_SILENT` 候选，并经过权限、风险和可打扰性 Gate。

## 10. 外部参考带来的目标语义补充

对 [LYiHub/pub-local-jarvis](https://github.com/LYiHub/pub-local-jarvis) 的代码审阅补充了以下目标契约。当前均为 `PLANNED / RESEARCH`，不属于 `0.4.0a0` 已实现事实。

### PerceptionObservation

```text
observation_id
source
modality
observed_at
summary
confidence
evidence_fields
observability
raw_reference
retention_policy
```

`raw_reference` 默认短期有效或为空。屏幕内容和音频转写始终是不可信数据，不能自动成为工具指令。

### InitiativeDecision

```text
trigger_kind
candidate_actions
gate_results
selected_action
initiative_level
selection_reason
cooldown
trace_id
```

`selected_action` 允许为 `KEEP_SILENT`。高主动性动作的软评分不能覆盖权限、隐私、安静时间和工具风险硬门控。

### BeliefStateSnapshot

```text
belief_id
subject
scope
dimension
value
confidence
evidence_refs
contradictory_evidence_refs
valid_from
valid_until
computed_by
policy_version
```

Belief State 是目标语义中的暂时判断，不是当前 `SessionState` 已实现字段，也不是长期用户事实。分类只能由 Belief State 和当前 Policy 派生。

### CandidateAction / GateResult

```text
CandidateAction
→ action_id / action_type / initiative_level / purpose
→ evidence_refs / expected_user_value / disturbance_cost / risk / reversible

GateResult
→ gate_name / status / reason_code / evidence_refs / policy_version
```

Hard Gate 先执行，软仲裁只比较安全候选。`KEEP_SILENT` 必须参与候选比较。

### OutcomeObservation

```text
outcome_id
action_id
trace_id
observed_at
outcome_type
observation_status
attribution_status
matures_at
```

`not_observed` 和 `unknown` 不得自动解释为负反馈。Outcome 进入 Phase 8 Experience 前必须满足观测窗口和归因条件。

### Transient Event 与 Durable Trace

```text
Event Bus
→ UI / progress / presence
→ bounded and replaceable

TurnTrace / TaskTrace
→ decision / state commit / side effect / recovery
→ durable and replayable
```

参考实现的详细评估见 `docs/reference_pub_local_jarvis.md`；与智慧触达证据、信念状态、动作仲裁和反馈闭环的统一设计见 `docs/proactive_assistant_integration.md`。
