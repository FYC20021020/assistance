# P3.8：TTS over WebSocket + 浏览器调试页

## 本轮目标

在 P3.7.1 的基础上，把“能听进去”推进到“能听也能说”，但仍然保持工程收口：

1. 保持现有 `ws/chat` 文本实时主链不变
2. 在单轮文本完成后附带 TTS 音频输出事件
3. transcript 记录 `audio_output_ref`
4. session runtime 记录最近一次 `last_audio_output_ref`
5. 提供一个最小浏览器调试页，减少继续靠 cmd 手工测试的成本

## 新增内容

### 1. `backend/app/audio/tts_adapter.py`
新增 TTS 适配层。

支持：
- `auto`：优先 `pyttsx3`，不可用则降级到 `tone_stub`
- `pyttsx3`：本地离线 TTS（若本机可用）
- `tone_stub`：生成可播放 WAV 占位音频，用于打通 WS 音频输出链

说明：
`tone_stub` 不是人声，只是 transport / transcript / audio-output-ref 这条链的打桩引擎。

### 2. WebSocket TTS 事件
`ws/chat` 新增：
- `tts_start`
- `tts_chunk`
- `tts_end`

当客户端请求 `tts_enabled=true` 时，单轮文本完成后会：
- 合成音频
- 通过 WebSocket 分块发送
- transcript 记录 `audio_output_ref`

### 3. 新增 `audio_output_ref`
完成轮次后：
- `final.response.audio_output_ref`
- `/transcripts/{session_id}` 的 `audio_output_ref`
- `/sessions/{session_id}` 的 `last_audio_output_ref`
都会更新

### 4. 浏览器调试页
新增：
- `GET /dev/realtime`

这个页面支持：
- WebSocket 连接
- 文本输入
- `cancel_turn`
- 音频文件上传并走 `audio_input_start / audio_chunk / audio_commit`
- 接收并播放 `tts_chunk`

## 当前限制

1. 这版 TTS 重点是“链路打通”，不是“高质量人声”
2. 若本机没有 `pyttsx3`，会自动退到 `tone_stub`
3. 浏览器调试页当前先做“音频文件输入”，不是麦克风实时流
4. 还没做“播放中的语音打断”，那是 P3.9 的范围

## 推荐验证顺序

1. 打开 `/dev/realtime`
2. 先测文本输入 + `tts_enabled`
3. 确认收到：
   - `route`
   - `delta`
   - `tts_start`
   - `tts_chunk`
   - `tts_end`
   - `final`
4. 再测音频文件上传 + `auto_respond`
5. 最后查：
   - `/sessions/{session_id}`
   - `/transcripts/{session_id}`

## 下一步

### P3.9
- 语音播放打断
- barge-in
- duplex / semi-duplex 策略

### P4
- Domain Router
- `core_assistant / work_agent / vision_agent` 实装
