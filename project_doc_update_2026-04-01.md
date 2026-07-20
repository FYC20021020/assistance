# 本地个人 AI 助手项目文档更新增补（基于 baseline 代码审阅）

版本：2026-04-01  
定位：不是重写总企划，而是把“文档里的规划状态”与“仓库里的真实工程状态”对齐，并给出下一阶段实现模式的重排方案。

---

## 一、这次更新解决什么问题

这次不是继续空谈路线，而是做一件更关键的事：

1. 先把 **my_assistant_baseline** 当前代码基线读清楚；
2. 再把现有几份主文档里已经过时的判断纠正掉；
3. 最后给出“下一步到底怎么做”的实现模式重排，而不是继续按补丁思路硬堆功能。

一句话结论：

**当前仓库已经不再是“只有规划、没有骨架”的状态。它已经进入了“治理型后端内核初步成形，但控制面仍未收稳”的阶段。**

这意味着后续路线要改：

- 不是再把 memory 当成待开始任务；
- 也不是立刻把浏览器 / 系统控制往当前主链里继续塞；
- 而是应该先把控制面、语音流水线和工具接入方式抽象清楚，再进入工具层和更强交互层。

---

## 二、本次代码审阅后的总判断

### 1. 项目真实状态比旧文档写得更靠后

从仓库实际代码看，以下模块已经落地到“可运行的一版”，而不只是文档规划：

- memory classifier / writer / retriever / cleanup / compactor / manager
- `/memory/status`、`/memory/candidates`、`/memory/candidates/review`、`/maintenance/run`
- transcript store 与 `/transcripts/{session_id}`、`DELETE /transcripts/{session_id}`
- session runtime 查询与重置接口
- `STTAdapter`、`TTSAdapter`、`VoiceIngressPolicy`
- `/voice/transcribe`、`/voice/chat`
- `/chat/stream` 的 SSE 流式输出
- `/ws/chat` 的 WebSocket 文本实时总线
- WebSocket 音频 chunk / commit、TTS chunk 事件、开发调试页 `/dev/realtime`
- persona registry、voice profile、模型 YAML 路由、唤醒词别名配置

所以，旧文档里凡是把这些写成“尚未进入实现”的地方，都需要改口。

### 2. 当前最大的短板仍然是控制面，不是功能缺失

虽然模块已经不少，但系统的真实瓶颈仍然符合你前面文档里的核心判断：

- structured continue 还没有形成完全独立、可维护的控制链；
- explain / debug grounding 还没有被做成严格的 facts-only 回答模式；
- persona 限权、task contract、reply guard 虽然已经有了雏形，但仍然分散在多处逻辑里；
- 语音低置信度确认和 cleanup 不是没有，而是“有零件、缺统一流水线”；
- 再继续在当前主文件里补功能，只会把问题越修越黏。

### 3. 下一步最该改的是实现模式，不是总路线

总路线本身没有大错，反而相当稳。真正需要改的是实现方式：

**从“在现有主链上继续打补丁”切到“冻结基线、抽控制面、再做垂直切片”。**

---

## 三、当前工程真实状态（按模块对齐）

| 模块 | 当前代码状态 | 对文档的修正结论 | 成熟度判断 |
|---|---|---|---|
| 运行基线 | `APP_VERSION=0.3.9.1-pre1`，默认 `qwen3:4b` + `qwen3:8b` 双层模型配置 | 不再是纯 8B 单层预设 | 中 |
| 模型路由 | `ModelRouter` 已支持显式主助手触发、fast/main 分层、complexity heuristic、structured carryover | “4B 前台 + 8B 主助手”已进入工程实现，不再只是规划 | 中 |
| 会话状态 | `SessionState` 已拆 persona / dialogue / input 域，并记录低置信度与 handoff 状态 | 控制面分域已经开始，不是零起步 | 中 |
| 任务控制 | `TaskPlanner`、`TaskGuard`、`PersonaGuard` 已存在 | 但仍是雏形，尚未形成统一 turn contract | 偏低到中 |
| 记忆治理 | classifier、writer、retriever、cleanup、compactor、manager 均已存在 | “memory lifecycle” 已经落地第一版 | 中高 |
| transcript / snapshot | transcript store、session runtime 查询/删除接口都已接入 | 文字轨迹层已成立 | 中高 |
| 语音链路 | STT 支持 faster-whisper、置信度分带、second pass；TTS 支持 pyttsx3 / tone_stub 回退；有 voice ingress policy | 语音不是空壳，已经进入“可跑通并可诊断”的阶段 | 中 |
| 实时交互 | `/chat/stream`、`/ws/chat`、`/dev/realtime` 已具备 | 文本流式和 WS 总线已成形 | 中 |
| 自动化测试 | 35 个 pytest 文件通过，覆盖 chat / ws / memory / transcript / tts / voice / routing 等 | 已有较完整回归矩阵雏形 | 中高 |
| 工具层 | `app/tools` 不存在，浏览器/系统控制未正式接入 | 工具仍处于“文档冻结、实现未开” | 低 |
| 多智能体 | 仍然是分层路由系统，不是真正 agent orchestration | 不能把当前状态写成真正 multi-agent | 低 |
| UI / 人像 | 只有 dev realtime 调试页，没有正式产品前台 | UI 仍未进入主实现阶段 | 低 |

