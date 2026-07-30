# Local Personal Agent Runtime

本地优先、隐私优先、面向单用户的 Personal Agent Runtime 原型。

当前版本：`0.4.0a0`
当前阶段：Phase 0 已完成 — 准备进入 Phase 1 TurnTrace v1

## 当前定位

项目已经超过了“FastAPI + Ollama 聊天 Demo”阶段，当前更准确的定义是：

> 一个具备控制面、线程级状态、人格系统、模型路由、记忆治理、语音链路和实时交互基础的 Personal Assistant Core，正在向可解释、可恢复、可持续执行的 Resident Personal Agent Runtime 演进。

当前最成熟的是一轮对话的控制、状态和治理；尚未完成的是统一 Context Engine、TurnTrace、durable task lifecycle、Compute Scheduler 和 ToolBus。

## 当前架构

```text
HTTP / WebSocket / Voice
          │
          ▼
   FastAPI Gateway
          │
          ▼
      TurnRunner
          │
   ┌──────┼───────────┐
   ▼      ▼           ▼
Control  Session    Orchestrator
Plane    State           │
   │      │       ┌──────┼─────────┐
   │      │       ▼      ▼         ▼
   │      │     Memory  Context   Persona
   │      │       │    assembly     │
   └──────┴───────┴──────┬─────────┘
                         ▼
                    Model Router
                         │
                         ▼
                    Ollama / LLM
                         │
                         ▼
                 Guard / State / Store
```

详细说明见 [当前架构](docs/architecture.md)、[Runtime Kernel 事实基线](docs/runtime_kernel_baseline.md) 和 [Phase 0 Git 基线](docs/phase0_git_baseline.md)。

