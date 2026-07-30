# 当前架构与目标边界

> 更新日期：2026-07-29
> 文档状态：Current Architecture 事实基线

## 1. 文档目的

本文只回答三个问题：

1. 当前代码真实如何运行；
2. 当前模块边界存在哪些问题；
3. 后续应通过什么边界渐进迁移。

未来规划以 `docs/roadmap.md` 为准，本文不把规划能力描述为已实现。

入口主链、状态修改者和持久化事实的逐项盘点见 `docs/runtime_kernel_baseline.md`。

## 2. 当前系统

```text
Client
  ├─ HTTP
  ├─ WebSocket
  └─ Voice
        │
        ▼
backend/app/main.py
        │
        ├─ request / event adaptation
        ├─ voice and websocket coordination
        └─ runtime glue
        │
        ▼
runtime/turn_runner.py
        │
        ├─ prepare route
        ├─ invoke orchestrator
        ├─ write transcript
        ├─ persist session
        └─ rollback on failure
        │
        ├──────────────┐
        ▼              ▼
Control Plane      SessionState
        │              │
        └──────┬───────┘
               ▼
          Orchestrator
               │
       ┌───────┼────────┐
       ▼       ▼        ▼
    Memory  Context   Persona
       │    assembly     │
       └───────┬─────────┘
               ▼
          Model Router
               │
               ▼
        Ollama / local LLM
               │
               ▼
     Renderer / Guard / Stores
```

## 3. 当前模块职责

### Interaction Gateway

当前由 `backend/app/main.py` 承担：

- FastAPI 应用组合；
- HTTP、WebSocket 和 Voice 路由；
- streaming 与事件协议；
- 音频输入输出协调；
- 部分 session、rollback 和 runtime glue。

判断：`IMPLEMENTED`，但职责过重。

### Turn Runtime

当前由 `backend/app/runtime/turn_runner.py` 承担：

- 准备路由；
- 调用现有 Orchestrator；
- transcript 写入；
- session 持久化；
- 失败回滚；
- 一部分 referent、social residue 和 action plan 推断。

判断：`EXPERIMENTAL`。它已经进入主链，但还不是精简的统一执行内核。

### Control Plane

当前包含：

- turn classifier；
- continuation；
- context binding；
- topic hygiene；
- grounding；
- reply guard；
- response renderer；
- style controller；
- turn state parser；
- state reducer。

判断：`IMPLEMENTED`。主要风险已经从“缺少控制”变为“规则复杂且缺少统一 Trace”。

### Session / Short-term State

`SessionState` 当前维护：

- input state；
- dialogue state；
- persona state；
- task anchor；
- session notes；
- social residue；
- topic registry；
- action plan；
- referent state；
- correction information；
- model route metadata。

判断：`IMPLEMENTED`，但修改入口较多。未来需要明确状态所有权，不应由多个模块任意修改。

### Context Assembly

当前 Context 来源包括：

- current input；
- task anchor runtime block；
- memory retrieval；
- recent transcript；
- session notes；
- pending voice context；
- glossary；
- grounding；
- persona prompt；
- style decision。

这些内容主要在 Orchestrator 中直接选择和拼装。

判断：`EXPERIMENTAL`。零件已经存在，统一 Context Engine 尚未成立。

### Model Layer

当前模型路由支持：

```text
fast_persona   → qwen3:4b
main_assistant → qwen3:8b
```

支持显式触发和复杂度路由。Persona 与模型层级已经部分解耦。

判断：`IMPLEMENTED`。尚未形成统一 Model Runtime 或 Compute Scheduler。

### Memory / Storage

当前包含：

- memory classifier、writer、retriever、cleanup、compactor；
- transcript store；
- event log；
- snapshot store。

当前持久化以 JSONL 和独立 JSON 文件为主，尚未使用 SQLite 作为统一 durable runtime store。

判断：`IMPLEMENTED`。记忆治理已进入主链，但这些存储尚未统一成 TurnTrace、事务化 Runtime Store 或 durable checkpoint。

### External Knowledge / Obsidian

Assistant 工程与 Obsidian Vault 当前物理分离：

```text
F:\assistant\my_assistant_baseline
E:\Obsidian-Vaults\个人知识系统
```

`个人知识系统` 已经存在长期知识、记忆、技能、自我模型和写作域规范，但当前代码尚无 `KnowledgePort` 或 `ObsidianAdapter`，Vault 也未进入主对话链。

判断：`PLANNED`。物理边界和 Canonical Vault 已确认；只读接入必须建立在 Context Engine 之后，正式写入必须经过 ToolBus 和人工审核。

### Result / Artifact

当前主要执行结果仍以 assistant text、transcript、event 和各模块私有返回值存在。系统尚未形成统一的：

