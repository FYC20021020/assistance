# 实现状态矩阵

> 更新日期：2026-07-29

## 状态定义

| 状态 | 定义 |
|---|---|
| `IMPLEMENTED` | 已进入主链，并有测试或运行证据 |
| `EXPERIMENTAL` | 已有实现，边界或稳定性尚未冻结 |
| `PLANNED` | 已进入正式路线，但尚未实现 |
| `RESEARCH` | 候选方向，不构成当前交付承诺 |
| `DEPRECATED` | 只保留兼容或历史用途 |

## 能力矩阵

| 能力 | 状态 | 证据/说明 | 下一步 |
|---|---|---|---|
| FastAPI HTTP Gateway | `IMPLEMENTED` | health、status、chat、session、memory API | 逐步缩减 runtime glue |
| WebSocket Chat | `IMPLEMENTED` | `/ws/chat` 与对应测试 | 统一 Turn Lifecycle |
| Streaming Chat | `IMPLEMENTED` | `/chat/stream` 与对应测试 | 接入统一 Trace |
| Turn Classification | `IMPLEMENTED` | `control/turn_classifier.py` | Trace 分类理由 |
| Continuation | `IMPLEMENTED` | continuation 与 follow-up 测试 | 纳入 ContextBundle |
| Topic Hygiene | `IMPLEMENTED` | topic hygiene 模块与回归测试 | 统一状态所有权 |
| Grounding | `IMPLEMENTED` | grounding builder 与测试 | 扩充事实源和 Trace |
| Reply/Persona Guard | `IMPLEMENTED` | guards 与测试 | 统一 GuardResult |
| TurnContract | `EXPERIMENTAL` | 已进入分类和路由链 | Phase 0 冻结 v2 语义 |
| TurnRunner | `EXPERIMENTAL` | HTTP/Voice 主链使用 | 收束职责，不重复实现 |
| StateReducer | `EXPERIMENTAL` | 已负责部分 route/contract 更新 | 收紧 SessionState 修改权 |
| SessionState | `IMPLEMENTED` | task、topic、social、referent 等状态 | 定义 checkpoint 边界 |
| Task Anchor | `IMPLEMENTED` | 多组 continuation 回归测试 | 进入 ContextBundle |
| Session Notes | `IMPLEMENTED` | 已用于 recent context 控制 | 进入 ContextBundle |
| 4B/8B Model Routing | `IMPLEMENTED` | `runtime/configs/models.yaml` | 后续纳入 Model Runtime |
| Ollama Adapter | `IMPLEMENTED` | 本地模型调用与测试 | 增加取消/超时治理 |
| Memory Lifecycle | `IMPLEMENTED` | classifier/writer/retriever/cleanup/compactor | 与 Context 选择解耦 |
| File Runtime Store | `IMPLEMENTED` | Memory/Transcript/Event 使用 JSONL，Snapshot 使用 JSON | 后续按 durable data 边界迁移 |
| Transcript Store | `IMPLEMENTED` | session transcript API 与测试 | 关联 trace_id |
| Event Log | `IMPLEMENTED` | request/response 事件记录 | 关联 TurnTrace |
| Snapshot | `IMPLEMENTED` | snapshot store 与测试 | 演进为 checkpoint 基础 |
| STT/ASR | `EXPERIMENTAL` | adapter、pipeline、voice tests | 真实设备与调度验证 |
| TTS | `EXPERIMENTAL` | profiled adapter、WS TTS tests | cancel/barge-in |
| Artifact/Evidence Contract | `PLANNED` | 当前结果分散为文本、event 和模块私有返回值 | Phase 0 冻结语义，Phase 1/6 渐进接入 |
| Evidence Ledger / Belief State | `PLANNED` | 已冻结事实、证据、暂时判断和派生分类边界，当前无统一实现 | Phase 2 冻结 Context 语义，Phase 4 接入 Runtime |
| Context Engine | `PLANNED` | 当前逻辑分散在 Orchestrator | Phase 2 |
| Obsidian Knowledge Adapter | `PLANNED` | Canonical Vault 为 `个人知识系统`，当前没有代码接入 | Context Engine 验收后只读 PoC |
| SQLite Runtime Store | `PLANNED` | 当前没有统一事务化 Runtime Store | Resident Runtime 前后渐进迁移 |
| Obsidian Candidate Write | `RESEARCH` | 依赖 ToolBus、冲突检查和人工审核 | Phase 6/8 |
| Neo4j Graph Index | `RESEARCH` | 当前没有稳定多跳查询收益证据 | 必须可重建并通过独立 Eval |
| TurnTrace | `PLANNED` | 当前只有分散日志/元数据 | Phase 1 |
| Unified Turn Lifecycle | `PLANNED` | 各入口仍有协调差异 | Phase 3 |
| Resident Runtime | `PLANNED` | 尚无 durable task lifecycle | Phase 4 |
| Initiative Policy / KEEP_SILENT | `PLANNED` | 已冻结主动程度、硬门控和静默候选语义，尚无代码 | Phase 4 durable lifecycle 后 |
| Outcome Observation / Delayed Feedback | `PLANNED` | 当前没有统一动作结果、成熟窗口或归因契约 | Phase 8 |
| Compute Scheduler | `PLANNED` | 尚无 GPU 统一队列 | Phase 5 |
| Native Model Worker Boundary | `PLANNED` | `pub-local-jarvis` 已作为参考实现；本项目尚无独立 Worker 协议 | Phase 5 |
| ToolBus | `PLANNED` | 尚无正式工具契约 | Phase 6 |
| Experience/Policy Promotion | `PLANNED` | 依赖 Trace 与反馈 | Phase 8 |
| Skill Promotion | `RESEARCH` | 依赖稳定 ToolBus/Eval | Phase 8 后半 |
| LoRA/MoL | `RESEARCH` | 非核心依赖 | 数据与 Eval 足够后再评估 |
| Deterministic Worker Runtime | `RESEARCH` | 尚无原子任务、结构化产物和程序化汇合链 | ToolBus 稳定后评估 fan-out/fan-in |
| Autonomous Multi-Agent | `RESEARCH` | 当前没有必要，也缺少绩效证据 | Worker Runtime 有真实收益后再评估 |
| GenUI/Avatar | `RESEARCH` | 体验层候选能力 | Endpoint 阶段评估 |
| Desktop Ambient Perception | `RESEARCH` | 持续屏幕/系统音频涉及隐私、功耗、模型和端点工程 | Phase 9 前独立 PoC |

