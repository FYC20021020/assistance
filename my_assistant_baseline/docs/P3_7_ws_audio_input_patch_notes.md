# P3.7 补丁说明：WebSocket 音频输入主链

## 本版目标
在已经具备 `ws/chat` 文本实时总线的基础上，补上最小可用的 **音频输入 over WebSocket** 能力：

- `audio_input_start`
- `audio_chunk`
- `audio_commit`
- `stt_final`
- 可选 `auto_respond=true`，把转写文本直接接入现有 WebSocket 文本主链

本版仍然 **没有做 TTS**，也 **没有做真正连续流式 ASR**。它的定位是：

> 让系统先能通过 WebSocket 听进去，再决定是否直接接回复主链。

---

## 新增客户端事件

### 1. `audio_input_start`
开始新的音频缓冲区。

示例：

```json
{
  "type": "audio_input_start",
  "payload": {
    "session_id": "demo-audio-1",
    "audio_format": "wav",
    "reset_buffer": true
  }
}
```

### 2. `audio_chunk`
发送 base64 编码的音频块。

```json
{
  "type": "audio_chunk",
  "payload": {
    "session_id": "demo-audio-1",
    "chunk_b64": "UklGRi4uLi4="
  }
}
```

### 3. `audio_commit`
提交本轮音频缓冲，触发 STT。支持 `auto_respond=true` 把识别文本继续送入当前文本主链。

```json
{
  "type": "audio_commit",
  "payload": {
    "session_id": "demo-audio-1",
    "persona_id": "companion_main",
    "workspace_id": "default",
    "language": "zh",
    "auto_respond": true,
    "enable_transcript": true,
    "agent_preference": "work"
  }
}
```

---

## 新增服务端事件

### `audio_state`
用于表示音频输入阶段状态：
- `receiving`
- `transcribing`
- `idle`

### `audio_chunk_ack`
确认音频块已被服务端接收并累计。

### `stt_final`
返回最终转写结果。

字段包括：
- `text`
- `engine`
- `model_name`
- `confidence`
- `language`
- `duration_ms`
- `audio_input_ref`
- `auto_respond`

---

## 当前行为

### 情况 A：`auto_respond=false`
流程为：

`audio_input_start -> audio_chunk -> audio_commit -> stt_final`

此时：
- 只完成音频落盘和转写
- 不触发 LLM 回复
- 不写 transcript

### 情况 B：`auto_respond=true`
流程为：

`audio_input_start -> audio_chunk -> audio_commit -> stt_final -> route -> delta -> final`

此时：
- 转写文本会自动进入现有 `ws/chat` 文本主链
- transcript 会写入最终完整回复
- transcript 中会写入 `audio_input_ref`
- transcript metadata 中会标记 `input_mode=audio`

---

## 新增状态字段

### `SessionState.last_audio_input_ref`
当本轮是由音频转写驱动时，会记录最近一次音频输入引用。

### `/sessions/{session_id}`
现在会额外返回：
- `last_audio_input_ref`

---

## 设计取舍

本版刻意没有做的内容：

1. **没有做逐帧流式 ASR**
   - 当前仍然是“收完一轮音频再转写”
   - 这是为了先把 WebSocket 音频事件协议和落盘链路钉稳

2. **没有做 TTS**
   - 当前只有“听进去”，还没有“说出来”
   - 下一步应该先看是否要做 `tts_chunk`

3. **没有做真正全双工抢占**
   - 已经把取消信号贯穿到了 `audio_commit -> auto_respond` 这条链
   - 但还没有做 VAD / barge-in / 边说边打断

---

## 测试

本版新增测试：

- `backend/tests/test_ws_audio_input.py`

覆盖两类行为：

1. 只做 STT，不自动回复
2. STT 后自动接入文本主链，并验证 transcript / session state

整套测试结果：

- `30 passed`

---

## 下一步建议

最合理的下一步是：

### P3.8：TTS over WebSocket
补：
- `tts_start`
- `tts_chunk`
- `tts_end`
- transcript 写入 `audio_output_ref`

然后再进入：

### P3.9：打断 / duplex / domain router
包括：
- barge-in
- 语音输出打断
- Core / Work / Vision 的 domain router