---

## 四、现有文档里最需要更新的地方

### 1. README 已经过时

当前 README 里还把以下内容写成“未完成”：

- STT / TTS / transcript store
- 流式语音交互
- 4B / 8B 分层仍偏未来项

这已经不准确。更准确的写法应该是：

- **STT / TTS / transcript / WS 实时总线已经落地第一版；**
- **当前未完成的不是“有没有”，而是“是否已经足够稳定和足够解耦”。**

### 2. 记忆治理文档需要从“待实现”改成“已实现第一版，待补硬化”

你前面的路线文档把 P3/P4 里的记忆治理写得很对，但现在应该加一条现实修正：

- retention policy、candidate capture、manual review、cleanup、compaction、status summary 已经有代码；
- 下一阶段不再是“从零开始做 memory governance”，而是“继续补字段、补审计、补检索链分层、补 review 流程”。

### 3. 技术蓝图要补上“当前最大问题是 main.py 过重”

从代码审阅看，`backend/app/main.py` 已经达到 **2569 行**，它承担了：

- HTTP API
- SSE 流式对话
- WebSocket 文本总线
- WebSocket 音频入口
- ASR 置信度与确认流程
- TTS 事件发送
- session runtime 管理
- transcript / snapshot 辅助逻辑

这说明原文档里“不要继续让 main.py 承担过多逻辑”的判断完全正确，但现在该从原则升级成明确改造任务。

### 4. 训练路线文档要加一条：数据资产底盘已经开始成形

训练路线文档里强调 transcript、route、memory、ASR cleanup 标签要入库，这个方向是对的。现在应补充：

- transcript 已经能写；
- model_alias / model_name / model_tier / route_reason 已经能随 turn 保留；
- audio input / output ref 也已经能挂到记录上；

所以，数据资产不是“以后再说”，而是已经可以从当前链路开始积累了。

---

## 五、当前最核心的结构问题

### 1. 控制面逻辑已经存在，但分散得太开

现在与“控制面”相关的逻辑，已经分布在至少这些地方：

- `core/router.py`
- `models/router.py`
- `core/session_state.py`
- `core/task_planner.py`
- `core/task_guard.py`
- `core/persona_guard.py`
- `core/orchestrator.py`
- `main.py` 中的语音确认、WS turn 执行与最终落盘流程

这会导致一个直接问题：

**同一个行为改动，往往要跨多文件补丁，极易出现“修一处，退两处”。**

这就是你最近那个分支容易出问题的根因之一。

### 2. main.py 已经不适合继续承接新能力

在当前结构下，如果再把浏览器工具、系统控制、更多工作流直接加进 `main.py`，会出现三类连锁问题：

- turn 生命周期进一步变重；
- 语音 / 文本 / 工具状态更难同步；
- 回归测试会越来越依赖主文件的隐式耦合。

所以，下一步绝不能是“直接在现有主链上再接 tools”。

### 3. 语音链路不是没做，而是还没形成统一 Voice Pipeline

当前语音相关能力已经不少：

- STT second pass
- confidence band
- needs confirmation
- voice ingress auto-respond gate
- TTS fallback / metadata / chunk
- WebSocket audio chunk / commit

但这些能力还没有被收束成一个显式的“语音流水线对象”。

也就是说，问题已经不再是“有没有这些功能”，而是：

