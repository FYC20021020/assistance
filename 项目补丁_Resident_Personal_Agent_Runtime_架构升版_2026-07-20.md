# 本地个人 AI 助手项目补丁：Resident Personal Agent Runtime 架构升版

**日期：2026-07-20**  
**文档类型：架构与路线补丁 / 本轮聊天整理**  
**适用范围：**《本地个人AI助手项目总企划》《技术蓝图与文件架构专项》《项目进展与控制面》《训练与数据路线专项》《Companion Endpoint / External Device Extension》等现有项目文档。  
**定位：** 本文件不替代既有主文档，而是对近期关于并发、分布式、微服务、Gateway、隐私边界、经验学习、外部 Agent 架构、模型路由、语音与硬件路线的讨论进行统一收束，用于后续顶层架构升版。

---

## 一、本轮最重要的结论

本项目过去的核心方向没有错，但项目定义需要进一步升级。

过去更接近：

> 本地个人 AI 助手  
> = LLM + Persona + Memory + RAG + Tool + Voice

现在更适合正式定义为：

> **Local-first Resident Personal Agent Runtime**

即：

- 本地优先、隐私优先；
- 后台常驻；
- 支持持续任务、打断、恢复与局部重规划；
- 支持多个交互终端；
- 支持本地模型、强本地模型与云端模型动态路由；
- 支持受治理的 Tool / MCP 能力；
- 支持从任务轨迹和用户纠正中提取 Experience，并逐步沉淀为 Skill；
- 支持全链路 Trace、Eval、Guardrail、Approval 与数据出网治理。

本次升级不是推翻过去，而是把过去分散在“记忆、控制面、模型、语音、工具、多 Agent”中的设计，统一提升到 Runtime 级架构。

---

# 二、顶层架构从“功能集合”升级为“长期运行时”

建议后续将整个系统统一组织为以下结构：

```text
                    Companion Endpoints
               Phone / PC / Voice / Avatar
                          │
                          ▼
                 Interaction Gateway
                          │
                          ▼
                    Control Plane
         Session / Route / Policy / Privacy
                          │
                          ▼
                   Resident Runtime
                          │
          ┌───────────────┼────────────────┐
          ▼               ▼                ▼
   Execution Runtime   Context Engine   Learning Engine
          │               │                │
          └───────────────┼────────────────┘
                          ▼
                     Model Runtime
                          │
                       ToolBus
                          │
                 External Gateway
                          │
                       Internet
```

其中 Trust / Privacy 不是独立挂在某一处，而应该作为横向约束贯穿：

- Model Routing
- Tool Calling
- External Gateway
- Memory / Experience
- Endpoint Access
- User Approval

---

# 三、建议正式抽象为四大核心 Plane

## 1. Control Plane

负责“这一轮该怎么处理”，而不是负责生成答案。

核心职责：

- Session 管理
- Channel / Endpoint 识别
- Task / Intent 判断
- Interrupt 判断
- Persona 路由
- Model Policy
- Tool Policy
- Privacy Policy
- Approval Policy

核心原则：

> 控制面尽量使用规则、小分类器、状态机和轻量模型完成，避免每一步都调用大模型。

---

## 2. Execution Plane

负责“任务如何持续执行”。

核心能力：

- Task Manager
- Planner
- Step State
- Checkpoint
- Resume
- Retry
- Timeout
- Branch
- Cancel
- Subagent 调度
- Minimal-Diff Replanning

本项目原有的“打断处理”应正式升级为：

> **Interrupt-driven Durable Execution**

---

## 3. Learning Plane

负责“系统如何在长期使用中变得更会做事”。

建议明确区分：

```text
State
Memory
Experience
Skill
Artifact
```

### State
现在正在发生什么。

### Memory
系统长期知道什么。

### Experience
过去执行过程中学到了什么。

### Skill
以后遇到同类问题应该怎么做。

### Artifact
过去已经产生了什么工作成果。

长期演化路径建议：

```text
Task Trajectory
      ↓
Success / Failure / Correction
      ↓
Experience Extractor
      ↓
Experience Candidate
      ↓
Pattern Validation
      ↓
Skill Candidate
      ↓
Eval / Sandbox
      ↓
Active Skill
```

---

## 4. Trust Plane

负责：

- 本地 / 云端边界
- 隐私等级
- 数据最小化外发
- Tool 风险等级
- 高风险操作确认
- Endpoint 权限
- 外部 API 调用策略
- Audit Log

核心原则：

> **互联网只是能力来源，不是 Agent 的数据中心。**

---

# 四、并发思路的重新定位

本项目是单用户 Personal Agent，因此主要并发不是：

