# 项目唯一总路线

> 更新日期：2026-07-29
> 文档角色：项目唯一阶段路线与优先级基线
> 当前阶段：Phase 0 已完成 — 准备进入 Phase 1 TurnTrace v1

## 1. 项目定位

本项目的正式目标是：

> 构建一个本地优先、长期常驻、面向单用户、可解释、可恢复、可逐步扩展的 Personal Agent Runtime。

当前代码不是空白项目，也不是完整的 Resident Agent Runtime。它已经形成了一个较厚的 Personal Assistant Core，包含：

- FastAPI、HTTP、WebSocket 和语音入口；
- Turn 分类、Continuation、Topic Hygiene、Grounding 和 Reply Guard；
- SessionState、Task Anchor、Session Notes、Topic Registry；
- Persona 与 Reasoning Tier 解耦；
- 4B/8B 本地模型路由；
- Memory、Transcript、Event Log 和 Snapshot；
- Voice Pipeline 第一版；
- TurnContract、TurnRunner 和 StateReducer 第一版。

当前真正的工程任务不是继续堆功能，而是把已有能力收束成一个：

```text
可说明
可观测
可测试
可替换模型
可恢复任务
可受控调用工具
```

的 Runtime Kernel。

## 2. 状态标签

所有后续 README、架构文档和 Roadmap 统一使用以下状态：

| 标签 | 含义 |
|---|---|
| `IMPLEMENTED` | 已进入主链并有测试或运行证据 |
| `EXPERIMENTAL` | 已有实现，但接口、行为或稳定性尚未冻结 |
| `PLANNED` | 已确定边界和依赖，尚未实现 |
| `RESEARCH` | 仅作为候选方向研究，尚未进入承诺路线 |
| `DEPRECATED` | 不再继续扩展，等待迁移或归档 |

规划完成不等于工程完成。任何能力只有进入主链、具备测试并通过阶段验收后，才能标记为 `IMPLEMENTED`。

## 3. 当前能力基线

| 能力 | 当前状态 | 判断 |
|---|---|---|
| Interaction Gateway | `IMPLEMENTED` | HTTP、WS、语音入口已存在，但 `main.py` 仍过重 |
| Control Plane | `IMPLEMENTED` | 能力较多，规则复杂度已经需要 Trace 治理 |
| Session / Task Anchor | `IMPLEMENTED` | 已进入主链，仍需收束状态所有权 |
| TurnContract | `EXPERIMENTAL` | 已存在，当前主要表达回复和路由控制 |
| TurnRunner | `EXPERIMENTAL` | 已进入主链，但仍混有较多控制和状态启发式 |
| Memory Governance | `IMPLEMENTED` | 已有分类、写入、检索、清理和压缩 |
| Transcript / Event / Snapshot | `IMPLEMENTED` | 已有存储基础，但尚未形成统一 TurnTrace |
| Artifact / Evidence Contract | `PLANNED` | 当前结果仍分散在文本和模块私有返回值中 |
| Context Engine | `PLANNED` | Context 来源很多，仍分散在 Orchestrator 中组装 |
| TurnTrace | `PLANNED` | 缺少统一的一轮执行黑匣子 |
| Voice Pipeline | `EXPERIMENTAL` | 路径和测试已存在，统一生命周期与资源调度未完成 |
| Obsidian Knowledge Adapter | `PLANNED` | Canonical Vault 已确认，代码尚未接入 |
| SQLite Runtime Store | `PLANNED` | 当前仍以 JSONL/JSON 保存运行数据 |
| Neo4j Graph Index | `RESEARCH` | 仅作为可重建关系索引候选 |
| Resident Runtime | `PLANNED` | 尚未形成 durable task lifecycle |
| Model Runtime / Compute Scheduler | `PLANNED` | 尚未统一治理 LLM、ASR、TTS 和 GPU 竞争 |
| ToolBus | `PLANNED` | 尚未形成统一工具契约、风险和审批体系 |
| Experience / Skill Promotion | `RESEARCH` | 只能在 Trace 和 Eval 基础建立后进入工程阶段 |
| LoRA / Model Adaptation | `RESEARCH` | 可选编译产物，不属于 Runtime 核心依赖 |
| Worker Runtime / Multi-Agent / GenUI / Avatar | `RESEARCH` | 先确定性 fan-out/fan-in，后评估自主协作 |

