# P3.4 补丁说明：API 文档整理 + 会话/Transcript 管理补全

## 本次改动范围

1. **OpenAPI / Swagger 文档整理**
   - 按 system / memory / personas / sessions / transcripts / maintenance / chat / voice 分组。
   - 为主要接口补充了 `summary` 与 `description`。
   - 为 `ChatRequest`、`VoiceTranscribeRequest`、`VoiceChatRequest` 补充了更明确的字段说明和示例。

2. **新增会话运行态查看接口**
   - `GET /sessions/{session_id}`
   - 可查看 session 当前来自内存还是 snapshot，以及当前激活 persona / model / turn_count 等关键状态。

3. **新增 transcript 删除接口**
   - `DELETE /transcripts/{session_id}`
   - 仅删除该 session 的 transcript 记录，不影响 session snapshot。

4. **测试隔离修复**
   - `test_p3_routing_and_transcript` 现在显式把 `snapshots.snapshot_dir` 指到 `tmp_path`。
   - 新增 `test_session_runtime_and_transcript_delete.py`。

5. **工程清理**
   - 代码包中移除了 `.runtime_data`、`.pytest_cache`、`.dev`、`__pycache__` 与 `*.pyc`。
   - 版本号更新为 `0.3.4`。

## 这版仍未做的事情

1. 真正的 token 级流式输出
2. TTS 输出链
3. transcript 与音频输出引用联动清理
4. 更细的 session 生命周期策略（例如自动回落 fast 模式）

## 建议下一步

- 先做 **文本流式输出**，不要直接跳 TTS。
- 然后再接 `TTSAdapter`。
- 最后再收口 `main_assistant` 的粘性策略和自动回落条件。
