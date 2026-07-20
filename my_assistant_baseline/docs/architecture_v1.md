# architecture_v1

## 1. 目标

本项目的目标不是做一个“会回话的单体脚本”，而是做一个**可持续扩展的个人助手系统内核**。  
它需要同时满足四个要求：

1. **本地优先**：默认不依赖外网服务。
2. **隐私优先**：日志、记忆、跨 persona 访问都要有治理边界。
3. **角色可扩展**：不同 persona 可以有不同风格、读写权限和声音画像。
4. **能力可分层**：日常交互和复杂分析不强行绑定到同一个模型层。

---

## 2. 总体架构

```text
               ┌──────────────────────────────────────┐
               │            Client / UI Layer         │
               │ text chat / voice / desktop / web UI │
               └──────────────────┬───────────────────┘
                                  │
                                  ▼
                    ┌──────────────────────────┐
                    │        FastAPI API       │
                    │ backend.app.main         │
                    └─────────────┬────────────┘
                                  │
                                  ▼
                    ┌──────────────────────────┐
                    │  Core Routing / Session  │
                    │  - AssistantRouter       │
                    │  - ModelRouter           │
                    │  - SessionState          │
                    └─────────────┬────────────┘
                                  │
         ┌────────────────────────┼────────────────────────┐
         │                        │                        │
         ▼                        ▼                        ▼
┌──────────────────┐   ┌────────────────────┐   ┌────────────────────┐
│ Persona Registry │   │ Memory Governance  │   │ Model Adapter      │
│ profile / voice  │   │ classify / write / │   │ Ollama / future    │
│ read/write scope │   │ retrieve / cleanup │   │ STT/TTS adapters   │
└────────┬─────────┘   └─────────┬──────────┘   └─────────┬──────────┘
         │                       │                        │
         ▼                       ▼                        ▼
┌──────────────────┐   ┌────────────────────┐   ┌────────────────────┐
│ persona JSON     │   │ event_log.jsonl    │   │ local models       │
│ voice profile    │   │ memory_records     │   │ 4B / 8B / TTS      │
└──────────────────┘   │ snapshots          │   └────────────────────┘
                       └────────────────────┘
```

---

## 3. 当前内核职责

### 3.1 Event Log
事件日志不是“调试附属物”，而是整个系统的事实记录层。  
每个关键动作都应该留下最小必要记录，例如：

- request_received
- context_assembled
- memory_write_attempted
- response_emitted

它的作用包括：

- 调试
- 回放问题
- 追踪记忆写入来源
- 为未来 transcript / analytics 提供基础材料

### 3.2 Snapshot
快照用于保存会话层状态，而不是替代长期记忆。  
它保存的是某一轮对话之后的“运行态”，例如：

- 上一次 request / response event id
- 当前 persona
- 当前使用的 voice profile
- 最近一次 memory write id
- 最近一次 candidate capture

### 3.3 Memory Governance
记忆层被拆成多个阶段，而不是“用户说一句就永久写入”。

当前逻辑是：

1. 输入先经过 privacy classifier
2. 再经过 memory classifier 判断 kind / scope / layer
3. 再决定：
   - 直接写入
   - 先做 candidate
   - 跳过
4. 定期 cleanup / compaction

这比“对话历史全塞给模型”稳很多，也更符合你要做长期系统的方向。

### 3.4 Persona
persona 不只是 system prompt 文案，而是一个包含以下字段的运行对象：

- 风格规则
- 语气规则
- 禁止项
- lore
- relationship_to_user
- readable_scopes
- writable_scopes
- is_omniscient
- memory_behavior
- voice_profile

这意味着 persona 将来可以影响：

- 检索权限
- 输出风格
- 模型路由
- TTS 声线

---

## 4. 为什么要加 P2（router + session_state）

你现在的系统虽然已经有 persona 和 memory，但还缺一个真正的“调度层”。  
这会导致两个问题：

### 4.1 persona 与 model 绑死
现在默认模型基本由 `OLLAMA_MODEL` 决定。  
这意味着：

- 你没法让“同一个 persona 在复杂任务时临时升到 8B”
- 也没法让“主助手”成为一个独立的接管模式

### 4.2 会话态没有显式建模
虽然有 snapshot，但没有一个专门的 `SessionState` 对象来表示：

- 当前 persona
- 当前 model tier
- 是否待切主助手
- 是否启用 transcript
- 是否启用 STT/TTS

没有这个对象，P3 的语音链路接进来会变乱。

---

## 5. P2 各文件职责

## `backend/app/models/router.py`
负责“模型层”的选择。  
输入包括：

- 用户文本
- 当前 persona
- 是否显式要求主助手
- 当前会话状态

输出包括：

- 用哪个模型 alias
- 实际模型名
- tier（fast / strong）
- 路由原因
- 是否发生 handoff

它本质上回答的是：

> 这一轮应该让谁来算，用多强的模型来算？

## `backend/app/core/router.py`
负责“对话层”的选择。  
它除了调用 `ModelRouter`，还负责：

- 是否切 persona
- 是否切到主助手模式
- 是否保持当前 persona 但只升级模型
- 给上层返回统一 RoutingDecision

它本质上回答的是：

> 这一轮到底是哪个角色来接、要不要切模式、后端怎么执行？

## `backend/app/core/session_state.py`
负责显式保存会话运行态。  
它不是长期记忆，而是对本轮会话的状态建模。

它至少应该包含：

- active_persona_id
- active_model_alias
- active_model_tier
- turn_count
- transcript_enabled
- stt_enabled
- tts_enabled
- pending_handoff_to_main
- metadata

---

## 6. P3 的真实目标

P3 不是简单把默认模型从 8B 改成 4B。  
P3 实际上包含四条主线：

### 6.1 模型分层
- 4B：前台人格层，追求响应速度
- 8B：主助手增强层，追求复杂任务质量

### 6.2 路由策略
- 显式触发词：例如“切换主助手”“深度分析一下”
- 复杂度触发：长文本、代码、架构、报错分析
- persona 触发：某些 persona 天然偏 fast 或 strong

### 6.3 语音链路
- STT：语音输入转文本
- TTS：文本输出转音频
- stream：边生成边播
- transcript：保留完整文字记录

### 6.4 观测与治理延续
即使进入语音，也不能丢掉：

- event log
- snapshot
- memory governance
- minimal exposure

否则系统只是在“换一种方式失控”。

---

## 7. 建议的升级顺序

### 第一步
补 persona JSON，确保 `/chat` 真能稳定跑。

### 第二步
接入 P2 路由层，让 “persona” 和 “model tier” 分离。

### 第三步
把默认模式改成：

- fast_persona -> 4B
- main_assistant -> 8B

### 第四步
接 transcript store，而不是先急着接 TTS。

### 第五步
再接 STT / TTS / streaming audio。

---

## 8. 当前版本的判断

这版最值得保留的是：

- memory governance 主干
- event log / snapshot 主干
- persona profile 结构
- voice profile 外置思路

这版最该立刻补的是：

- persona JSON
- 工程包装层
- model routing 层
- session state 层

所以当前工作不是推翻，而是**收口 + 补桥**。