**谁负责组织这些功能，谁负责输出统一的 turn 级状态。**

### 4. 工具层还没有总线和权限壳

你前面文档里一直强调工具接入要有权限、审计、可回退。这个判断非常对。问题在于：

- 当前仓库还没有 `app/tools/` 主干；
- 也没有统一的 ToolCall schema、tool registry、risk gate；
- 如果现在直接做浏览器或系统控制，只会先把控制面问题再复制一遍到工具层。

---

## 六、下一步要怎么改：实现模式重排

这里是这次更新最关键的结论。

### 新模式：冻结基线 → 抽控制面 → 做垂直切片 → 再接工具

不再建议继续使用“想到哪个功能就在哪一层补一点”的模式。

建议改成下面四步。

### 第一步：冻结当前 baseline 为稳定恢复点

建议把当前代码基线明确当成一个恢复分支，例如：

- `baseline/0.3.9.1-pre1`

这个分支的用途不是继续加功能，而是：

- 作为回退点；
- 保留当前已通过测试的记忆 / transcript / ws / voice 骨架；
- 防止下一轮重构把已有能力全部带崩。

### 第二步：单开控制面重构分支，只做抽离，不做扩功能

建议新开分支，例如：

- `refactor/control-plane-v1`

这个分支只做一件事：

**把控制面从“散落的判断逻辑”抽成显式模块。**

建议新增以下目录：

```text
backend/app/control/
  turn_classifier.py
  continuation.py
  grounding.py
  reply_guard.py
  turn_contract.py
  state_reducer.py
```

建议新增以下运行层目录：

```text
backend/app/runtime/
  turn_runner.py
  ws_turn_runner.py
  audio_turn_runner.py
```

改造后的职责建议是：

- `main.py`：只负责 API / WS 入口和 request -> runner 的转发
- `runtime/*runner.py`：负责回合生命周期推进
- `control/*`：负责模式判断、续写继承、grounding、guard
- `orchestrator.py`：退回成“内容组织与落盘协调者”，不再承担太多入口状态机

### 第三步：把语音收束成 Voice Pipeline v1

建议再开分支：

- `feature/voice-pipeline-v1`

核心不是加更多语音花活，而是把已经有的零件收束成一条明确流水线：

```text
voice input
-> ingress gate
-> stt first pass
-> optional second pass
-> asr normalization / cleanup
-> confidence decision
-> confirmation or ready_for_reply
-> text turn
-> tts synth
-> transcript + media refs
```

建议新增：

```text
backend/app/audio/asr_pipeline.py
backend/app/audio/normalizer.py
backend/app/audio/confirmation.py
backend/app/audio/turn_taking.py
```

这样做的收益是：

- 语音逻辑终于不需要继续散落在 `main.py`；
- 低置信度确认、修正、自动恢复都能统一测；
- 以后接情绪语音、定制音色时，不会再次把主链打乱。

### 第四步：先做 ToolBus v0，再做浏览器 / 系统控制

这一点很重要。

原来的思路里，下一步经常会自然滑向“做浏览器搜索总结 + 系统控制”。这个方向本身没错，但现在的实现顺序应该换一下。

正确顺序是：

1. 先做 `ToolBus v0`
2. 再把具体工具挂进去

建议目录：

```text
backend/app/tools/
  base.py
  registry.py
  permissions.py
  result.py
  audit.py
```

第一批工具不要直接上浏览器自动化和系统动作，先做低风险垂直切片：

- `project_code_search`
- `transcript_search`
- `memory_inspect`
- `doc_writer_markdown`
- `doc_writer_docx`

等 ToolBus、权限、审计、错误回退都稳定后，再做：

- browser read-only search
- system control whitelist

这样更稳，也更符合你文档里“工具先小范围、低风险、可审计”的原则。

---

## 七、重新排序后的阶段路线

### 现在的正确排序

#### P0：文档与代码状态对齐
输出：
- 本增补文档
- README 修订版
- 技术蓝图修订版

#### P1：Control Plane v1 抽离
完成标志：
- structured continue 不再靠散落 heuristic 维持
- grounding 有独立注入模块
- persona/task/reply guard 有统一入口
- `main.py` 明显瘦身

#### P2：Voice Pipeline v1
完成标志：
- second pass / cleanup / confirm / auto-resume 形成单链
- 语音阶段状态可观测
- 语音相关回归测试从接口测试升级到流水线测试

