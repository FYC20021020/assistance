# Changelog

本项目从 `0.4.0a0` 开始使用统一版本口径。此前散落的 `P2/P3`、`Step A/B/C`、`3.8.x/3.9.x` 和 patch 名称保留为历史记录，不再作为正式发布版本。

## Unreleased

### Engineering governance

- 建立提取后的可信 Git 基线，使用 `main` 作为正式基线分支；
- 创建 Phase 0 完成 Tag `v0.4.0a0`；
- 记录旧 GitHub `main@6088ed07a18cc05e4ba3fe168a3c14c24e12049c` 作为上游来源锚点；
- 通过 GitHub 插件与 Git fetch 补完远端文件树审计，记录远端根 tree、项目子树和本地 Phase 0 tree；
- 完成远端项目子树与 `v0.4.0a0` 的 Git blob 文件级核对：178 个相同、7 个变化、101 个远端独有、7 个本地独有；
- 确认 `backend/app/` 不存在模块遗漏：两侧均为 76 个文件，75 个完全相同，唯一变化为版本配置；
- 对当前源码与治理前“目前最优”快照执行 SHA-256 文件级核对；
- 将残留测试 `.bak` 移入可恢复归档；
- 明确旧仓库只作为 `archive-upstream`，当前新历史不得误推送覆盖旧仓库。

### Documentation

- 新增 `pub-local-jarvis × 智慧触达` 主动感知与主动决策整合设计；
- 冻结 `Authority Fact → Evidence Ledger → Belief State → Derived Classification` 边界；
- 补充 CandidateAction、GateResult、OutcomeObservation、主动程度分级和延迟反馈语义；
- 增加课程场景端到端示例，明确未经授权不得从场景识别直接进入自动记录；
- 新增 `pub-local-jarvis` 外部参考实现评估，记录审阅快照、代码证据、适用边界和阶段映射；
- 将 Native Runtime 隔离、感知/对话上下文隔离、`KEEP_SILENT`、场景迟滞和 durable session 纳入目标架构；
- 明确 transient Event Bus 不替代 TurnTrace/TaskTrace，感知模型只提交 Evidence，不直接修改持久状态；
- 为 Phase 1 TurnTrace 预留 initiative、candidate action、gate 和 outcome 可空字段，不改变当前 `/chat` 行为；
- 将 InitiativePolicy、Native Model Worker Boundary 标记为 `PLANNED`，持续桌面感知标记为 `RESEARCH`；
- 冻结 Assistant 与 `个人知识系统` Vault 的物理分离和 KnowledgePort 边界；
- 新增 Obsidian 只读、候选写入、正式写入的权限阶段和 Codex 跨目录协作规则；
- 明确当前 JSONL/JSON 持久化事实、后续 SQLite durable store 落点，以及 Neo4j 仅作为可重建研究索引；
- 将 `ArtifactRef / EvidenceItem` 纳入 Runtime Kernel 核心契约；
- 明确模型、工具和未来 Worker 优先产出结构化 Artifact，由程序负责校验和汇合；
- 将 Context 定义为按轮动态编译的 `ContextBundle`，补充 included/omitted blocks、token budget、source refs 和 context hash；
- 在 Phase 0 增加 Golden Scenarios 与结构化结果保真验证；
- 明确先建设确定性 fan-out/fan-in Worker Runtime，再评估自主 Multi-Agent；
- 补充外部任务组织与巨型 Prompt 案例的适用边界。
- 新增 Runtime Kernel 事实基线，记录 HTTP、SSE、WebSocket、Voice 主链和当前状态修改者；
- 冻结 Phase 0 状态所有权规则和八个 Runtime 核心契约的职责边界；
- 新增 Golden Scenario 矩阵，明确已覆盖、部分覆盖、已知缺口和后续阶段阻塞项。
- 完成 26 项 Golden selection 和 180 项完整测试验证；
- 记录 transcript 开关与 Task Anchor 等短期状态提交耦合的现状，留待统一 Turn Lifecycle 阶段解耦。
- 新增 Phase 0 Git 基线与来源核对文档，明确远端直连限制、本地证据链和后续复核方式。

## 0.4.0a0 — 2026-07-25

### Engineering governance

- 将项目重新定位为 Local-first Personal Agent Runtime 原型；
- 建立唯一 Roadmap 和 Phase 0 执行计划；
- 新增当前架构与实现状态矩阵；
- 重写 README，使实现状态与代码一致；
- 统一包版本和运行时版本；
- 将历史 ZIP、patch、diff、补丁说明和旧 P3 文档移入可恢复归档；
- 清理可再生 Python/pytest 缓存；
- 保留 `.runtime_data` 中的真实本地运行数据；
- 冻结 180 tests passed 作为治理基线。

### Runtime behavior

- 本阶段未主动修改模型路由、Context、Persona、Memory、Voice 或回答策略。

### Known limitations

- 原始 Git 元数据未随本地源码保留，因此 `v0.4.0a0` 是提取后的首个可信基线，不伪造旧历史；
- 创建 Tag 时 GitHub `main` 文件树因网络不可达而待独立复核；该限制已在 2026-07-28 的 Unreleased 补充审计中解除。