## 当前质量基线

```text
Python: 3.11
Tests: 180 passed
External model required for unit suite: no
Golden selection: 26 passed
```

## 已知治理缺口

- 已建立提取后的本地 Git 基线、`main` 分支和 Phase 0 Tag `v0.4.0a0`；
- 原始 `.git` 未随源码保留，因此没有伪造旧历史；旧 GitHub `main@6088ed0` 仅作为来源锚点；
- 2026-07-28 已通过 GitHub 插件与 Git fetch 完成远端项目子树和 `v0.4.0a0` 的 Git blob 文件级复核；
- 当前源码已与治理前“目前最优”快照完成 SHA-256 文件级核对，详细证据见 `docs/phase0_git_baseline.md`；
- 当前版本统一为 `0.4.0a0`，历史 `3.8.x/3.9.x` 名称只作为 patch 记录；
- 真实 Voice 稳定性不能仅由单元测试推断；
- 当前不存在统一 Artifact/Evidence Schema，不能把未来的程序化汇合描述为已实现；
- 当前 Memory、Transcript、Event 和 Snapshot 仍以 JSONL/JSON 为主，尚未形成 SQLite durable runtime store；
- `个人知识系统` 已确定为 Canonical Vault，但当前代码尚无 KnowledgePort、ObsidianAdapter 或自动同步；
- Context 动态组装已经存在，但 included/omitted blocks、token budget 和 context hash 尚未统一记录；
- Task Anchor、Topic、Social Residue、Referent、Action Plan 和 Session Notes 的提交目前位于 transcript 写入函数内，`enable_transcript=False` 会跳过这些状态更新。
- 当前没有 `PerceptionObservation`、Temporal Stabilizer 或 InitiativePolicy 实现；`pub-local-jarvis` 仅作为外部参考，不构成已实现证据。
- 当前没有 Evidence Ledger、BeliefStateSnapshot、CandidateAction、GateResult 或 OutcomeObservation 实现；智慧触达只提供目标语义参考。
