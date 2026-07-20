# P3.1.2 修补说明

## 这次为什么要补
你当前版本里有两个问题叠在一起：

1. **`/8b` 与 `4B/8B` 发生误匹配**
   - 原来用的是简单子串匹配。
   - 用户句子里出现 `4B/8B` 时，会被错误识别成显式 `/8b` 命令。
   - 所以 `triggered_by` 被写成了 `explicit_trigger`，这和真实路由原因不符。

2. **资源目录优先级不稳**
   - 当前代码优先找 `data/personas` / `data/voices`。
   - 但你的项目里真正有内容的往往还是 `backend/data/...`。
   - 一旦 `data/personas` 目录存在但为空，测试和运行都会直接 500。

## 这次补了什么

### 1. `backend/app/models/router.py`
- 显式命令匹配从“简单子串匹配”改成“边界敏感匹配”。
- `/8b`、`/main`、`/core` 这类 slash 命令，只有在独立命令位置才会命中。
- 新增 `persona_default_main` 标签：
  - 当 `persona_id=core`
  - 且 `prefer_low_latency=False`
  - 且没有显式命令 / session handoff
  - 就可解释地落到主助手层。

### 2. `backend/app/core/router.py`
- persona 切换命令也改成边界敏感匹配。
- 避免 `/core`、`/main` 在普通文本片段里误命中。

### 3. `backend/app/config.py`
- 数据目录选择改成“优先选有内容的目录”，不是“只要目录存在就选”。
- 对 `personas` 和 `voices` 分别做独立选择：
  - 优先 `data/personas` / `data/voices`
  - 若为空则自动回退到 `backend/data/personas` / `backend/data/voices`

### 4. 资源文件补齐到 `data/`
- `data/personas/*.json`
- `data/voices/*.json`

这样即便你的运行时已经切到 `data/` 目录，也不会再因为资源缺失炸掉。

### 5. 测试补充
- `backend/tests/test_router_complexity_split.py`
- 新增用例验证：
  - `4B/8B` 不会再误触发 `/8b`
  - `core` 人格可以以 `persona_default_main` 的标签落到主助手层

## 我本地验证
在这份补丁上直接跑：

```powershell
cd F:\assistant\my_assistant
$env:PYTHONPATH="."
python -m pytest -q
```

结果：**18 passed**。