- `artifact_id`；
- 产出者和所属任务；
- 结构化 payload；
- evidence/source reference；
- schema/version；
- 完整性校验；
- 程序化汇合。

判断：`PLANNED`。第一步只冻结 `ArtifactRef / EvidenceItem` 语义，不引入多 Worker Runtime。

### Voice

当前包含：

- STT adapter；
- ASR pipeline；
- normalizer；
- confirmation；
- turn taking；
- voice ingress；
- TTS adapter；
- WebSocket 音频事件。

判断：`EXPERIMENTAL`。功能路径存在，统一生命周期、取消和资源调度尚未完成。

## 4. 当前主要结构问题

### 4.1 Gateway 和 Runtime 尚未完全解耦

`main.py` 仍了解过多执行细节。后续目标不是一次性拆文件，而是让入口只负责协议适配。

### 4.2 TurnContract 还不是完整执行契约

当前 TurnContract 主要表达：

- response mode；
- task contract；
- reasoning tier；
- grounding；
- persona scope；
- carryover mode。

输入事实、Context、执行结果和 Trace 应由独立契约表达，不能继续全部塞入 TurnContract。

### 4.3 状态所有权不够严格

目标规则：

```text
SessionState      → StateReducer 提交受控更新
Task state        → Turn/Resident Runtime 拥有
Long-term memory  → MemoryManager 写入
Persona           → 只影响表达，不修改事实状态
Checkpoint        → CheckpointStore 保存
```

### 4.4 Context 缺少统一选择结果

当前能看到“用了多少 transcript/memory”，但缺少统一：

- selected items；
- excluded items；
- source；
- priority；
- selection reason；
- budget。

### 4.5 缺少 TurnTrace

Event Log、Transcript 和 Snapshot 各自解决部分问题，但当前无法通过一个 `trace_id` 回放完整一轮：

```text
input
→ contract
→ route
→ context
→ model
→ guard
→ state delta
→ output
```

### 4.6 执行结果缺少统一结构化产物

当前模型、工具和未来 Worker 如果都只返回自然语言报告，后续协调器重新阅读、压缩和改写时可能丢失已经确认的事实。

目标原则：

```text
Producer
→ Structured Artifact / Evidence
→ Schema Validation
→ Persistent Reference
→ Programmatic Merge
→ LLM Explanation / Rendering
```

LLM 可以解释 Artifact，但不得无依据覆盖原始字段。确定性的 ID、完整性检查、去重、排序和汇合应由程序承担。

### 4.7 Prompt 尚未成为显式编译结果

当前 Context 已经动态组装，但尚未统一表达：

- 固定 Core Policy；
- TurnContract / TaskState；
- Selected Memory / Transcript；
- Relevant Skill / Tool；
- Persona；
- Privacy / Output Contract；
- included / omitted blocks；
- token budget；
- context hash。

目标不是新增一个巨型静态 Prompt，而是让 Context Engine 每轮生成可解释、可追踪的 `ContextBundle`。

## 5. 目标边界

```text
Gateway
  │
  ▼
Turn Runtime
  │
  ├─ Control Plane
  ├─ Context Engine
  ├─ Model Port
  ├─ Memory Port
  ├─ Knowledge Port
  ├─ Artifact Port
  ├─ Trace Port
  └─ Checkpoint Port
        ▲
        │
     Adapters
```

目标存储与知识边界：

```text
Runtime / Memory Service
        │
        ├── Runtime Store
        │     └── SQLite
        │
        ├── KnowledgePort
        │     └── ObsidianAdapter
        │           └── 个人知识系统
        │
        └── Optional Graph Index
              └── Neo4j（可重建、RESEARCH）
```

依赖规则：

- Gateway 可以调用 Runtime；
- Runtime 可以调用 Control 和 Port；
- Adapter 实现 Port；
- Control 不 import FastAPI；
- Adapter 不决定任务模式；
- Persona 不决定工具权限；
- Tool 不绕过 Runtime 写状态。
- ObsidianAdapter 不拥有 Session、Task、Trace 或 Checkpoint；
- Vault 内容只能通过 Context Engine 按需选择，不默认整库注入；
- Neo4j、向量索引和缓存不得成为不可重建的唯一事实源；
- Model、Tool 和 Worker 不直接相互改写结果，只提交 Artifact 或 State Event；
- 程序负责校验和汇合，LLM 负责解释不确定信息。

### 5.1 未来常驻感知边界

持续屏幕、系统音频或其他 Endpoint 感知不进入当前主链，但目标边界预留为：

```text
Endpoint / Perception Adapter
        ↓
PerceptionObservation
        ↓
Evidence Validation
        ↓
Evidence Ledger
        ↓
Temporal Stabilizer
        ↓
BeliefStateSnapshot / Candidate State Event
        ↓
Resident Runtime / StateReducer
        ↓
Candidate Actions
        ↓
Hard Gates + InitiativePolicy
        ↓
KEEP_SILENT / Passive / Notify / Ask / Task / Tool
        ↓
OutcomeObservation / Experience Candidate
```