> 多用户并发

而是：

> **单用户、多任务、多能力并发**

典型场景：

```text
用户正在聊天
+
后台 Web Search
+
Memory Retrieval
+
长任务运行
+
ASR 处理
+
TTS 播放
+
Experience Worker 后台整理
```

因此优先关注：

- Task-level concurrency
- async / await
- asyncio.gather
- Semaphore
- GPU Resource Scheduling
- Session / Task Race Condition

多用户并发可作为未来兼容能力，但不是当前主优化方向。

---

# 五、原有“打断处理”应升级为 Interrupt Resolver

过去的基本逻辑：

```text
新输入
↓
与当前任务相似度判断
↓
相似高 → 修正后继续
相似低 → 新任务
```

方向正确，但建议升级为显式动作：

```text
CONTINUE
REFINE
CORRECT
BRANCH
SWITCH
CANCEL
```

示例：

```text
上海旅行
↓
“改成四天”
→ REFINE

上海旅行
↓
“先查一下天气”
→ BRANCH

上海旅行
↓
“算了，改杭州”
→ CORRECT / REPLAN
```

结合：

- task_id
- task_version
- checkpoint
- dependency graph
- current_step

实现：

```text
保留未受影响步骤
↓
废弃受影响步骤
↓
局部 Replan
↓
Resume
```

建议将其命名为：

> **Minimal-Diff Replanning**

---

# 六、Correction-driven Learning

用户的：

- 打断
- 修改
- 拒绝
- 重说
- 局部纠正

不应只被视为“当前轮控制信号”，还可以成为 Learning Plane 的高质量数据。

例如：

> “我不是让你全部重做，只改第三天。”

当前行为：

```text
Interrupt Resolver
→ REFINE
→ 只重规划 Day 3
```

学习行为：

```text
Correction Signal
↓
Experience
“局部约束变化优先做最小影响重规划”
↓
多次验证
↓
MinimalDiffReplanSkill
```

这可以成为项目后续很有辨识度的能力：

> **Correction-driven Experience Learning**

---

# 七、Context Engine 应正式从 Memory 系统中独立出来

Memory 解决：

> 系统存了什么。

Context Engine 解决：

> 这一轮模型应该看到什么。

当前项目过去出现的很多问题：

- 旧话题污染
- social residue 过强
- task anchor 丢失
- continuation 失败
- 上下文越积越乱

本质上不仅是 Memory 问题，也是 Context Selection 问题。

建议 Context Engine 统一构建：

```text
Current User Input
Task Anchor
Current Step / Open Loop
Relevant Short-term State
Relevant Memory
Relevant Experience
Relevant Skill
Grounding Facts
Persona Context
```

必须有明确优先级和 Context Budget。

禁止继续采用：

```text
全部历史
+
全部 Memory
+
全部 Persona
+
全部 Summary
```

无差别塞入模型。

---

# 八、Memory 系统的重新定位

原有“五层记忆”不需要删除。

建议把它重新定义为：

> Knowledge & Learning System 中的 Memory Governance 子系统

并与以下内容分离：

- State
- Experience
- Skill
- Artifact
- Event Log

建议未来继续保持：

```text
Event Log
Short-term State
Session Summary
Task Memory
Long-term Memory
Persona Private Memory
Global High-authority Memory
```

但 Experience 与 Skill 不再强行归入“记忆”。

---

# 九、微服务与分布式：可以融入，但按边界拆

本项目可以继续服务化，但原则调整为：

> **按资源边界、生命周期边界、故障边界拆，不按代码目录拆。**

## 核心 Runtime 建议保持集中

```text
Agent Runtime
├─ Task Manager
├─ State Manager
├─ Planner
├─ Interrupt Resolver
└─ Context Coordinator
```

这些高度耦合，不建议为了“微服务”标签拆开。

## 天然适合服务化的组件

```text
Ollama / LLM Service
ASR Service
TTS Service
Embedding / Rerank Service
MCP Server
External Search Service
```

原因：

- GPU/CPU 资源独立
- 生命周期独立
- 可单独升级
- 故障可隔离
- 可独立迁移到另一台机器

因此本项目最终可成为：

> 单机部署的小型分布式 Personal Agent System

即使所有服务初期仍运行在同一台电脑。

---

# 十、Gateway 需要拆成两个概念

## 1. Interaction Gateway

面向：

- 手机
- PC
- Web
- 微信
- 语音
- 外设

统一把输入送入 Agent Runtime。

Gateway 不等于公网入口，可以运行在：

- localhost
- 局域网
- Private VPN
- 私有网络

因此：

> 本地部署与远程访问不冲突。

---

## 2. External Capability Gateway