当前测试基线：

```text
180 tests passed
```

正式 Phase 0 需要把测试命令、环境和结果记录为可重复基线。

## 4. 总体架构原则

### 4.1 架构边界先行，实现渐进

采用：

```text
薄框架
  +
真实垂直切片
  +
渐进替换旧实现
```

不一次性重写整个项目，也不继续在 `main.py` 中无限追加补丁。

### 4.2 长期资产必须模型无关

长期资产包括：

- State；
- Memory；
- Skills；
- Tools；
- Task Trajectory；
- User Corrections；
- Preference Data；
- Eval Dataset；
- Training Recipe。

模型和 LoRA 都可以更换。LoRA 只视为数据在某一代 Base Model 上的可选编译产物。

### 4.3 依赖方向固定

目标依赖方向：

```text
Gateway
   ↓
Runtime
   ↓
Domain / Control
   ↓
Ports
   ↑
Adapters
```

约束：

- Gateway 不拥有任务状态；
- Persona 不选择模型、不修改事实；
- Model Adapter 不决定任务模式；
- Memory 不直接修改 Persona 或 SessionState；
- 工具不得绕过 Runtime 直接修改任务状态；
- 状态变化必须有明确所有者和 Trace。

### 4.4 Trace 先于复杂重构

在重构 Context、Runtime、工具和状态之前，先记录当前行为。否则无法判断重构前后发生了什么变化。

### 4.5 LLM 负责不确定性，程序负责确定性

统一边界：

```text
LLM
→ 理解、分类、假设、推理、解释、表达

Program
→ ID、Schema、权限、状态、校验、去重、排序、重试、汇合
```

模型、工具和未来 Worker 优先产出结构化 Artifact/Evidence。下游 LLM 可以引用和解释，但不能通过自然语言重写覆盖原始证据。

### 4.6 Prompt 是动态编译结果

不建设不断追加规则的巨型单体 Prompt。Context Engine 按轮编译：

```text
Core Policy
+ TurnContract / TaskState
+ Selected Transcript / Memory
+ Relevant Skill / Tool
+ Persona
+ Privacy / Output Contract
→ ContextBundle
```

必须同时记录 included blocks、omitted blocks、token budget、source refs 和 context hash。

### 4.7 运行状态、长期知识和关系索引分离

统一边界：

```text
Runtime Store
→ Session / Task / Trace / Checkpoint / Candidate

Obsidian Vault
→ 项目文档 / 人格设定 / 小说正史 / 知识 / 技能 / 自我模型

Optional Graph Index
→ 可重建的实体与关系查询
```

Assistant 与 Vault 保持物理分离，通过 `KnowledgePort` 连接。不得把 Vault 复制进代码仓库，也不得让 Neo4j 或向量索引成为唯一事实源。

### 4.8 感知是证据源，不是状态所有者

未来屏幕、系统音频、麦克风、窗口和设备传感器只提交结构化观察：

```text
Raw Observation
→ PerceptionObservation
→ Evidence Validation
→ Temporal Stabilization
→ State Event Candidate
→ Reducer
```

模型单次分类不得直接修改 Session、Task、长期记忆或工具权限。噪声状态采用进入/退出双阈值、连续样本和冷却；明确拒绝、暂停感知和权限撤回执行硬门控，不等待迟滞。

### 4.9 实时事件与持久 Trace 分离

实时 Event Bus 可以服务 UI、进度和桌宠，允许有界队列和背压；TurnTrace、TaskTrace、状态提交和工具副作用不得因慢消费者静默丢失。

