# Obsidian 知识层集成边界

> 更新日期：2026-07-28
> 文档状态：目标边界与渐进接入规范

## 1. 决策

Assistant 工程和 Obsidian Vault 保持物理分离，不互相嵌套，也不共享 Git 历史。

当前本机绑定：

```text
Assistant 工程：
F:\assistant\my_assistant_baseline

Canonical Vault：
E:\Obsidian-Vaults\个人知识系统

实验 Vault：
E:\Obsidian-Vaults\Obsidian Vault
```

`个人知识系统` 是正式长期知识空间。`Obsidian Vault` 暂时只作为实验空间，不参与 Assistant 的正式检索和写入。

物理分离不是障碍，而是正式架构边界：

```text
Assistant Repository
        │
        │ KnowledgePort / ObsidianAdapter
        ▼
Personal Knowledge Vault
```

## 2. 职责与事实源

| 数据类型 | 正式事实源 | 说明 |
|---|---|---|
| Session、Task、Turn、Checkpoint | Runtime Store | 高频结构化运行状态 |
| TurnTrace、ToolCall、Memory Candidate | Runtime Store | 需要版本、事务、恢复和审计 |
| 原始 Transcript、Event | Runtime Store / 本地文件 | 不默认写入 Vault |
| 项目文档、ADR、研究笔记 | Obsidian | 人类可读、可链接、可编辑 |
| 人格正式设定、小说正史 | Obsidian | 核心事实修改需要明确授权 |
| 人工整理的知识、技能、自我模型 | Obsidian | 使用 Properties 和稳定 ID |
| 关系图索引 | 可选 Neo4j | 派生数据，必须可重建 |

Obsidian 不替代 MemoryManager、Context Engine、SessionState 或 Checkpoint。Runtime Store 也不替代 Obsidian 对长期知识的人工编辑能力。

## 3. 当前实现事实

当前项目尚未接入 Obsidian。

现有持久化主要是：

```text
Memory      → memory_records.jsonl
Transcript  → transcripts.jsonl
Snapshot    → 独立 JSON
Event Log   → JSONL
```

因此，下面这些能力目前都只是规划：

- `KnowledgePort`；
- `ObsidianAdapter`；
- Vault 增量索引；
- Vault 读取权限过滤；
- 候选笔记写入；
- SQLite durable runtime store；
- Neo4j 关系索引。

## 4. 配置契约

路径不得硬编码在 Python 业务逻辑中。未来通过本地环境配置：

```env
OBSIDIAN_VAULT_PATH=E:\Obsidian-Vaults\个人知识系统
OBSIDIAN_ACCESS_MODE=read_only
```

仓库中的 `.env.example` 只提供空值或安全默认值：

```env
OBSIDIAN_VAULT_PATH=
OBSIDIAN_ACCESS_MODE=disabled
```

建议支持的访问模式：

| 模式 | 含义 |
|---|---|
| `disabled` | 不访问 Vault |
| `read_only` | 只读取明确选择的知识 |
| `candidate_write` | 只能创建候选笔记 |
| `controlled_write` | 经 ToolBus 权限和用户授权修改正式笔记 |

第一版只能使用 `disabled` 或 `read_only`。

## 5. Context 接入规则

Obsidian 内容不得默认进入每一轮 Prompt。只有明确需要项目知识、人格设定、小说资料或长期知识时才调用。

目标链路：

```text
TurnContract
→ Knowledge Query
→ KnowledgePort
→ ObsidianAdapter
→ domain / status / authority filter
→ selected excerpts
→ ContextBundle
→ TurnTrace
```

每个返回项至少包含：

```text
source_id
source_path
source_type
domain
status
authority
version
selected_reason
content_hash
```

禁止：

- 每轮扫描整个 Vault；
- 把搜索相似度当成事实权威；
- 默认读取所有人格、小说和私人记忆；
- 将草稿或归档内容当作当前正式结论；
- 让 Persona 绕过 Context Engine 直接读取 Vault。

## 6. 写入与同步规则

不建设双向实时同步。

第一阶段只读。后续写入必须经过：

```text
Agent Output
→ Candidate Note
→ Schema Validation
→ Conflict / Supersedes Check
→ Human Review
→ Promote
→ Index Refresh
```

允许较早自动生成：

- 运行报告；
- 项目草稿；
- 候选摘要；
- 待审核技能；
- 待审核长期记忆。

仍需明确授权：

- 用户稳定偏好；
- 人格核心设定；
- 小说世界规则和正史；
- 关键项目决策；
- 删除、覆盖或归档正式知识。

## 7. Codex 协作边界

Codex 可以在获准的多根工作区中同时读取 Assistant 和 Vault，但任务上下文不应自动合并全部内容。

默认规则：

| 任务类型 | Assistant | Vault |
|---|---|---|
| Runtime 开发 | 可读写 | 默认只读 |
| 项目知识分析 | 可读 | 按需读取 |
| Vault 整理 | 只读参考 | 可读写 |
| 人格、偏好、长期记忆修改 | 不改运行代码 | 需要明确授权 |
| 跨边界任务 | 分别修改和验证 | 不制造双重事实源 |

Assistant 任务不得因为能够访问 Vault 就默认批量读取或修改；Vault 任务也不得绕过测试直接修改 Runtime 行为。

## 8. 阶段落点

### Phase 1：TurnTrace

不接入 Obsidian。只为未来知识选择预留来源引用。

### Phase 2：Context Engine

冻结 `KnowledgePort` 和 Knowledge Item 元数据。Context Engine 验收后，增加一个隔离的只读 Obsidian 垂直切片。

### Phase 3–4：Unified Lifecycle / Resident Runtime

将需要可靠恢复的运行状态逐步迁移到 SQLite。Obsidian 不保存当前 Session、Task 和 Checkpoint。

### Phase 6：ToolBus

增加候选笔记写入工具，默认风险模式为 `candidate_write`。

### Phase 8：Experience → Policy → Skill

建立候选知识、技能和记忆的审核与晋升链。

### Phase 9 / Research

只有真实多跳关系查询证明普通检索不足时，才评估 Neo4j。Neo4j 必须能从 Runtime Store 和 Vault 重建。

## 9. 明确不做

- 不把 Vault 复制进 Assistant 仓库；
- 不把 Assistant 代码放进 Vault；
- 不使用 Git submodule 绑定两者；
- 不用目录链接伪装成单一仓库；
- 不要求 Obsidian GUI 必须打开才能运行 Assistant；
- 不同时维护两个正式 Vault；
- 不在 Phase 1 引入 Obsidian、SQLite 迁移或 Neo4j；
- 不让 Neo4j、向量索引或缓存成为不可恢复的唯一事实源。

