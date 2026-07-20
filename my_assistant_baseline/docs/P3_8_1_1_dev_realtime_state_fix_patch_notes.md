# P3.8.1.1 前端状态机修补补丁

本补丁只修 `/dev/realtime` 的前端状态机，不切 STT backend。

修补内容：
1. busy 锁：当前 turn 进行中时，禁止再次发送文本和新音频输入。
2. 麦克风 stop/commit 顺序：不再在 `stop()` 后立即 commit，而是等待尾部 `ondataavailable` flush 完成后再发 `audio_commit`。
3. `session_id` 空值保护：尾包若缺少会话 ID，直接丢弃，不再发出脏 `audio_chunk`。

预期效果：
- 不再轻易出现 `turn already active` 的误触发。
- 不再出现 `audio_commit` 之后又发出 `session_id = null` 的尾部 chunk。
- 浏览器日志仍会保留可观察的 stop/commit 阶段。
