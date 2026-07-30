# Phase 0 Git 基线与来源核对

> 建立日期：2026-07-27
> 远端补充审计：2026-07-28
> 正式源码目录：`F:\assistant\my_assistant_baseline`
> 基线版本：`0.4.0a0`
> 基线分支：`main`
> 完成 Tag：`v0.4.0a0`

## 1. 基线结论

从本基线开始，`F:\assistant\my_assistant_baseline` 是项目唯一工程事实源。历史 ZIP、patch、diff 和阶段说明仅作为可恢复证据，不再承担版本管理职责。

当前 Git 历史采用“提取后的新基线”：

- 不伪造已丢失的旧 Git 历史；
- 不把当前目录声称为远端 commit 的逐字节副本；
- 用首个本地 commit 冻结已经测试通过、完成治理的源码；
- 用带说明的 Tag 固定 Phase 0 完成状态；
- 将旧 GitHub 仓库记录为归档来源，不把它直接设成可误推送的 `origin`。

`v0.4.0a0` 已经冻结，不因后续来源审计而移动。2026-07-28 的远端核验作为 Tag 之后的补充审计提交保存。

## 2. 远端来源锚点

归档来源：

```text
https://github.com/FYC20021020/assistance.git
```

GitHub 插件与 Git 直连在 2026-07-28 共同确认：

| 项目 | 值 |
|---|---|
| 默认分支 | `main` |
| 远端 `main` commit | `6088ed07a18cc05e4ba3fe168a3c14c24e12049c` |
| 远端根 tree | `b1297aeed72755ff36f82b6e773e51af8118f0bf` |
| 远端项目子树 | `91378a9be747cee76c91cb50f01de394b31706b0` |
| 本地 Phase 0 commit | `f9aff29e70ecde7cff3a8c3a5e886f6f6a0aac31` |
| 本地 Phase 0 tree | `f4597033f695076217db89f8c63d8bc0bcd4e201` |

远端仓库只有两个历史 commit：

```text
2267da72b741f679759aee908ddfcfe52eda5c48
Add assistant project code and documentation

6088ed07a18cc05e4ba3fe168a3c14c24e12049c
Add Resident Personal Agent Runtime architecture upgrade patch
```

第二个 commit 只在仓库根目录新增：

```text
项目补丁_Resident_Personal_Agent_Runtime_架构升版_2026-07-20.md
```

`my_assistant_baseline/` 项目子树在两个远端 commit 之间完全相同。因此，远端项目代码的真实来源版本是首个 commit 中的项目子树，最新 commit 只补充了根目录架构文档。

## 3. 远端与本地文件级核对

核对对象：

```text
remote: archive-upstream/main:my_assistant_baseline
local:  v0.4.0a0
```

核对方法是比较 Git tree 中每个路径对应的 blob SHA，不依赖文件修改时间，也不通过 ZIP 名称推断版本。

| 分类 | 数量 | 含义 |
|---|---:|---|
| 远端项目文件 | 286 | 远端 `my_assistant_baseline/` 子树全部文件 |
| 本地 Tag 文件 | 192 | `v0.4.0a0` 冻结的全部文件 |
| 同路径且内容相同 | 178 | Git blob SHA 完全一致 |
| 同路径但内容变化 | 7 | Phase 0 治理或版本更新 |
| 远端独有 | 101 | 运行数据、旧补丁、旧说明和临时文件 |
| 本地 Tag 独有 | 7 | Phase 0 正式治理文档和 Git 规范 |

7 个内容变化文件：

```text
.env.example
.gitignore
backend/app/config.py
docs/phase0_plan.md
docs/roadmap.md
pyproject.toml
README.md
```

7 个本地 Tag 独有文件：

```text
.gitattributes
CHANGELOG.md
docs/architecture.md
docs/golden_scenarios.md
docs/implementation_status.md
docs/phase0_git_baseline.md
docs/runtime_kernel_baseline.md
```

