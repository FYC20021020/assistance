# P3.7.1 WebSocket 协议收口补丁

## 本次目标

这次不是继续堆新能力，而是把已经暴露出来的 WebSocket 协议问题先收口：

1. `start_turn` 不应再错误要求 `message`
2. `start_turn` 与 `text_input` 的职责要拆开
3. `cancel_turn` 的最终事件要更自描述，不能只靠额外一条 `state` 猜终态
4. 为后续 `core / work / vision` 这种能力域 agent 继续保留接口位

---

## 改动摘要

### 1. 拆分 WebSocket 输入 schema

新增：

- `ChatWsBeginTurnPayload`
- `ChatWsTextInputPayload`
- `ChatWsTurnReadyEvent`

保留：

- `ChatWsStartTurnPayload`

其中：

- `ChatWsStartTurnPayload` 继续作为内部统一执行请求
- `start_turn` 只负责预设本轮配置，不再要求 `message`
- `text_input` 负责真正提交文本，并可继承 `start_turn` 里预设的字段

---

### 2. WebSocket handler 支持两阶段起轮

现在支持两种模式：

#### 模式 A：显式两阶段

1. `start_turn`
2. `turn_ready`
3. `text_input`
4. `state -> route -> delta -> final -> state`

#### 模式 B：单阶段直发

直接发 `text_input`，在 payload 里带齐字段，也仍然兼容。

---

### 3. `final` 事件更自描述

`ChatWsFinalEvent` 现在新增：

- `busy`
- `cancelling`
- `turn_active`
- `delta_count`
- `cancel_reason`

这样客户端在收到 `final` 时就能知道这轮已经结束，而不是必须再等额外的状态事件才能判断。

> 目前仍然保留后续一条 `state(busy=false)`，这样老客户端不会被破坏。

---

### 4. 取消事件会带原因

`cancel_turn.payload.reason` 会进入：

- `response_ws_cancelled` 事件日志
- `final.cancel_reason`

这对后面做：

- user interrupt
- barge-in
- safety stop
- route handoff cancel

都更方便。

---

## 当前仍然故意没做的事

这次没有做：

- cancelled transcript 持久化
- TTS over WebSocket
- 实时音频 chunk 输出
- 真正的 domain router
- 多 agent 调度

因为这次补丁的目标是 **先把 WebSocket 协议收口**。

---

## 本次建议重点回归测试

1. `start_turn` 不带 `message` 能否通过
2. `start_turn -> text_input` 是否继承 persona / agent / transcript 配置
3. `cancel_turn` 后 `final.status=cancelled` 是否带 `partial_reply`
4. `final` 是否带 `delta_count / cancel_reason / busy=false`
5. 取消后的 session 是否仍然回滚干净

---

## 下一步建议

完成这次收口后，下一步优先级应为：

### P3.8
**TTS over WebSocket**

先做句级或段级输出：

- `tts_start`
- `tts_chunk`
- `tts_end`

再往后才是：

### P3.9
- barge-in
- duplex / semi-duplex
- domain router
- `work_agent` / `vision_agent` 实装