负责所有出网能力：

```text
Agent
↓
Privacy / Policy Check
↓
Data Minimization
↓
Sanitization
↓
External Gateway
↓
Web Search / Cloud LLM / Public API
```

示例：

```text
私人日记 + 健康记录
↓
Local LLM
↓
提取非敏感搜索词
↓
Web Search
```

外部只看到：

```text
公开搜索 Query
```

而不是完整私人上下文。

---

# 十一、模型体系从“双模型切换”升级为 Model Runtime

过去：

```text
4B
VS
8B
```

后来：

```text
Local
VS
Cloud
```

未来：

```text
Model Router
```

综合考虑：

- Task Difficulty
- Privacy Level
- Latency
- Cost
- Context Size
- Availability
- Reasoning Budget

决定：

- Provider
- Model
- Reasoning Tier
- Context Budget
- Cloud Allowed / Denied

例如：

```text
Private + Simple
→ Local Lite

Private + Hard
→ Strong Local

Public + Hard
→ Frontier Cloud

Cloud Failure
→ Local Fallback
```

Qwen、GLM、Claude、GPT、Gemini、Fable 等都应被视为：

> Model Provider

而不是系统本体。

---

# 十二、Reasoning Budget 应成为正式运行参数

未来不应只做：

```text
模型 A / 模型 B
```

而是：

```text
lite
standard
strong_local
frontier_external
```

或：

```text
effort = low / medium / high
```

Model Runtime 需要决定：

```text
Which Model?
How Much Reasoning?
How Much Context?
How Much Time?
```

---

# 十三、外部 Agent / 模型体系的可吸收机制

## OpenClaw

吸收：

- Gateway
- Channel
- Session
- Provider abstraction
- Tool Policy
- Control Plane

---

## Hermes

吸收：

- Memory / Skill 分离
- Experience Learning
- Skill Candidate
- Skill Curator
- Skill Lifecycle

---

## Deep Agents

吸收：

- Planning
- Durable Execution
- Checkpoint
- Resume
- Context Offloading
- Subagent
- HITL

---

## Claude / Anthropic

吸收：

- Context Engineering
- Skill 按需加载
- Tool Schema / Tool Description 质量治理

核心启发：

> Context 是预算，不是仓库。

---

## OpenAI / ChatGPT

吸收：

- Tracing
- Guardrail
- Approval
- Agent-as-Tool
- Handoff
- Eval

建议明确区分：

```text
Agent-as-Tool
主 Agent 保留控制权

Handoff
前台所有权交给另一个 Agent
```

---

## Gemini

吸收：

- Multimodal Perception
- Computer Use
- Observe → Reason → Act → Observe
- Persistent Personal Agent
- Multi-endpoint

适合未来：

- 手机
- 摄像头
- 桌面环境
- Live2D
- 外设
- Computer Use

---

## GLM

吸收：

- Strong Local Model
- Private Deployment
- Long-horizon Agent
- Reasoning Budget
- Provider Independence

---

## Fable 系高能力模型

吸收：

- Long-horizon Autonomy
- Self Verification
- 长任务自检查

执行模式：

```text
Plan
↓
Execute
↓
Verify
↓
Repair / Replan
↓
Commit
```

---

# 十四、Tool 不再只是函数，而是 Capability Contract

未来 Tool 建议统一定义：

```text
Tool Contract
├─ capability
├─ input_schema
├─ output_schema
├─ privacy_level
├─ risk_level
├─ timeout
├─ retry_policy
├─ idempotency
├─ requires_approval
└─ observability
```

例如：

### Web Search

```text
risk = low
retry = yes
privacy = public
approval = no
```

### Send Email

```text
risk = medium/high
retry = carefully
approval = yes
```

因此 ToolBus 的核心职责是：

> 能力治理

MCP 只是：

> ToolBus 的一种外部协议适配方式

---

# 十五、Trace 应成为一等公民

每个用户请求 / Task 都建议拥有：

```text
trace_id
```

完整链路：

```text
Input
↓
Classification
↓
Interrupt
↓
Context Build
↓
Model Route
↓
Model Call
↓
Tool Call
↓
Tool Result
↓
Replan
↓
Memory Write
↓
Experience Extract
↓
Response
```

以后问题定位从：

> Agent 答错了。

升级为：

```text
Context 错？
Router 错？
Model 错？
Tool 错？
Memory 错？
Skill 错？
```

这与原有 RAG Harness 的分层诊断思想一致。

---

# 十六、Learning Plane 默认异步执行

Experience / Skill Learning 不应阻塞用户回复。

正确：