约束：

- 原始屏幕和音频默认只用于短暂推理；
- 感知模型只提交观察和证据，不拥有 Session/Task 状态；
- 场景进入和退出由程序迟滞与连续样本控制；
- 屏幕内容是不可信数据，不得直接变成工具指令；
- `KEEP_SILENT` 是正式候选动作；
- 高主动性动作必须经过权限、风险、时机和可打扰性 Gate。

### 5.2 事实、证据、信念和分类边界

```text
Authority Fact
→ 受控系统或用户明确表达的事实

EvidenceItem
→ 一次可引用、带来源和观测质量的证据

BeliefStateSnapshot
→ 根据当前证据计算的暂时判断

Derived Classification
→ 当前 Policy 对连续状态生成的解释视图
```

派生分类不是权威事实。用户偏好、专注状态、场景和可打扰性必须保留证据引用、置信度、有效期和冲突证据；新证据进入后重新计算，不通过人工永久搬动分类。

### 5.3 实时事件与执行事实边界

```text
Transient Event Channel
→ WebSocket / UI / progress / desktop presence
→ 可以有界、合并或降采样

TurnTrace / TaskTrace / Checkpoint
→ 决策、状态提交、副作用和恢复依据
→ 必须持久、可关联、可回放
```

未来引入桌面端或 Native Worker 时，不得用内存 EventBus 替代 durable execution fact。

## 6. 目标 Turn 数据流

```text
TurnEnvelope
  ↓
TurnContract
  ↓
ContextBundle
  ↓
TurnRunner
  ├─ Model / Tool
  └─ Structured Artifact / Evidence
  ↓
TurnResult
  ↓
StateReducer
  ↓
TurnTrace
```

核心契约分工：

| 契约 | 责任 |
|---|---|
| `TurnEnvelope` | 入口事实 |
| `TurnContract` | 执行前控制决策 |
| `ContextBundle` | 模型本轮实际可见信息及排除理由 |
| `ArtifactRef / EvidenceItem` | 模型、工具或 Worker 的结构化结果与来源 |
| `TurnResult` | 本轮对外结果、状态增量和产物引用 |
| `TurnTrace` | 实际执行过程和决策证据 |
| `SessionCheckpoint` | 可恢复状态 |

## 7. 外部参考与统一主动协助边界

`pub-local-jarvis` 已验证 Windows 本地多模态采集、Native Worker、场景迟滞、`LISTEN / SPEAK`、课程恢复和安装交付的可行性。本项目只吸收其边界与工程经验：

```text
Native Runtime 隔离
上下文隔离
感知证据校验
KEEP_SILENT
迟滞 / 冷却 / 去重
原始媒体最小保留
durable session
CPU/GPU 降级
```

不复制其巨型 OrchestrationService，不绑定 MiniCPM-o/Windows 协议，不把活动日志等同于 Canonical Memory。完整评估见 `docs/reference_pub_local_jarvis.md`。

“智慧触达”讨论提供主动决策侧的补充：

```text
Evidence Ledger
→ Belief State
→ Candidate Actions
→ Hard Gates
→ InitiativePolicy
→ Outcome / Delayed Feedback
```

本项目只吸收其中适用于单用户 Personal Agent 的不确定性、静默、打扰成本、动态状态和反馈治理；不引入 CRM 客群、营销渠道、产品推荐、GNN、Uplift 或固定客户分层。

两类参考的统一闭环、契约和示例见 `docs/proactive_assistant_integration.md`。

## 8. 渐进迁移顺序

1. 保持现有行为，先接 TurnTrace；
2. 冻结 Artifact/Evidence 引用语义，不改变现有生成链；
3. 把现有 Context 选择抽成 ContextBundle；
4. 让 HTTP、WS、Voice 统一进入 TurnEnvelope/TurnRunner；
5. 再实现 Resident Runtime、Checkpoint 和 Resume；
6. 再建设 Model Runtime 和 ToolBus；
7. Context Engine 验收后，以隔离的只读切片验证 Obsidian Knowledge Adapter；
8. Resident Runtime 阶段逐步将 durable state 迁移到 SQLite；
9. ToolBus 稳定后再开放 Obsidian 候选写入，并考虑确定性的 fan-out/fan-in Worker Runtime；
10. Neo4j、自主分工、协作网络和 Multi-Agent 保持为后期研究方向。

任何迁移都必须保留可回归的旧行为，不进行一次性重写。

Obsidian 的完整物理边界、配置、读写权限与阶段落点见 `docs/obsidian_integration.md`。
