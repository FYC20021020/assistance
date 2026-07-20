# P3.1 patch notes

## 这次修了什么

1. **recent transcript 注入**
   - `backend/app/storage/transcript_store.py`
   - `backend/app/core/orchestrator.py`
   - 现在每次 `/chat` 都会按 `session_id` 读取最近 4 轮 transcript，并把最近上下文注入系统提示词。
   - 重点修复“turn 在涨，但模型说自己刚开机”的问题。

2. **复杂度路由与显式 handoff 拆分**
   - `backend/app/models/router.py`
   - 显式切主助手只认 `/main`、`/core`、`/8b`、`切换主助手`、`主助手来`
   - “分析/架构/方案/上下文/接口/链路”等会走 complexity heuristic，而不是误记成 explicit handoff。

3. **项目术语 grounding**
   - `backend/app/core/glossary.py`
   - `runtime/configs/glossary.yaml`
   - 在 prompt 中注入项目术语表，修复把 4B/8B 误解成通信编码协议的问题。

4. **配置层修订**
   - `backend/app/config.py`
   - `runtime/configs/models.yaml`
   - 数据目录现在优先读取 `<project_root>/data`，兼容你当前项目里 `data/personas` 的结构。
   - 默认 fast 模型改成 `qwen3:4b`。

5. **主链路接线**
   - `backend/app/main.py`
   - 把 glossary 与 transcript store 接进 orchestrator。
   - `/chat` 现在把 `session_state` 一并传进去。

6. **响应字段补充**
   - `backend/app/schemas/chat.py`
   - 新增：
     - `recent_transcript_items_used`
     - `glossary_terms_used`

## 新增测试

1. `backend/tests/test_router_complexity_split.py`
   - 验证复杂问题走 `complexity_heuristic`
   - 不会误标成 `explicit_trigger`

2. `backend/tests/test_orchestrator_recent_context.py`
   - 验证 recent transcript 与 glossary 都会真实注入 prompt

## 本地测试结果

```bash
PYTHONPATH=. pytest -q
```

结果：**16 passed**

## 建议你接下来重点验收

1. 同一 `session_id` 下第二轮问：`你还记得我刚才说了什么吗？`
2. 不带 `/main`，只发“请详细说明当前系统的 transcript、session state、persona registry”，看是否自动走 strong
3. 重新测试“4B/8B 路由机制”问题，看是否不再解释成通信编码