```text
Agent Response
├────→ User
└────→ Background Worker
          ├─ Trace Analysis
          ├─ Experience Extraction
          └─ Skill Candidate
```

不建议：

```text
回答
↓
分析轨迹
↓
生成 Skill
↓
更新 Skill
↓
再回复用户
```

---

# 十七、Companion Endpoint 路线保持不变，并进一步强化

本项目未来可以拥有：

- 手机
- PC
- Web
- Live2D
- 外部硬件
- 麦克风 / 扬声器
- Companion Device

但：

```text
Endpoint ≠ Main Brain
```

必须继续保持：

- 主人格在 Resident Runtime
- 主记忆在核心系统
- 高裁决权在核心系统
- Endpoint 只做交互、显示、有限动作与必要缓存

最终可以形成：

```text
Local Resident Runtime
↓
Private Network
↓
Phone / PC / Device
```

远程使用不意味着 Agent 必须裸露在公网。

---

# 十八、语音系统的新升级方向

原来：

```text
Persona
↓
LLM
↓
Text
↓
TTS
```

未来：

```text
Persona State
      │
      ├─ persona_id
      ├─ emotion
      ├─ intensity
      ├─ pace
      ├─ voice_id
      └─ voice_style
      │
      ▼
Voice Renderer
      │
      ▼
TTS Provider
```

即：

```text
LLM
负责“说什么”

Persona Renderer
负责“怎么表达”

Voice Renderer
负责“怎么说出来”

TTS Engine
负责“实际生成声音”
```

因此：

> Persona ≠ Reasoning ≠ Voice

三者应彻底解耦。

---

# 十九、VoxCPM2 建议正式进入 TTS Provider 规划

状态建议标记为：

```text
VoxCPM2 TTS Provider

Architecture: Planned / Interface Reserved
Integration: Pending
Production Default: No
Hardware Optimization: Pending GPU Upgrade
```

当前先设计：

- TTSProvider Interface
- VoiceProfile Schema
- Voice Renderer
- Streaming Audio Contract
- Device Config

接口建议支持：

```text
text
voice_id
emotion
pace
style_prompt
streaming
device
```

未来：

```text
TTS Router
├─ CurrentTTSProvider
├─ VoxCPM2Provider
└─ FutureTTSProvider
```

---

# 二十、Model Runtime 应加入 Compute Scheduler

未来完整模型运行层：

```text
Model Runtime
│
├─ LLM Runtime
├─ ASR Runtime
├─ TTS Runtime
└─ Compute Scheduler
    ├─ GPU Device
    ├─ VRAM Budget
    ├─ Priority
    └─ Residency Policy
```

原因：

本项目未来存在三类主要 GPU Workload：

```text
Perception
ASR

Cognition
LLM

Expression
TTS / VoxCPM2
```

对于单用户系统，它们天然存在：

```text
听
→
想
→
说
```

的时间错峰，因此优先利用 GPU Resource Scheduling，而不是简单要求所有模型永久同时满载。

---

# 二十一、未来硬件需求判断

本轮讨论中的工程规划值：

## 当前 8~12GB VRAM

适合：

- 开发
- 4B / 8B 模型
- ASR / TTS 轮换
- Runtime / Control / Trace 架构验证

不适合作为完整终局服务器。

---

## 24GB VRAM

适合：

- 完整系统可运行
- 8B 较舒服
- 14B 可做
- ASR / TTS / LLM 需要调度

---

## 32GB VRAM

建议作为未来单卡主目标。

适合：

- 8B / 14B Strong Local
- VoxCPM2
- Whisper
- Embedding / Rerank
- 完整 Resident Runtime

仍建议保留 Scheduler。

---

## 48GB VRAM

适合高功率终局：

- 14B / 32B Strong Local
- VoxCPM2
- Streaming ASR
- Embedding / Rerank
- 更高并行度
- Subagent
- 更长 Context

---

## RAM

建议：

```text
64GB 最低合理目标
128GB 推荐
```

用于：

- 多服务
- 模型加载缓存
- CPU Offload
- PostgreSQL / Redis
- 向量索引
- Docker
- Background Worker

---

## CPU

现代高端 12~16 核桌面 CPU 基本足够。

当前阶段不需要为了 Agent 强行上 Threadripper。

---

## Storage

建议：

```text
4TB NVMe 起
```

未来主要用于：

- 模型
- Audio
- Voice Dataset
- LoRA
- Transcript
- Trace
- Artifact
- Checkpoint
- Docker Image

---

# 二十二、建议的长期硬件目标

## 第一阶段 Personal AI Server

```text
GPU: 32GB VRAM
RAM: 128GB
CPU: 16-core high-performance desktop class
Storage: 4TB NVMe
Network: 2.5GbE
OS: Linux
```

