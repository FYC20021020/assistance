# Context Binding V2 热修说明

## 本次修复的问题
应用 `context_binding_v2_patch_only.zip` 后，文本输入直接报错：

`dictionary update sequence element #0 has length 1; 2 is required`

根因在 `backend/app/core/orchestrator.py` 的 `_build_anchor_runtime_block()`：

1. 把 `topic` 字符串传给了 `bind_user_text_to_anchor()`，但该函数要求的是 `anchor: dict`。
2. 把 `topic` 字符串传给了 `topic_terms_from_anchor()`，但该函数也要求的是 `anchor: dict`。
3. 读取返回值时使用了不存在的键：`should_bind` / `bound_query`，而真实返回键是 `bound_to_anchor` / `bound_text`。

这三个问题叠在一起，会让运行时在 `dict(anchor or {})` 上把字符串当成可迭代 key/value 序列处理，直接抛异常。

## 修复内容
仅修改一个文件：
- `backend/app/core/orchestrator.py`

修复点：
- 对 `task_anchor` 做 `dict(...)` 规整。
- 将完整 `anchor` 传给 `bind_user_text_to_anchor()` 与 `topic_terms_from_anchor()`。
- 将返回键读取改为 `bound_to_anchor` 与 `bound_text`。
- 未绑定时也保留 `terms`，避免后续 recent factual context 失去 topic hint。

## 替换方法
直接覆盖项目中的同路径文件即可。

## 建议先跑
```bash
$env:PYTHONPATH="."
python -m pytest -q
```

## 重点人工复测
- 文本输入不再直接报错
- “能给我一个可行的方案吗”优先绑定最近主题而不是旧话题
- “鲸鱼”类 follow-up 不再莫名跳回“架构解释”
