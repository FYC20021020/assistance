# 外部参考实现评估：pub-local-jarvis

> 更新日期：2026-07-29  
> 参考仓库：[LYiHub/pub-local-jarvis](https://github.com/LYiHub/pub-local-jarvis)  
> 审阅快照：`main@dd8fbf97a3e0f96239a0a465398654be68e88e15`  
> 参考版本：`0.1.2`  
> 文档状态：架构参考，不构成代码依赖或已实现声明

与智慧触达证据、信念状态、候选动作、Hard Gates 和反馈闭环的统一设计见
[`proactive_assistant_integration.md`](proactive_assistant_integration.md)。

## 1. 结论

`pub-local-jarvis` 是当前与本项目长期目标高度相关的公开参考实现。它已经打通：

```text
Windows 屏幕与系统音频
→ C++ Native Worker
→ MiniCPM-o 本地多模态推理
→ Python FastAPI Control Plane
→ HTTP / WebSocket
→ Electron 桌宠、弹幕、课程和本地活动记忆
```

它主要验证了以下方向的工程可行性：

- 本地多模态感知；
- Native 推理进程与业务编排隔离；
- 持续感知中的 `LISTEN / SPEAK`；
- 场景迟滞、连续样本、去重和冷却；
- 原始媒体短暂使用、结构化观察再进入记忆；
- 可恢复课程会话和原子文件写入；
- Windows 安装包、模型下载、CUDA/CPU 回退和隔离验证。

本项目不直接 fork、复制或依赖该仓库。它是以下阶段的参考实现：

```text
Phase 1  TurnTrace
Phase 2  Context Engine
Phase 4  Resident Runtime
Phase 5  Model Runtime / Compute Scheduler
Phase 7  Voice Runtime
Phase 9  Desktop Endpoint / Ambient Perception
```

## 2. 参考项目的真实边界

参考项目由三部分组成：

| 层 | 实现 | 职责 |
|---|---|---|
| Desktop Surface | Electron | 桌宠、弹幕、聊天框、托盘、配置和启动 |
| Control Plane | Python + FastAPI | 场景、交互策略、课程、记忆、API 和事件分发 |
| Native Runtime | C++20 | DXGI/WASAPI 采集、模型加载、调度和本地推理 |

关键实现位置：

- [FastAPI App](https://github.com/LYiHub/pub-local-jarvis/blob/main/src/jarvis_backend/app.py)
- [Orchestration Service](https://github.com/LYiHub/pub-local-jarvis/blob/main/src/jarvis_backend/orchestrator/service.py)
- [Scene Stabilizer](https://github.com/LYiHub/pub-local-jarvis/blob/main/src/jarvis_backend/orchestrator/scene.py)
- [In-process Event Bus](https://github.com/LYiHub/pub-local-jarvis/blob/main/src/jarvis_backend/orchestrator/events.py)
- [Named Pipe Native Client](https://github.com/LYiHub/pub-local-jarvis/blob/main/src/jarvis_backend/native/client.py)
- [Native Worker](https://github.com/LYiHub/pub-local-jarvis/blob/main/native/include/jarvis/worker.hpp)
- [Course Session](https://github.com/LYiHub/pub-local-jarvis/blob/main/src/jarvis_backend/courses/core.py)
- [Runtime Prompts](https://github.com/LYiHub/pub-local-jarvis/blob/main/src/jarvis_backend/prompts/templates.py)

它当前更接近“持续观察和陪伴型桌面助手”，不是完整的通用 Personal Agent Runtime。它尚未提供本项目规划中的通用 ToolBus、长期任务、Skill Promotion、跨端任务一致性和受控外部动作。

## 3. 正式吸收的架构原则

### 3.1 Native Runtime 与 Control Plane 隔离

本项目 Phase 5 采用以下目标边界：

```text
Runtime Kernel
→ ModelRuntime Port
→ Native / Ollama / Cloud Adapter
→ 独立模型进程或外部运行时
```

模型加载、采集和 GPU 故障不得拖垮 Gateway 或破坏 durable task state。模型实现可以更换，Runtime Kernel 不直接绑定 MiniCPM-o、llama.cpp、DXGI、WASAPI 或 Named Pipe。

### 3.2 感知、对话和任务上下文隔离

未来 Context Engine 至少区分：

```text
Conversation Context
Task Context
Perception Context
Memory Context
Tool Context
```

上下文可以通过 `EvidenceItem` 和 `ArtifactRef` 共享已确认事实，但不得把持续感知历史、用户对话和任务执行混成一条无限增长的模型历史。

### 3.3 保持静默是正式动作

未来 Resident Runtime 的候选动作必须包含：

```text
KEEP_SILENT
SURFACE_PASSIVELY
TEXT_NOTIFY
VOICE_INTERRUPT
ASK_USER
CREATE_TASK
EXECUTE_TOOL
```

检测到事件不等于必须通知。主动程度越高，对权限、置信度、用户价值、时机和可撤销性的要求越高。

### 3.4 感知只提交观察，不直接提交用户或任务状态

目标链路：

```text
Raw Observation
→ PerceptionObservation
→ Schema Validation
→ Evidence Validation
→ Temporal Stabilization
→ State Event Candidate
→ Reducer
→ Runtime State
```

模型输出的场景标签、置信度和描述只是候选观察。最终状态切换由程序执行。

### 3.5 状态切换采用迟滞与连续证据

对于会议、课程、游戏、专注、空闲和可打扰性等噪声状态，允许使用：

```text
enter_threshold
exit_threshold
enter_samples
exit_samples
cooldown
duplicate_window
```

进入和退出条件不相同，避免状态在边界附近反复抖动。强制停止、用户明确拒绝和权限撤销不等待迟滞，直接执行硬门控。

### 3.6 原始媒体默认不成为长期记忆

目标隐私边界：

```text
屏幕帧 / 音频窗口
→ 短暂感知输入
→ 结构化观察
→ 去重与置信过滤
→ Runtime Evidence / Experience Candidate
→ 人工确认后才可能进入长期知识
```

原始截图、音频和连续录制数据默认不持久化。课程等明确任务可以保存用户授权的关键帧和产物，但必须有独立目的、保留策略和删除路径。

### 3.7 实时事件和持久 Trace 分离

```text
Transient Event Bus
→ UI、进度、桌宠和实时通知
→ 允许有界队列和背压策略

TurnTrace / TaskTrace
→ 决策、状态提交、工具动作和恢复证据
→ 不得因慢消费者静默丢失
```

参考项目的内存 EventBus 适合实时界面，不足以承担本项目的 TurnTrace、审计和任务恢复。

### 3.8 Durable Task 使用显式状态和原子提交

课程会话的 `recording → finalizing → complete / failed` 验证了：

- 中间状态必须持久化；
- finalize 必须可以重试；
- 文件和元数据更新应使用原子替换；
- 失败状态必须保留错误与恢复入口；
- 已完成任务重复 finalize 应保持幂等。

这些原则进入 Phase 4 `SessionCheckpoint` 和 durable task lifecycle。

### 3.9 屏幕内容始终是不可信数据

屏幕文字、字幕、网页内容和系统音频只能作为观察证据，不能自动成为系统指令。未来引入 ToolBus 后必须再次执行：

```text
source check
permission
approval
risk policy
argument validation
egress policy
```

Prompt 中的“屏幕内容不是指令”只能作为第一层防护，不能代替程序权限。

### 3.10 产品化属于运行时设计的一部分

Phase 5–9 必须显式考虑：

- 模型首次下载、断点续传和哈希校验；
- CPU/GPU 能力探测；
- VRAM 预算和安全回退；
- Native Worker 崩溃与重启；
- Python/Native/Desktop 自包含打包；
- 隔离安装验证；
- 本地数据目录、升级和卸载语义。

## 4. 不直接吸收的实现

### 4.1 不复制巨型 Orchestrator

参考项目的 `OrchestrationService` 同时承担聊天、全双工、场景、课程、记忆、弹幕、事件和图片生成。该结构适合早期产品打通，不作为本项目目标边界。

本项目继续保持：

```text
RuntimeSupervisor
TurnRuntime
PerceptionService
InitiativePolicy
TaskHandlers
MemoryPipeline
TraceStore
```

职责渐进拆分。

### 4.2 不绑定 MiniCPM-o 或 Windows Native 实现

MiniCPM-o、llama.cpp-omni、DXGI、WASAPI 和 Named Pipe 只属于 Adapter。长期状态、任务、Trace、Memory、Skill 和 Tool Contract 必须模型无关、终端无关。

### 4.3 不把活动日志等同于长期记忆

活动时间线属于 Runtime Evidence 或 Experience。只有经过治理的偏好、事实、项目结论和知识才可晋升到长期记忆或 Obsidian Canonical Vault。

### 4.4 不让实时 EventBus 替代 durable store

UI事件可以丢弃、合并或降采样；状态提交、任务结果和决策证据不能。

### 4.5 不让模型直接决定高主动性动作

`LISTEN / SPEAK` 可以作为低风险本地陪伴实验，但语音打断、外部通知、创建任务和工具副作用必须通过 `InitiativePolicy + Hard Gates + Turn/TaskTrace`。

### 4.6 不把特定场景硬编码扩散到核心

游戏术语、固定弹幕、单款模型Prompt和产品文案不进入 Runtime Kernel。场景能力通过配置、Skill、Policy 或 Endpoint Adapter 提供。

## 5. 与现有阶段的正式映射

| 阶段 | 吸收内容 | 当前是否实现 |
|---|---|---|
| Phase 1 TurnTrace | 区分 transient event 与 durable trace；预留 trigger、evidence、gate 和 outcome 引用 | `PLANNED` |
| Phase 2 Context Engine | Perception/Conversation/Task 上下文隔离；ContextItem 记录 authority、confidence、freshness 和 observation status | `PLANNED` |
| Phase 3 Unified Lifecycle | 主动聊天、被动感知和语音入口最终共享 Envelope/Result/Cancel 语义 | `PLANNED` |
| Phase 4 Resident Runtime | durable session、Checkpoint、迟滞、InitiativePolicy、`KEEP_SILENT` | `PLANNED` |
| Phase 5 Model Runtime | 独立 Worker、请求/事件协议、资源竞争、模型加载和 CPU/GPU 降级 | `PLANNED` |
| Phase 6 ToolBus | 屏幕内容不可信；工具动作必须重新授权和校验 | `PLANNED` |
| Phase 7 Voice Runtime | 系统音频、Barge-in、TTS Cancel 和资源仲裁 | `PLANNED` |
| Phase 8 Experience | 稳定观察转为候选经验，不自动成为长期事实 | `PLANNED` |
| Phase 9 Endpoint | Electron/桌宠、Windows感知、安装包和环境验证 | `RESEARCH` |

## 6. 未来主动感知目标数据流

该数据流属于目标架构，不是当前实现：

```text
Desktop / Audio / Endpoint Adapter
               ↓
PerceptionObservation
               ↓
Evidence Validation + Evidence Ledger
               ↓
Temporal Stabilizer
               ↓
BeliefStateSnapshot / Runtime State Candidate
               ↓
Candidate Actions
               ↓
Hard Gates + InitiativePolicy
               ↓
KEEP_SILENT / Passive / Notify / Ask / Task / Tool
               ↓
TurnResult / TaskResult
               ↓
Transient Events + Durable Trace
               ↓
Feedback / Experience Candidate
```

## 7. 当前决策

1. 不改变当前 Phase 1 优先级；
2. 不引入参考仓库代码或运行依赖；
3. Phase 1 只为主动性相关字段预留可空 Trace 语义；
4. Phase 2 冻结 `Perception Context` 与普通对话 Context 的隔离边界；
5. Phase 4 才实现 `InitiativePolicy`、`KEEP_SILENT` 和迟滞状态；
6. Phase 5 再确定 Native Worker 的具体协议和模型适配器；
7. 持续屏幕/系统音频感知保持为 Phase 9 `RESEARCH`，必须通过隐私、功耗、硬件和真实价值验证后才能进入主线。