外部参考实现 [LYiHub/pub-local-jarvis](https://github.com/LYiHub/pub-local-jarvis) 已完成代码级评估。项目只吸收其 Native Runtime 隔离、上下文隔离、`KEEP_SILENT`、场景迟滞、原始媒体最小保留、durable session 和安装降级经验，不直接 fork 或引入代码依赖。详见 [pub-local-jarvis 参考实现评估](docs/reference_pub_local_jarvis.md)。

`pub-local-jarvis` 的本地感知经验已经与智慧触达讨论中的 Evidence Ledger、Belief State、Hard Gates、候选动作、动态状态和延迟反馈统一为 [主动感知与主动决策整合设计](docs/proactive_assistant_integration.md)。该设计只冻结未来边界，不改变当前 Phase 1 TurnTrace 优先级。

## 实现状态

### IMPLEMENTED

- FastAPI HTTP API；
- WebSocket 文本与音频事件；
- Turn Classification、Continuation、Topic Hygiene；
- Grounding、Reply Guard、Style Controller；
- SessionState、Task Anchor、Session Notes、Topic Registry；
- Persona 与 Reasoning Tier 分离；
- Qwen 4B/8B 本地模型路由；
- Memory 分类、写入、检索、清理和压缩；
- Transcript、Event Log 和 Snapshot；
- STT/TTS 与 Voice Pipeline 第一版；
- TurnContract、TurnRunner、StateReducer 第一版。

### EXPERIMENTAL

- TurnContract 与 TurnRunner 的职责边界；
- 长对话 Context 选择；
- 实时语音稳定性与确认策略；
- HTTP、WebSocket、Voice 的统一 Turn Lifecycle；
- 长对话中的 Topic、Task Anchor 和 Social Residue 协作。

### PLANNED

- TurnTrace v1；
- ArtifactRef / EvidenceItem 结构化产物契约；
- Context Engine v1；
- Resident Runtime 与 Checkpoint/Resume；
- Evidence Ledger 与 BeliefStateSnapshot；
- InitiativePolicy、`KEEP_SILENT` 与可打扰性 Gate；
- Model Runtime / Compute Scheduler；
- Native Model Worker 边界与 CPU/GPU 降级；
- ToolBus 与受控 MCP Adapter；
- Obsidian 只读 Knowledge Adapter；
- SQLite durable Runtime Store；
- Experience → Policy → Skill；
- OutcomeObservation、延迟反馈与归因。

### RESEARCH

- Personal/Preference/Writing LoRA；
- GenUI；
- Multi-Agent；
- Avatar 与外部设备 Endpoint；
- Desktop Ambient Screen / System Audio Perception；
- Neo4j 可重建关系索引。

完整矩阵见 [实现状态](docs/implementation_status.md)，唯一阶段路线见 [Roadmap](docs/roadmap.md)，关键回归场景见 [Golden Scenarios](docs/golden_scenarios.md)。

## Obsidian 与长期知识

Assistant 工程与 Obsidian Vault 保持物理分离：

```text
Assistant：
F:\assistant\my_assistant_baseline

Canonical Vault：
E:\Obsidian-Vaults\个人知识系统
```

当前代码尚未接入 Vault。未来通过 `KnowledgePort + ObsidianAdapter` 按需读取，不把 Vault 复制进仓库，也不默认注入全部笔记。

职责边界：

```text
Runtime Store
→ Session / Task / Trace / Checkpoint / Candidate

Obsidian
→ 项目文档 / 人格设定 / 小说正史 / 知识 / 技能 / 自我模型

Neo4j
→ 可选、可重建的关系索引（RESEARCH）
```

只读实验安排在 Context Engine 验收之后；候选写入依赖 ToolBus 和人工审核。完整规范见 [Obsidian 知识层集成边界](docs/obsidian_integration.md)。

## FastAPI 与并发定位

FastAPI 是 Interaction Gateway，不是模型运行时，也不是 Resident Runtime。

当前需要治理的并发主要是：

```text
I/O Concurrency
HTTP / WS / Storage / Network

Task Concurrency
同一用户的多个任务生命周期

Model / GPU Concurrency
LLM / ASR / TTS / Embedding

Endpoint Concurrency
PC / Phone / Voice / Future Avatar
```

项目当前不需要因为模块增多而替换 FastAPI。主要风险在同步阻塞、模型排队、GPU/VRAM 竞争和状态所有权。

## 目录

```text
backend/
  app/
    audio/          # ASR、TTS、确认、turn taking
    control/        # 分类、续写、grounding、guard、state reduction
    core/           # orchestrator、router、session state、task planning
    governance/     # 隐私与治理策略
    memory/         # 记忆生命周期
    models/         # 模型路由与 Ollama adapter
    observability/  # 当前仅有脱敏；TurnTrace 为下一阶段
    persona/        # persona registry、renderer、guard
    runtime/        # 当前 TurnRunner
    schemas/        # API schemas
    storage/        # event、snapshot、transcript
    main.py         # FastAPI 入口与现有 runtime glue
  tests/

data/               # 静态 persona/voice 等资产
docs/               # 当前事实、路线与阶段计划
runtime/configs/    # 模型、语音与运行配置
scripts/            # 开发辅助脚本
.runtime_data/      # 本地运行数据，默认不进入 Git
```

## 开发环境

推荐 Python 3.11。

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

python -m pip install -e ".[dev]"
```

语音依赖按需安装：

```bash
python -m pip install -e ".[voice]"
```

复制 `.env.example` 并按本机情况配置环境变量。不要提交真实密钥或个人运行数据。

## 本地模型

默认配置：

```text
fast_persona  → qwen3:4b
main_assistant → qwen3:8b
```

确保 Ollama 已启动并已准备需要的模型，例如：

```bash
ollama pull qwen3:4b
ollama pull qwen3:8b
```

## 启动

```bash
uvicorn backend.app.main:app --reload
```

常用检查：

```text
GET /health
GET /doctor
GET /status
GET /docs
```

主要交互接口：

```text
POST   /chat
POST   /chat/stream
WS     /ws/chat
POST   /voice/transcribe
POST   /voice/chat
GET    /sessions/{session_id}
DELETE /sessions/{session_id}
GET    /transcripts/{session_id}
DELETE /transcripts/{session_id}
```

## 测试

当前工程治理基线：

```text
180 tests passed
26 Golden selection tests passed
```

运行：

```bash
pytest -q
```

受限执行环境如果不能写系统临时目录，可以显式提供可写的 `--basetemp`。不要把某台机器的绝对临时路径写入默认项目配置。

## 当前已知问题

- `main.py` 仍承担较多 Gateway 与 Runtime 协调逻辑；
- Context 来源已经很多，但仍在 Orchestrator 中分散组装；
- 缺少统一 TurnTrace；
- 模型、工具和未来 Worker 的结果尚未统一为可校验的 Artifact/Evidence；
- Task Anchor 等状态更新目前与 transcript 写入开关耦合；
- SessionState 修改入口较多，状态所有权尚未完全封闭；
- Resident Runtime、Checkpoint/Resume 尚未成立；
- LLM、ASR、TTS 尚未进入统一 Compute Scheduler；
- Voice Pipeline 已存在，但仍需真实设备和长时间运行验证；
- 已建立提取后的 Git 基线；旧 GitHub `main@6088ed0` 的远端文件树仍待网络恢复后做来源审计复核。

## 当前执行顺序

```text
Phase 0  工程治理与边界冻结
Phase 1  TurnTrace v1
Phase 2  Context Engine v1
Phase 3  Unified Turn Lifecycle
Phase 4  Resident Runtime v1
Phase 5  Model Runtime / Compute Scheduler
Phase 6  ToolBus v1
Phase 7  Voice Runtime v2
Phase 8  Experience → Policy → Skill
Phase 9  Endpoint / GenUI / Worker Runtime / Multi-Agent / Optional LoRA
```

Phase 0 验收见 [Phase 0 执行计划](docs/phase0_plan.md)，后续路线见 [Roadmap](docs/roadmap.md)。

## 工程原则

1. 当前架构与目标架构分开描述。
2. Trace 先于复杂重构。
3. 架构边界先行，实现渐进。
4. Memory、Skill、Data 和 Eval 保持模型无关。
5. Persona 不拥有事实、路由、风险和状态权限。
6. MCP 是 ToolBus 的 Adapter，不是 Runtime 本身。
7. LoRA 是可选编译产物，不是人格或长期资产本体。
8. 历史 ZIP 和补丁只用于归档，不再承担版本管理。
9. LLM 负责不确定的理解与推理，程序负责 ID、状态、权限、校验和汇合。
10. 模型、工具和 Worker 优先产出结构化 Artifact；最终渲染不得覆盖原始证据。
11. Prompt 是 Context Engine 的动态编译结果，不建设不断膨胀的单体系统提示词。
12. 感知模型只提交观察与证据，不直接提交用户、任务或权限状态。
13. 实时 UI Event 与持久 TurnTrace/TaskTrace 分离。
14. 原始屏幕和音频默认不进入长期记忆。
15. 主动动作必须包含 `KEEP_SILENT`，高主动性不能绕过硬门控。
16. 用户分类是由证据和 Belief State 派生的当前视图，不是长期事实。
17. `not_observed`、`unknown` 和没有回复不得自动解释为负偏好。
