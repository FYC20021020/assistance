本补丁用于给 WebSocket 语音链路增加延迟诊断埋点。

包含文件：
- backend/app/main.py
- backend/app/schemas/chat.py

新增能力：
1. stt_final 事件新增 processing_ms / timing_ms。
2. final 事件新增 timing_ms。
3. 新增 perf 事件：
   - stage=stt_final
   - stage=llm_first_delta
   - stage=turn_complete
4. timing_ms 重点字段：
   - audio_commit_to_stt_final_ms
   - stt_ms
   - llm_first_token_ms
   - audio_commit_to_first_token_ms
   - llm_decode_ms
   - llm_total_ms
   - end_to_end_ms
5. transcript metadata 和 event_log 也会带 timing_ms，便于后续排查。

替换后看浏览器控制台 WebSocket 日志中的 [recv] perf 和 final.timing_ms 即可。