```text
Transient Event
≠
Durable Execution Fact
```

### 4.10 主动性默认允许保持静默

Resident Runtime 的候选动作必须包含 `KEEP_SILENT`。检测到变化不等于必须提醒；主动程度越高，对权限、证据、用户价值、时机和可撤销性的要求越高。

### 4.11 分类是派生视图，不是长期事实

未来用户偏好、当前场景、专注程度和可打扰性使用以下顺序表达：

```text
Authority Fact
→ Evidence Ledger
→ Belief State
→ Derived Classification
```

Evidence 必须记录来源、权威性、置信度、观测状态、新鲜度和保留策略。Belief State 必须记录作用范围、证据引用、冲突证据和有效期。运营式或体验式标签只能作为 Policy 版本下的当前视图，不直接进入长期记忆或 Obsidian Canonical Vault。

## 5. 唯一阶段路线

```text
Phase 0  工程治理与边界冻结
   ↓
Phase 1  TurnTrace v1
   ↓
Phase 2  Context Engine v1
   ↓
Phase 3  Unified Turn Lifecycle
   ↓
Phase 4  Resident Runtime v1
   ↓
Phase 5  Model Runtime / Compute Scheduler
   ↓
Phase 6  ToolBus v1
   ↓
Phase 7  Voice Runtime v2
   ↓
Phase 8  Experience → Policy → Skill
   ↓
Phase 9  Endpoint / GenUI / Worker Runtime / Multi-Agent / Optional LoRA
```

每个阶段必须通过验收门槛后才能进入下一阶段。阶段之间允许预研，不允许跳过依赖直接把预研能力写成已实现。

## 6. Phase 0：工程治理与 Runtime Kernel 边界冻结

### 目标

建立一个可信、可重复、可继续演进的工程基线。

### 主要工作

- 确认唯一源码根目录和正式 Git 仓库；
- 统一版本语义；
- 冻结当前测试基线；
- 更新 README、当前架构、状态矩阵和 Changelog；
- 归档 ZIP、patch、diff 和阶段性说明；
- 盘点 TurnContract、TurnRunner、SessionState、Orchestrator 的真实职责；
- 定义状态所有权和依赖方向；
- 冻结下一阶段所需的核心数据契约。

### 核心契约

Phase 0 只定义或校准，不大规模迁移实现：

```text
TurnEnvelope
TurnContract v2
RouteDecision
ContextBundle
ArtifactRef / EvidenceItem
TurnResult
TurnTrace
SessionCheckpoint
```

### 完成标志

- 项目存在唯一事实源；
- README 与代码状态一致；
- 版本号、Tag 和 Changelog 语义一致；
- 当前架构和目标架构明确分开；
- 180 个测试可通过统一命令重复执行；
- 现有 Runtime Kernel 职责图完成；
- Phase 1 的 TurnTrace Schema 和接入点已冻结。

详细执行见 `docs/phase0_plan.md`。

当前主链、状态所有权和契约语义见 `docs/runtime_kernel_baseline.md`；回归基准见 `docs/golden_scenarios.md`。

## 7. Phase 1：TurnTrace v1

### 目标

给现有一轮执行链安装统一“黑匣子”，先观测，不改变回答策略。

### 最小记录内容

