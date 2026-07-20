# P3.8.1 浏览器麦克风输入补丁说明

这个补丁只收一个点：让你从命令行脚本测试里先脱出来，直接在 `/dev/realtime` 页面里完成浏览器麦克风录音、分块上传和提交。

## 新增能力
- 使用 `navigator.mediaDevices.getUserMedia({ audio: true })` 获取麦克风。
- 使用 `MediaRecorder` 按 250/500/1000ms 分块录音。
- 复用现有 WebSocket 协议：`audio_input_start -> audio_chunk -> audio_commit`。
- 停止录音后自动发 `audio_commit`，可选 `auto_respond=true` 直接接后端自动回复链。

## 仍未解决的问题
- 这不是最终的“边说边稳定连续识别”，而是“浏览器录音分块 + 停止后提交”。
- 具体浏览器产出的容器通常是 `webm/ogg`，你的 STT 后端是否能直接吃取决于当前 STT 实现。
- 这一步没有处理播放中的语音打断，那是后续 3.8.3 的范围。

## 怎么测
1. 启动服务。
2. 打开 `http://127.0.0.1:8000/dev/realtime`。
3. 先连接 WebSocket。
4. 点击“开始录音”，说一句话，再点“停止并提交”。
5. 观察事件日志里是否出现：
   - `audio_state` receiving
   - 若干 `audio_chunk_ack`
   - `audio_state` transcribing
   - `stt_final`
6. 如果勾选了“音频提交后自动回复”，还应继续看到 `route -> delta -> final`。
