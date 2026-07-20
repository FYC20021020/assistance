# P3.5 文本流式输出补丁说明

这版更新的目标不是直接加入 TTS，而是先把文本流式输出打通，降低首字等待时间，并保证 transcript 与 session snapshot 只在流式结束后一次性落盘。

## 本版新增

- `POST /chat/stream`
  - 使用 SSE 返回 `meta`、`delta`、`final`、`error` 四类事件
  - 仅在流式成功结束后写 transcript 与 session runtime snapshot
- `OllamaAdapter.stream_chat()`
  - 对接 Ollama `/api/chat` 的 `stream=true`
- `SessionStateResponse.streaming_enabled`
  - 可从 `/sessions/{session_id}` 看到最近一次会话是否以流式模式运行

## 事件格式

### meta
返回本轮路由信息：
- session_id
- turn_index
- persona_id / persona_display_name
- model_alias / model_name / model_tier
- route_reason
- triggered_by
- transcript_enabled

### delta
返回文本增量：
- chunk_index
- delta

### final
返回最终完整 `ChatResponse` 风格 payload。

### error
返回流式阶段失败信息：
- message
- session_id

## 实现要点

- transcript 不按 chunk 写，避免 JSONL 记录被切碎
- session snapshot 不按 chunk 写，避免频繁 I/O
- 新 session 在流式失败时会回滚，不留下半残 turn state
- 现有 `/chat`、`/voice/chat` 保持同步接口不变

## 下一步建议

- P3.6：先接一个最小可用的 `TTSAdapter`
- P3.7：再把 `/voice/chat` 升级为流式语音输出链路