```text
trace_id
session_id
input_mode
user_input metadata
state_before
turn_contract
route_decision
route_reason
selected_context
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

为后续主动任务预留以下可空字段，Phase 1 不启用主动感知或改变回答策略：

```text
trigger_kind
initiative_level
evidence_refs
candidate_actions
gate_results
selected_action
outcome_ref
```

### 第一条垂直切片

```text
POST /chat
→ existing TurnRunner
→ existing Orchestrator
→ existing StateReducer
→ TurnTraceStore
→ response
```

### 完成标志

- `/chat` 每轮产生 trace_id；
- 任意错误回合可以回放关键决策；
- Trace 默认执行隐私脱敏；
- ArtifactRef、Evidence 来源和状态增量可以关联到同一 trace_id；
- 不改变当前 180 个测试的既有行为；
- 增加 Trace 的单元测试和端到端测试。

## 8. Phase 2：Context Engine v1

### 目标

把散落在 Orchestrator 中的上下文选择统一为可解释的 `ContextBundle`。

### ContextBundle 最小组成

```text
core_policy
turn_contract
task_state
selected_transcript
selected_memory
selected_skill
allowed_tools
grounding
persona_context
privacy_constraints
output_contract
included_blocks
omitted_blocks
source_refs
selection_reason
token_budget
estimated_tokens
context_hash
```

每个 Context Item 还应能表达：

```text
authority
confidence
freshness / valid_until
observation_status
fact_or_hypothesis
```

### 原则

- 先抽取现有行为，再优化策略；
- 记录选择了什么，也记录排除了什么；
- Memory 与 Context 分离；
- Persona Context 不得覆盖事实、任务和风险策略；
- Social Residue 不得抢占活动任务。

### 完成标志

- Orchestrator 不再直接散落选择全部 Context 来源；
- 每个 Context Item 有来源、优先级和选择理由；
- Trace 可以展示 ContextBundle 摘要；
- 相同输入和状态可以比较 context hash 与选择差异；
- 超预算时的裁剪结果可以从 omitted blocks 解释；
- “然后呢”、新话题切换、显式回看和社交短句均有回归测试。

### Obsidian 只读实验

Context Engine 完成上述验收后，允许增加一个隔离的只读垂直切片：

```text
explicit knowledge need
→ KnowledgePort
→ ObsidianAdapter
→ metadata / authority filter
→ selected excerpts
→ ContextBundle
→ TurnTrace
```

该实验不改变 Phase 2 的退出门槛，不允许整库注入、自动写入或双向实时同步。

## 9. Phase 3：Unified Turn Lifecycle

### 目标

让 HTTP、WebSocket 文本和语音输入进入同一个 Turn Runtime。

### 目标链路

```text
HTTP / WS / Voice
       ↓
TurnEnvelope
       ↓
TurnRunner
       ↓
TurnContract
       ↓
ContextBundle
       ↓
Model / Guard / State
       ↓
TurnResult
       ↓