#### P3：ToolBus v0
完成标志：
- 工具调用有统一 schema
- 有 risk gate、audit log、失败回退
- 第一批低风险本地工具可用

#### P4：Browser / System Control v1
完成标志：
- 只读搜索和白名单系统控制进入稳定链路
- transcript、tool log、session state 三方一致

#### P5：控制面稳定后再做模型 A/B
完成标志：
- 4B 前台 / 8B 主助手的对照结果可解释
- 不是“感觉更聪明”，而是具体指标变好

---

## 八、接下来 7–14 天最值得做的具体事项

### 第一组：必须先做

1. 新建 `baseline/0.3.9.1-pre1` 恢复分支。  
2. 修 README，把已实现和未实现重新标清。  
3. 抽出 `control/` 与 `runtime/` 目录，不加新功能，只搬职责。  
4. 给 `structured_continue / grounding / reply_guard` 建单元测试。  
5. 给 `main.py` 做职责瘦身，至少把 WS turn 执行和语音确认逻辑迁出。  

### 第二组：紧跟其后

6. 收束 `asr second pass + confirmation + cleanup` 为统一 pipeline。  
7. 为 voice pipeline 增加阶段事件和统一返回对象。  
8. 把 transcript 中已有字段系统化：`response_mode`、`triggered_by`、`guard_status`、`confirmation_state`。  

### 第三组：控制面稳后再开

9. 搭 `app/tools/` 主干和统一 ToolCallRecord。  
10. 先做 `project_code_search` 与 `doc_writer`，不要直接上浏览器自动化。  
11. Browser / system control 只在 ToolBus 跑稳后再接。  

---

## 九、现在不该优先做什么

基于这次代码审阅，当前不建议优先做：

- 继续在现有 `main.py` 上直接接浏览器和系统控制
- 第二陪伴人格的大规模细化
- Live2D / 人像层主开发
- 真 multi-agent 运行时
- 蒸馏或大规模训练
- 为了“更强模型”重做整体架构

原因很简单：

**这些都会放大当前的结构耦合，而不是解决它。**

---

## 十、对现有主文档的最终修正意见

### 可以保留的判断

这些判断仍然成立，不需要推翻：

- 先稳控制面，再稳语音，再做模型 A/B
- 训练要后置，蒸馏更要后置
- 工具必须最小权限、可审计、可回退
- 真 multi-agent 要晚于单体分层稳定
- UI / Live2D 不能抢主线

### 需要改写的判断

这些地方应从“未来规划”改成“已实现第一版，但未收尾”：

- memory governance
- transcript store
- STT / TTS adapter
- WebSocket 文本 / 音频实时总线
- voice ingress gating
- 4B / 8B 路由雏形

### 需要新增的判断

主文档必须加上一条新的工程结论：

**下一阶段最关键的不是再加能力，而是把当前已经存在的能力从主文件和散逻辑中抽成真正可维护的控制面与运行时模块。**

---

## 十一、最后的总判断

你现在不是“缺一个更大的新想法”，也不是“缺更多模块”。

你现在真正缺的是：

1. 一个可回退的稳定基线；
2. 一个从 `main.py` 中抽出来的控制面；
3. 一条统一的 voice pipeline；
4. 一个在工具接入前先存在的 ToolBus 壳；
5. 一套能支撑后续所有改动的文档同步机制。

所以，接下来的最优动作不是“继续补浏览器 / 系统控制分支”，而是：

**先把 baseline 冻住；再做 Control Plane v1；然后做 Voice Pipeline v1；最后再进入 ToolBus v0。**

这不是保守，而是把你当前项目从“补丁工程”拉回“可长期收尾的系统工程”。

---

## 附录：本次代码审阅得到的工程快照

- 当前后端主文件 `backend/app/main.py`：2569 行
- 当前 `core/orchestrator.py`：873 行
- 当前 `models/router.py`：437 行
- 当前 `core/session_state.py`：229 行
- `backend/tests/` 下通过的测试文件数：35
- 已观察到的工程主干：`audio / core / governance / memory / models / observability / persona / schemas / storage / utils`
- 尚缺失的主干：`app/tools`

这组数字本身已经说明：

- 项目已经不是空壳；
- 但也已经到了必须做结构抽离的时间点。
