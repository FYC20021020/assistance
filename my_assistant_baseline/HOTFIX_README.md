修复 router._looks_anchor_followup() 仍把 current_topic 字符串传给 context_binding 函数，导致短句 follow-up 分支报错：

`'str' object has no attribute 'get'`

同时把旧返回键名 `should_bind` 改成当前实现的 `bound_to_anchor`。