HTTP JSON / WS Events / TTS
```

入口之间只保留协议与输出适配差异，不复制路由、上下文、Persona 和状态逻辑。

### 完成标志

- HTTP 和 WS 使用同一任务决策；
- Voice 只负责 ASR、确认、TurnEnvelope 和 TTS；
- 取消、错误和回滚语义一致；
- `main.py` 明显缩小为 Gateway 组合层。

## 10. Phase 4：Resident Runtime v1

### 目标

从 request-response Assistant Core 进入持续任务生命周期。

### 最小能力

```text
Task Registry
Task State
Checkpoint
Pause
Resume
Cancel
Retry
Interrupt
```

持久化要求：

- 当前 JSONL/JSON 存储可以继续作为迁移输入；
- Session、Task、TurnTrace 和 Checkpoint 逐步迁移到 SQLite；
- SQLite 是单机 durable runtime store，不引入 PostgreSQL、Redis 或消息队列；
- Obsidian 不保存当前 Session、Task 或 Checkpoint。

第二步再加入：

```text
CONTINUE
REFINE
CORRECT
BRANCH
SWITCH
CANCEL
```

以及 Minimal-Diff Replanning。

在 durable task lifecycle 稳定后，再增加主动性控制：

```text
PerceptionObservation
Evidence Validation
Evidence Ledger
Temporal Stabilizer
BeliefStateSnapshot
CandidateAction
InitiativePolicy
KEEP_SILENT
Quiet Hours / Interruptibility
Cooldown / Duplicate Window
```

第一版只允许本地、低风险、可撤销的被动建议或提醒；语音打断、外部通知和工具副作用必须经过更高等级 Gate。

### 完成标志

- 任务可以跨请求存在；
- 进程重启后可从 Checkpoint 恢复；
- 用户纠正只重规划受影响步骤；
- Task、Turn、Session 三种状态边界明确。

## 11. Phase 5：Model Runtime / Compute Scheduler

### 目标

统一治理本地模型推理和单用户内部资源竞争。

### 主要能力

- LLM Runtime；
- ASR Runtime；
- TTS Runtime；
- Embedding / Rerank Runtime；
- 优先级与队列；
- 并发上限；
- 超时和取消；
- GPU/VRAM 预算；
- 模型加载、驻留和卸载策略。
- 独立 Native/Local Worker 边界；
- 请求、结果和异步事件协议；
- Worker 健康检查、崩溃隔离和安全重启；
- CPU/GPU 能力探测与降级；
- 感知、聊天、ASR、TTS 之间的资源仲裁。

这里解决的是：

```text
Intra-user Concurrency
```

不是传统互联网高 QPS。

## 12. Phase 6：ToolBus v1

### 目标

先建立工具治理，再增加工具数量。

### Tool Contract

```text
name
input_schema
output_schema
risk
artifact_type
source_semantics
permission
approval
timeout
retry
idempotency
audit
rollback
```

第一条垂直切片只接一个低风险、只读工具。MCP 是 ToolBus 的一种 Adapter，不是 ToolBus 本身。

Obsidian 在本阶段最多新增候选写入工具：

```text
candidate_write
→ schema validation
→ conflict check
→ human review
```

正式人格、偏好、小说正史和关键项目决策仍需明确授权。

工具结果不得只返回供下游重新理解的自然语言报告。第一版即应标准化为：

```text
ToolResult
→ Artifact / Evidence
→ Schema Validation
→ Persistent Reference
→ TurnTrace
```

## 13. Phase 7：Voice Runtime v2

在统一 Turn Lifecycle 和 Compute Scheduler 基础上继续实现：

- Streaming ASR；
- Partial / Final Transcript；
- 低置信确认；
- Barge-in；
- TTS Cancel；
- Turn Taking；
- Provider 可替换；
- 语音全链路 Trace。

## 14. Phase 8：Experience → Policy → Skill

### 第一阶段

```text
TurnTrace
→ User Feedback
→ Repeated Pattern
→ Experience Candidate
→ Human Review
→ Policy
→ Regression Test
```

### 第二阶段

```text
Repeated Successful Workflow
→ Candidate Skill
→ Validate
→ Review
→ Promote
→ Reuse
```

禁止第一版自动修改生产代码、自动发布 Skill 或自动训练 LoRA。

经过审核的长期知识、技能和记忆可以在本阶段投影到 Obsidian；原始对话、运行状态和未审核候选仍保留在 Runtime Store。

## 15. Phase 9：后期扩展

根据真实需求选择：

- Phone / Remote Endpoint；
- GenUI；
- Avatar / Live2D；
- Desktop Resident Surface；
- Ambient Screen / System Audio Perception；
- Deterministic Worker Runtime；
- Multi-Agent / Subagent；
- Personal Dataset；
- Writing / Preference LoRA；
- 训练与蒸馏流水线；
- 可选 Neo4j 关系索引。

Neo4j 只有在稳定 ID、关系 Schema 和真实多跳查询 Eval 已经存在，并且普通元数据、关键词和语义检索确实不足时才进入 PoC。图数据必须能从 Runtime Store 与 Obsidian 重建。

LoRA 进入工程阶段必须满足：

- 已积累稳定且高质量的数据；
- Prompt、Profile、Memory 和 Skill 无法稳定表达目标行为；
- 有明确 Eval；
- 有 Base 升级和重训策略；
- 收益高于维护与迁移成本。

### Worker 与 Multi-Agent 的进入顺序

第一步只允许确定性的 fan-out/fan-in：

```text
Task Planner
→ Atomic Task IDs
→ Isolated Worker Context
→ Structured Artifact
→ Schema / Coverage Validation
→ Programmatic Merge
→ Final Renderer
```

只有该模式在真实任务上证明质量、成本和延迟收益后，才评估动态拆分、自主领取任务、Agent 间通信或能力感知组网。不得把“多个独立模型调用”直接宣传为已经形成自主蜂群。

## 16. 从 Macaron 吸收什么

| Macaron 思想 | 本项目落点 | 阶段 |
|---|---|---|
| 显式路由 | RouteDecision + TurnTrace | Phase 1 |
| HCP 思想 | ContextBundle 与可迁移配置契约 | Phase 2 |
| Specialist Context 隔离 | Task/Thread Context + Summary Handoff | Phase 2–4 |
| Model/Harness Co-design | Eval 驱动的 Runtime 与模型适配 | 持续 |
| compose → validate → promote → reuse | 人工审核的 Skill Promotion | Phase 8 |
| Experience → Training | Personal Dataset 和可选 LoRA | Phase 9 |
| Mixture-of-LoRA | 当前不进入核心路线 | `RESEARCH` |

## 17. 从任务组织与巨型 Prompt 案例吸收什么

| 外部启发 | 本项目落点 | 明确边界 |
|---|---|---|
| 原子任务与独立上下文 | 后期 Worker Runtime | 不提前做自主蜂群 |
| 结构化结果与程序汇合 | Artifact/Evidence Contract | 不让主 Agent 重写确定性结果 |
| 工具使用条件与失败流程 | Tool Contract | 硬权限仍由代码执行 |
| 记忆来源治理 | Memory provenance | 模型推断不自动变成用户事实 |
| 巨型 Prompt 的运行规范价值 | Context Engine 动态编译 | 不复制静态超长 Prompt |
| 任务轨迹级风险 | TurnTrace + Task State | 不只按单轮消息判断权限 |

相关案例：[EvoMap：AI 蜂群如何从 26% 提升到 71%](https://evomap.ai/zh/blog/how-ai-swarms-win-from-26-to-71-percent)。该实验支持结构化汇合和独立上下文的工程价值，但不作为通用自主蜂群优越性的证据。

## 18. 从 pub-local-jarvis 吸收什么

参考实现：[LYiHub/pub-local-jarvis](https://github.com/LYiHub/pub-local-jarvis)，审阅快照为 `main@dd8fbf97a3e0f96239a0a465398654be68e88e15`。

| 参考实现能力 | 本项目落点 | 明确边界 |
|---|---|---|
| C++ Native Worker + Python Control Plane + Electron | ModelRuntime Port 与 Endpoint Adapter | 不绑定 MiniCPM-o、DXGI、WASAPI 或 Named Pipe |
| 感知、全双工和主动聊天上下文隔离 | Context Engine | 不共享无限增长历史 |
| `LISTEN / SPEAK` | `KEEP_SILENT` 与 InitiativePolicy | 高主动性动作仍需程序 Gate |
| 进入/退出双阈值和连续样本 | Temporal Stabilizer | 模型不直接提交状态 |
| 原始媒体不进入长期记忆 | Evidence/Experience Candidate | 课程等保存必须有明确授权 |
| 可恢复课程会话和原子写入 | Resident Runtime / Checkpoint | 不复制场景专用状态机 |
| 内存 EventBus + WebSocket | Transient Event Channel | 不替代 TurnTrace |
| CUDA/CPU 回退和安装验证 | Model Runtime / Endpoint Packaging | Phase 5–9 渐进实现 |

完整评估、源码证据和阶段映射见 `docs/reference_pub_local_jarvis.md`。

该参考项目验证了本地多模态桌面助手的工程可行性，也暴露了巨型 Orchestrator、模型/平台耦合和实时事件不等于 durable trace 等风险。本项目不 fork 该仓库，不把其活动日志直接当作长期记忆，也不提前改变 Phase 1 顺序。

## 19. 从智慧触达吸收什么

智慧触达讨论面向“信息稀疏、系统主动发起、误判具有打扰成本”的场景。个人 Assistant 不复制其营销业务，但吸收以下通用机制：

| 智慧触达机制 | 本项目落点 | 明确边界 |
|---|---|---|
| 证据账本 | `EvidenceItem / Evidence Ledger` | 没有反馈不等于负反馈 |
| 带不确定性的用户状态 | `BeliefStateSnapshot` | 不保存永久客户分类 |
| 动作—渠道候选 | `CandidateAction + Endpoint` | Endpoint 不是营销渠道 |
| 可联系与愿意被触达分离 | Hard Gate + Interruptibility | 权限不能由软分数覆盖 |
| 保持静默 | `KEEP_SILENT` | 与提醒、询问、任务、工具同为候选 |
| 进入/退出双阈值 | Temporal Stabilizer | 强拒绝和权限撤销立即生效 |
| Action / Variant / Message 分离 | Action → Strategy → Persona Renderer | Persona 不改变事实和动作 |
| 延迟反馈与归因 | `OutcomeObservation / Experience` | 不把未知结果强行归因为失败 |

统一主动协助链路：

```text
Perception / Trigger
→ Evidence Ledger
→ Belief State
→ Candidate Actions
→ Hard Gates
→ InitiativePolicy
→ Turn / Task / Tool
→ Outcome
→ Experience Candidate
```

完整契约、主动程度分级和课程记录示例见 `docs/proactive_assistant_integration.md`。

该机制按阶段渐进进入：Phase 1 只预留 Trace 字段；Phase 2 冻结 Evidence 和事实/假设语义；Phase 4 才实现 Belief State 与 InitiativePolicy；Phase 8 才处理延迟反馈、归因和策略晋升。

## 20. 明确不做

当前不做：

- 为了架构整洁一次性重写全部代码；
- 把 FastAPI 更换掉；
- 一开始接几十个 MCP；
- 在 Trace 之前做自动 Experience Learning；
- 让 Agent 自动修改生产代码；
- 把 Persona、Memory 或个人身份绑定到某个 LoRA；
- 把 Multi-Agent 当成当前主线；
- 用另一个 LLM 汇总并覆盖已经结构化确认的 Worker/Tool 结果；
- 把全部 Policy、Skill、Tool 和 Memory 永久塞入一个巨型 Prompt；
- 把 Obsidian Vault 复制、链接或嵌套进 Assistant 仓库；
- 在 Context Engine 前把 Vault 接入每轮主对话；
- 一开始建设双向实时同步或全局 Neo4j 图谱；
- 直接 fork `pub-local-jarvis` 替换当前 Runtime Kernel；
- 让原始屏幕帧或系统音频默认进入长期存储；
- 用实时 EventBus 代替 TurnTrace、TaskTrace 或 Checkpoint；
- 让感知模型单次分类直接切换持久状态或触发高风险动作；
- 把持续感知、聊天、课程、记忆和工具继续堆入一个巨型 Orchestrator；
- 把智慧触达的 CRM 客群、营销渠道、固定 S0–S5 分类和转化目标搬进个人 Assistant；
- 在数据、Trace 和真实垂直场景之前引入 GNN、Uplift、Bandit 或复杂主动性评分模型；
- 把 Derived Classification 当作用户永久事实；
- 将 `not_observed`、`unknown` 或没有回复自动解释为负偏好；
- 将规划中的模块宣传为已实现能力。

## 21. 路线变更规则

任何新增大能力必须回答：

1. 它解决哪个已观察到的问题？
2. 依赖哪个已完成阶段？
3. 第一条真实垂直切片是什么？
4. 如何 Trace？
5. 如何测试和回滚？
6. 是否破坏模型无关性？
7. 是否增加新的状态所有者？

无法回答以上问题的能力保留为 `RESEARCH`，不进入当前开发主线。