101 个远端独有文件按职责分为：

| 分类 | 数量 | 处理结论 |
|---|---:|---|
| `backend/data/` 运行数据 | 21 | 不应进入正式源码或新 Git 基线 |
| 旧 `docs/` 架构与 P3 补丁说明 | 11 | 已归档或由当前文档替代 |
| 测试临时文件 | 2 | 一个空测试文件和一个 `.bak` |
| 根目录补丁、diff、说明和临时脚本 | 67 | 已归档，不回填正式源码 |

最关键的应用代码核对结果：

| 范围 | 远端 | 本地 | 完全相同 | 内容变化 | 远端缺失于本地 |
|---|---:|---:|---:|---:|---:|
| `backend/app/` | 76 | 76 | 75 | 1 | 0 |

唯一变化的应用代码文件是 `backend/app/config.py`，变化来自 Phase 0 的正式版本号统一。远端没有任何 `backend/app/` 模块在本地丢失。

此前使用“目前最优”ZIP 得出的 12 个变化文件中，以下 5 个文件现已由真实远端 Git tree 证明与本地 Tag 完全一致：

```text
backend/app/control/context_binding.py
backend/app/core/orchestrator.py
backend/app/core/session_state.py
backend/app/models/router.py
backend/app/runtime/turn_runner.py
```

这说明保留 ZIP 适合作为恢复证据，但不能替代远端 Git tree 作为版本事实。

## 4. 本地快照辅助证据

治理前保留的最接近当前源码的快照：

```text
F:\assistant\archive\phase0_2026-07-25\workspace-snapshots\my_assistant_baseline目前最优.zip
```

快照 SHA-256：

```text
B554D073526AD4F0E4C869DB0A7805C6D77FD82A929130C5D9445A8237249856
```

按 `.gitignore` 语义排除缓存、运行数据和本地环境后，旧 ZIP 对比结果为：

| 分类 | 数量 |
|---|---:|
| 同路径文件 | 183 |
| 内容完全相同 | 171 |
| 内容已变化 | 12 |
| 当前新增 | 9 |
| 快照独有 | 79 |

该结果保留为治理前的辅助证据。远端 Git blob 核对是更高优先级的来源事实。

原先残留的测试 `.bak` 已移入：

```text
F:\assistant\archive\phase0_2026-07-25\project-root-legacy\stray
```

## 5. 测试证据

建立基线前的验证结果：

```text
Python 3.11.15
Golden selection: 26 passed
Full suite: 180 passed
```

测试未要求外部模型在线，临时文件使用项目内 `.runtime_data`，且该目录不进入 Git。

## 6. Git 与分支规则

当前最小策略：

```text
main
feature/turn-trace
feature/context-engine
feature/resident-runtime
feature/toolbus
```

规则：

- `main` 始终保持可测试、可回退；
- 新工作使用 `feature/*` 分支；
- 暂不建立长期 `develop` 分支；
- 不提交 `.runtime_data`、本地模型数据、音频、transcript、snapshot、缓存或 `.env`；
- 旧 GitHub 仓库仅作为 `archive-upstream` 来源记录，未经专门迁移决策不得向其推送当前新历史；
- 新正式远端建立后再配置 `origin`。

## 7. 恢复与复核

查看 Phase 0 基线：

```bash
git show --stat v0.4.0a0
git status
```

恢复源码时应从 Tag 新建分支，不应解压历史 ZIP 覆盖当前目录：

```bash
git switch -c recovery/phase0 v0.4.0a0
```

复现远端核验：

```bash
git fetch --no-tags archive-upstream main:refs/remotes/archive-upstream/main
git rev-parse archive-upstream/main^{tree}
git rev-parse archive-upstream/main:my_assistant_baseline
git diff --stat archive-upstream/main:my_assistant_baseline v0.4.0a0
```

远端复核是来源审计补充，不改变 `v0.4.0a0` 已冻结的本地文件内容，也不表示当前新历史应当推送到旧远端。
