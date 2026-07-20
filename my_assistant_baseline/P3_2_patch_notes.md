# P3.2 patch notes

## 目标
把真实 STT 接到现有文本后端前面，而不是现在就上 TTS / streaming。

## 本次新增
- `POST /voice/transcribe`: 传入本地 `audio_path`，返回转写文本与 STT 元信息。
- `POST /voice/chat`: 先做 STT，再把识别文本桥接到现有 `/chat` 主链路。
- `STTAdapter` 支持 `auto / faster_whisper / sidecar_text / stub` 四种模式。
- transcript 现在可记录 `audio_input_ref` 和 STT 元信息。
- `/doctor` 增加 STT 运行时信息。

## 默认策略
- `voice.yaml` 默认 `engine: auto`
- 如果安装了 `faster-whisper`，优先走真实 STT
- 如果没安装，但音频旁边有 `*.txt` sidecar，就走 `sidecar_text`
- 两者都没有时回落到 `stub`

## 推荐安装
```powershell
python -m pip install -e ".[voice]"
```

## 基础测试
```powershell
$env:PYTHONPATH="."
python -m pytest -q
python -m uvicorn backend.app.main:app --reload
```

## 运行态验证
1. `/voice/transcribe`
```json
{
  "audio_path": "F:/assistant/audio/demo.wav",
  "session_id": "voice-preview-1",
  "persona_id": "core",
  "workspace_id": "default"
}
```

2. `/voice/chat`
```json
{
  "audio_path": "F:/assistant/audio/demo.wav",
  "session_id": "voice-chat-1",
  "persona_id": "companion_main",
  "workspace_id": "default",
  "enable_transcript": true,
  "prefer_low_latency": true
}
```

## 当前边界
- 这一步只接 STT，不接 TTS。
- 这一步只支持本地 `audio_path`，不直接做浏览器上传和 websocket。
- 这一步已经足够验证：语音输入 -> 文本理解 -> persona/route/transcript 主链。