适合作为：

```text
Resident Runtime
├─ Agent Runtime
├─ PostgreSQL
├─ Redis
├─ LLM Runtime
├─ Whisper
├─ VoxCPM2
├─ Embedding
├─ MCP / Tool Services
├─ Trace
└─ Background Learning Worker
```

---

## 后期高功率终局

当项目进入：

```text
32B Local Strong Brain
+
Realtime Voice
+
Computer Use
+
Multimodal
+
Subagents
```

再考虑：

```text
48GB+ VRAM
或
双 GPU
```

---

# 二十三、本次对既有文档的建议革新

## 1. 《本地个人AI助手项目总企划》

新增 / 升级：

- 项目正式定义为 Local-first Resident Personal Agent Runtime
- 四大 Plane
- Context Engine
- Learning Plane
- Trust Plane
- Model Runtime
- Compute Scheduler
- Correction-driven Learning

---

## 2. 《技术蓝图与文件架构专项》

新增目录建议：

```text
app/
├─ resident_runtime/
├─ control/
├─ execution/
├─ context/
├─ learning/
├─ trust/
├─ model_runtime/
├─ toolbus/
├─ gateways/
├─ observability/
└─ endpoints/
```

---

## 3. 《项目进展与控制面》

新增：

- Interrupt Resolver
- Minimal-Diff Replanning
- Task Version
- Checkpoint
- Context Budget
- Trace ID

---

## 4. 《训练与数据路线专项》

新增训练 / 数据来源：

- Correction traces
- Interrupt / Resume
- Experience candidates
- Skill candidates
- Tool approval traces
- Context selection traces

强调：

> 优先用于治理、Eval、Skill 学习，不急于直接微调模型。

---

## 5. 《Companion Endpoint / External Device Extension》

补充：

- Private Network Access
- Interaction Gateway
- Endpoint Auth
- Device Capability Contract
- Remote but Local-first

---

## 6. 语音专项

新增：

- Voice Renderer
- TTSProvider
- VoxCPM2Provider 预留
- Voice Profile
- Streaming Audio Contract
- GPU Device Config

---

# 二十四、下一阶段建议优先级

本次讨论后，不建议立刻同时落地所有能力。

建议近期真正推进：

### P0

```text
Context Engine / Context Budget
```

解决当前系统真正的上下文选择问题。

### P0

```text
Trace / Observability
```

让后续所有 Agent 行为可诊断。

### P0

```text
Tool Policy / Approval Contract
```

为工具层提前冻结治理接口。

### P1

```text
Interrupt Resolver
+
Minimal-Diff Replanning
```

把现有打断机制正式工程化。

### P1

```text
Model Runtime
+
Provider Interface
+
Reasoning Budget
```

为未来 Qwen / GLM / Cloud Model 做统一抽象。

### P1

```text
TTSProvider
+
Voice Renderer
+
VoxCPM2 Interface
```

先冻结接口，不急于当前硬件生产部署。

### P2

```text
Experience Extractor
+
Skill Candidate
```

先从 Trace 数据开始积累，不急于自动改生产 Skill。

### P2

```text
Selective Service Split
```

逐步拆：

- LLM
- ASR
- TTS
- MCP

但不拆 Agent Runtime 内部高度耦合部分。

---

# 二十五、本次架构革新的最终概括

过去：

```text
Chatbot
↓
Agent
```

随后：

```text
Agent
↓
Controlled Agent System
```

现在：

```text
Controlled Agent System
↓
Resident Personal Agent Runtime
```

项目未来最有辨识度的四个方向：

> **Local-first Privacy Routing**

> **Interrupt-driven Minimal-Diff Replanning**

> **Correction-driven Experience Learning**

> **Resident Multi-endpoint Personal Agent**

这四点应逐步成为项目对外描述、内部架构和后续开发路线的共同主线。

---

# 二十六、本补丁的工程原则

本次升版不要求立刻实现所有模块。

核心原则调整为：

> **明确会来的能力，先冻结稳定抽象边界；真正有资源需求时，再替换 Provider、Deployment 或 Service。**

因此：

- 现在不需要立刻上 VoxCPM2 常驻；
- 不需要立刻拆十几个微服务；
- 不需要立刻引入多个云端模型；
- 不需要立刻做 Skill 自动进化；

但应提前把：

- Runtime
- Provider
- Contract
- Policy
- Trace
- Checkpoint
- Privacy Boundary

设计正确。

后续换显卡、换模型、加第二台服务器、增加手机或外设，都应尽量只影响 Provider 与 Deployment，而不重构 Agent 核心。
