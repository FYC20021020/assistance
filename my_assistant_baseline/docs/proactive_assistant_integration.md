# 主动感知与主动决策整合设计

> 更新日期：2026-07-29  
> 文档状态：目标架构与阶段边界，非已实现声明  
> 外部参考：
> - [LYiHub/pub-local-jarvis](https://github.com/LYiHub/pub-local-jarvis)
> - “智慧触达架构设计”讨论中提炼的证据、信念状态、动作仲裁和反馈闭环

## 1. 结论

两个参考方向解决的是同一条主动协助链路的不同部分：

| 来源 | 主要回答的问题 | 本项目吸收位置 |
|---|---|---|
| `pub-local-jarvis` | 机器怎样持续看见、听见、稳定判断场景并在本地运行 | Perception Adapter、Temporal Stabilizer、Native Model Worker、Desktop Endpoint |
| 智慧触达 | 信息不充分时，是否应主动介入、通过什么方式介入、如何从结果继续学习 | Evidence Ledger、Belief State、Candidate Action、Hard Gates、InitiativePolicy、Outcome |
| 当前 Personal Agent Runtime | 怎样让一次响应或动作可解释、可恢复、可审计并受权限控制 | TurnTrace、Context Engine、Resident Runtime、ToolBus、Memory、Experience |

整合后的目标不是建设营销系统，也不是复制桌宠项目，而是形成一个：

> 能持续感知环境、承认判断不确定、默认允许保持静默、只在权限与风险允许时主动协助，并能从用户反馈中受控更新的本地 Personal Agent Runtime。

## 2. 统一闭环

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
BeliefStateSnapshot
        ↓
CandidateAction Generator
        ↓
Hard Gates
        ↓
InitiativePolicy / Action Arbiter
        ↓
KEEP_SILENT / Passive / Notify / Ask / Task / Tool
        ↓
Turn Runtime / Resident Runtime / ToolBus
        ↓
Persona + Endpoint Renderer
        ↓
Transient Event + Durable Trace
        ↓
OutcomeObservation
        ↓
Experience Candidate / Policy Evaluation
```

这条链路中：

- 感知模型提供观察，不拥有状态；
- Evidence Ledger 保存“为什么形成当前判断”；
- Belief State 保存带范围和置信度的暂时判断，不保存永久用户分类；
- Hard Gates 处理不可被分数补偿的权限和安全条件；
- InitiativePolicy 只在安全候选中选择动作；
- `KEEP_SILENT` 始终是正式候选动作；
- Persona 只决定如何表达，不改变事实、动作和权限；
- Outcome 只有在达到观测窗口和归因条件后，才可进入经验或策略更新。

## 3. 底层事实、证据、信念和分类必须分开

### 3.1 Authority Fact

权威事实来自用户明确输入、系统状态或受控工具结果，例如：

```text
用户明确要求暂停感知
日历中存在 15:00 会议
任务截止时间是明天
ToolBus 返回文件写入成功
```

权威事实不得由感知模型或 Persona 覆盖。

### 3.2 Evidence

Evidence 表示一次可引用的观察：

```text
屏幕连续出现课程播放器和授课字幕
系统音频检测到持续讲解
用户三次关闭同类提醒
用户明确说“以后晚上不要提醒我”
```

Evidence 至少记录：

```text
evidence_id
source
source_ref
observed_at
scope
summary
authority
confidence
observability
freshness / valid_until
retention_policy
contradicts
```

核心规则：

```text
没有反馈 ≠ 负反馈
没有观测到 ≠ 没有发生
一次弱行为 ≠ 稳定偏好
显式表达 > 受控工具事实 > 强主动行为 > 弱被动行为 > 模型猜测
```

### 3.3 Belief State

Belief State 是由当前证据计算出的暂时判断：

```text
用户当前可能处于课程学习
用户可能正在专注
用户对语音打断的接受度较低
该提醒当前可能有帮助
```

建议契约：

```text
belief_id
subject
scope
dimension
value
confidence
evidence_refs
contradictory_evidence_refs
valid_from
valid_until
computed_by
policy_version
```

它不等同于永久画像，也不直接写入 Obsidian Canonical Vault。

### 3.4 Derived Classification

“可被动提醒”“低置信观察”“当前专注”等标签，只是对连续状态的派生视图：

```text
Evidence changes
→ Belief State recompute
→ Derived label changes
```

分类不是权威事实，不通过人工把用户永久搬进某个固定桶。

## 4. 候选动作与主动程度

### 4.1 CandidateAction

```text
action_id
action_type
initiative_level
purpose
target_endpoint
required_evidence
evidence_refs
expected_user_value
information_gain
disturbance_cost
risk
urgency
reversible
expires_at
```

第一版动作类型：

```text
KEEP_SILENT
SURFACE_PASSIVELY
TEXT_NOTIFY
VOICE_INTERRUPT
ASK_USER
CREATE_TASK
EXECUTE_TOOL
```

### 4.2 Initiative Level

| 等级 | 行为 | 默认要求 |
|---|---|---|
| L0 | 回答当前用户请求 | 正常 Turn Gate |
| L1 | 当前界面被动展示建议 | 低风险、可忽略 |
| L2 | 本地通知或温和提醒 | 明确价值、频控通过 |
| L3 | 主动语音打断或开启对话 | 高置信、高时效、可打扰 |
| L4 | 创建外部副作用或代表用户执行 | 明确授权、ToolBus Gate、审计与撤销 |

主动程度越高，对证据、权限、时机、可撤销性和 Trace 的要求越高。

## 5. Hard Gates 与软仲裁

### 5.1 Hard Gates

以下条件不能被“高价值”或“高模型分数”补偿：

```text
感知已暂停
身份或目标 Endpoint 不明确
缺少必要权限
用户明确拒绝
隐私与数据保留策略不允许
工具风险超过允许范围
需要确认但尚未确认
输出或外发目的不允许
```

GateResult：

```text
gate_name
status
reason_code
evidence_refs
policy_version
evaluated_at
```

### 5.2 Soft Arbitration

只对通过 Hard Gates 的候选动作计算软效用：

```text
Utility
= expected_user_value
+ information_gain
+ urgency
- disturbance_cost
- risk_cost
- uncertainty_cost
```

该公式只冻结变量关系，不冻结生产权重。初期使用可解释规则和影子运行，后续才能通过 Trace、用户反馈和评测更新参数。

`KEEP_SILENT` 也参与比较，并拥有零打扰成本。

## 6. 状态迟滞与时间

来自 `pub-local-jarvis` 的进入/退出双阈值，与智慧触达中的动态分类共同形成以下规则：

```text
single observation
≠
stable state
```

噪声状态允许配置：

```text
enter_threshold
exit_threshold
enter_samples
exit_samples
cooldown
duplicate_window
valid_until
```

例如进入“课程学习”可以要求连续两到三个一致观察；退出则允许短暂切换窗口，不立即终止课程任务。

以下变化不等待迟滞：

```text
用户明确暂停感知
明确拒绝某类主动提醒
权限撤销
高风险异常
ToolBus取消或回滚
```

## 7. 一次完整示例

场景：用户打开课程视频，但没有主动要求记录课程。

### 7.1 感知

```text
屏幕：课程播放器、教学幻灯片
音频：连续讲解
持续时间：20秒
```

产生多个 `PerceptionObservation`，原始帧和音频窗口默认不长期保存。

### 7.2 稳定判断

Temporal Stabilizer 发现多次一致证据：

```text
belief.dimension = current_activity
belief.value = course_learning
belief.confidence = 0.84
```

这仍然不是“用户同意录制课程”。

### 7.3 候选动作

```text
A0 KEEP_SILENT
A1 SURFACE_PASSIVELY：显示“是否开始课程记录”
A2 TEXT_NOTIFY：发送系统通知
A3 CREATE_TASK：自动创建课程记录任务
```

### 7.4 Gate

```text
A3 blocked：尚无课程记录授权
A2 allowed but low priority：当前用户可能正在专注
A1 allowed：本地、被动、可忽略
A0 allowed
```

### 7.5 仲裁

选择 `A1 SURFACE_PASSIVELY`，而不是立即打断或自动录制。

### 7.6 用户反馈

如果用户点击“开始记录”：

```text
explicit consent
→ CREATE_TASK
→ durable course session
→ keyframes / transcript artifacts
→ checkpoint
```

如果用户关闭提示：

```text
记录 dismiss outcome
不立即推断“用户不喜欢课程记录”
进入冷却窗口
```

如果用户明确选择“以后不要提示”：

```text
explicit preference
→ hard gate
→ future candidate blocked
```

这一示例同时使用了：

- `pub-local-jarvis` 的本地感知、场景迟滞和 durable course session；
- 智慧触达的证据、不确定状态、候选动作、静默选项、打扰成本和反馈更新；
- 本项目的 Turn/TaskTrace、Checkpoint、ToolBus 和 Memory 边界。

## 8. Trace 与反馈

一次主动决策至少记录：

```text
trace_id
trigger_kind
observation_refs
evidence_refs
belief_snapshot_ref
candidate_actions
gate_results
selected_action
selection_reason
initiative_level
policy_version
state_before
state_delta
state_after
outcome_ref
```

实时桌宠或 UI 事件可以通过有界 EventBus 发送；上述执行事实必须进入 durable Trace。

### OutcomeObservation

```text
outcome_id
action_id
trace_id
observed_at
outcome_type
observation_status
value
source
attribution_status
matures_at
```

Outcome 可能是：

```text
accepted
dismissed
ignored
completed
cancelled
corrected
not_observed
not_delivered
unknown
```

`not_observed` 和 `unknown` 不得自动转成负偏好。

## 9. 与阶段路线的映射

| 阶段 | 本设计的落点 | 第一条垂直切片 |
|---|---|---|
| Phase 1 TurnTrace | 预留 trigger、evidence、candidate、gate、action、outcome 引用 | 仍只观察当前 `/chat` |
| Phase 2 Context Engine | EvidenceItem、fact/hypothesis、authority、confidence、freshness | 解释某条 Context 为什么被选中 |
| Phase 3 Unified Lifecycle | 主动、被动、语音和普通输入共享 Envelope/Result/Cancel 语义 | 统一 HTTP/SSE/WS |
| Phase 4 Resident Runtime | Belief State、Temporal Stabilizer、InitiativePolicy、`KEEP_SILENT` | 本地低风险提醒，不接持续屏幕感知 |
| Phase 5 Model Runtime | Native Worker、资源仲裁、CPU/GPU 降级 | 独立模型进程健康和取消 |
| Phase 6 ToolBus | L4动作硬门控、审批、幂等、回滚、Egress | 第一个只读工具 |
| Phase 7 Voice | L3语音打断、Barge-in、TTS取消和可打扰性 | 统一语音生命周期 |
| Phase 8 Experience | Outcome成熟、延迟反馈、策略候选、人工晋升 | 从Trace生成离线候选，不在线自学习 |
| Phase 9 Endpoint | Windows桌面、屏幕/系统音频感知、桌宠或Avatar | 独立隐私与功耗PoC |

## 10. 当前明确不做

- 不把智慧触达的 CRM 客群、产品推荐、营销渠道和转化指标搬入个人助手；
- 不建设固定的 S0–S5 用户经营分类；
- 不在当前阶段引入 GNN、Uplift、Bandit 或营销排序模型；
- 不让模型根据一次屏幕分类直接触发通知、语音或工具；
- 不让持续感知默认保存原始屏幕和音频；
- 不用内存 EventBus 代替 TurnTrace、TaskTrace 或 Checkpoint；
- 不 fork `pub-local-jarvis` 替换当前 Runtime Kernel；
- 不把活动时间线直接写成长期人格、偏好或 Obsidian 权威知识；
- 不让软效用分数覆盖权限、隐私、用户拒绝和工具安全硬门控；
- 不在 Phase 1 改变现有 `/chat` 行为或提前实现主动感知。

## 11. 当前决策

1. 保持 Phase 1 TurnTrace 为唯一下一阶段；
2. 将 `EvidenceItem` 扩展为可表示观测质量、权威性、新鲜度和保留策略；
3. Phase 2 冻结事实与假设、被选与被排除 Context 的语义；
4. Phase 4 才实现 Belief State、CandidateAction、Hard Gates 和 InitiativePolicy；
5. Phase 5 才决定 Native Model Worker 的具体协议；
6. Phase 8 才处理延迟反馈、归因和策略晋升；
7. 持续屏幕与系统音频感知保持 Phase 9 `RESEARCH`，通过独立 PoC 验证隐私、功耗、硬件和真实用户价值。
