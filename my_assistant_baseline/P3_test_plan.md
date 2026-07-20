# P3 测试计划

## 本阶段已经接通的能力
- 4B / 8B 模型路由
- persona 切换与会话运行态
- transcript 落盘
- audio / STT / TTS 接入骨架

## 还没有真正完成的能力
- 真实 STT
- 真实 TTS
- 边生成边播的流式音频
- 前端音频播放链

## 建议测试
1. `pytest`
2. `uvicorn backend.app.main:app --reload`
3. `/health`
4. `/personas`
5. `/chat` 普通短消息，确认默认走 fast_persona
6. `/chat` 长分析消息，确认自动切 main_assistant
7. `/chat` 显式触发 `/main`，确认主助手接管
8. 检查 `backend/data/transcripts/transcripts.jsonl`
