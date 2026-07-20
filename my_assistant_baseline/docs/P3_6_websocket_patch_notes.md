# P3.6 WebSocket 文本实时总线补丁说明

## 这版做了什么

本补丁不做 TTS，先把实时系统真正需要的传输层铺起来：

- 新增 `WS /ws/chat`
- 支持文本流式事件：`ack / state / route / delta / final / error / pong`
- 支持 `cancel_turn`
- WebSocket 流完成后再写 transcript 与 session snapshot
- transcript metadata 新增 `transport=websocket`
- session runtime 新增 `active_agent_id`

## 为什么先做 WebSocket 而不是先做 TTS

因为最终目标已经明确是实时语音系统。真正的基础不是“先能出声音”，而是：

- 长连接会话
- turn 生命周期
- 中途打断
- 文本块 / 音频块 / 状态事件共用一条实时总线

这些都属于 transport / protocol 层，不属于 TTS 本身。

## 当前版本的定位

当前仍然是**助手本体的实时化升级**，不是完整 multi-agent。

更准确的说法：

- 现在有一个 `core_assistant` 主体
- WebSocket 已经预留 `agent_preference`
- 运行态里新增 `active_agent_id`

这使得后面可以往“能力域 agent”扩展，而不是只在内部做流水线式子模块。

## 后面如何叠成你想要的 agent 模式

你提的方向是对的：

- `core_assistant`：负责日常对话、本体人格、主记忆和全局会话控制
- `work_agent`：负责工作流、任务拆解、日程、文档、效率场景
- `vision_agent`：负责图像理解、图像生成、视觉相关任务

### 推荐的融合方式

不要让这几个 agent 直接平级抢总控，而是：

1. **Core Agent 继续做会话壳和总控入口**
2. 在 Core 后面加一个 **Domain Router**
3. 由 Domain Router 判断本轮主要落到：
   - core
   - work
   - vision
4. 真正复杂任务时，Core 再调用其他 agent 协作

也就是说，未来更合理的结构是：

- `Core Agent` = 前台人格 + 会话主控 + 总协调
- `Work Agent` / `Vision Agent` = 按能力域被调起的专业 agent
- 复杂场景下再出现 agent 协作，而不是所有轮次都多 agent 开会

## 当前 WebSocket 协议

### 客户端 -> 服务端

- `start_turn`
- `text_input`（作为 `start_turn` 别名）
- `cancel_turn`
- `ping`

### 服务端 -> 客户端

- `ack`
- `state`
- `route`
- `delta`
- `final`
- `error`
- `pong`

## 下一步建议

### P3.7
先做 **音频输入 over WebSocket**：

- `audio_input_start`
- `audio_chunk`
- `audio_commit`
- `stt_final`

### P3.8
再做 **TTS 输出 over WebSocket**：

- `tts_start`
- `tts_chunk`
- `tts_end`

### P3.9
最后做：

- barge-in
- duplex / semi-duplex
- Domain Router 真正生效
- `work_agent` / `vision_agent` 实装
