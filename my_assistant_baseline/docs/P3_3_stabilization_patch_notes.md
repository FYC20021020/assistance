# P3.3 稳定化修补说明

## 本次修补目标
这一轮不继续扩展 TTS，而是先收口工程边界，解决以下问题：

1. 运行时数据默认写入仓库 `data/`，容易污染代码包与测试环境。
2. `session_runtime` snapshot 会被自动恢复，导致同名 `session_id` 的新请求被旧状态污染。
3. `/doctor` 把 STT 配置加载状态写死为 `True`，与真实运行态不一致。
4. transcript 目前只支持写入，不支持读取与排查。
5. `.gitignore` 基本为空，生成物会被一起打包。

## 已完成修改

### 1. 运行态数据与静态资产分离
- `backend/app/config.py`
- 新增 `APP_DATA_DIR` 支持。
- 默认运行态目录改为：`.runtime_data/`
- `personas/voices` 仍从仓库静态资产目录读取。

### 2. 会话 reset / resume 机制
- `backend/app/schemas/chat.py`
- `backend/app/schemas/voice.py`
- `backend/app/main.py`
- 新增请求参数：
  - `reset_session`
  - `resume_session`
- 新增接口：
  - `DELETE /sessions/{session_id}`

### 3. transcript 查询接口
- `backend/app/storage/transcript_store.py`
- `backend/app/schemas/system.py`
- `backend/app/main.py`
- 新增接口：
  - `GET /transcripts/{session_id}?limit=50`

### 4. `/doctor` 真实性修复
- `backend/app/main.py`
- `backend/app/utils/system_checks.py`
- 现在会检查：
  - runtime data 可写性
  - transcripts 目录可写性
  - transcript store 是否可解析
  - voice config 文件是否存在
  - STT 有效引擎是否可用

### 5. `/status` 补全 transcript 信息
- `backend/app/schemas/system.py`
- `backend/app/main.py`
- 新增：
  - `transcript_store_exists`
  - `total_transcript_records`
  - `latest_transcript_id`

### 6. 工程清理
- 新增/修正 `.gitignore`
- 清除了：
  - `__pycache__`
  - `.pytest_cache`
  - `.dev`
  - 旧 `data/logs` / `data/snapshots` / `data/transcripts` 等运行生成物

### 7. voice 配置补齐
- 新增 `runtime/configs/voice.yaml`

## 新增测试
- `backend/tests/test_session_reset_and_transcripts.py`
  - 验证 reset_session 不再受到旧 snapshot 污染
  - 验证 transcript 查询接口
  - 验证 session 删除接口

## 当前状态
- `pytest -q` 结果：**23 passed**

## 下一步建议
1. 做 text streaming，而不是直接先堆 TTS。
2. 在 `OllamaAdapter` 里把 `stream=False` 改成可配置流式输出。
3. 再新增 `TTSAdapter`，完成 `voice/chat` 的音频输出闭环。
4. 最后收路由语义：
   - 强模型是否一定绑定 `core`
   - `main_assistant` 是粘性模式还是单轮升级
   - 降回 4B 的条件是什么
