# 2.3r：Constrained Social Generation

## 目标
这轮不是模板化回复，也不是放任式 fast path，而是“受约束的自由生成”。

## 修复点
- 新增 `social_ack`、`phatic_short_reply`、`social_boundary_feedback` 三类回合
- 低风险社交短句不再默认进入高压确认链
- 轻社交输入仍由模型生成，但加 social response contract，避免内部提示风格外露
- 社交短句不再写成强上下文锚点，减少后续死黏上题
- 边界反馈回合先收住、轻微致歉、把选择权还给用户，禁止继续沿旧社交锚点扩张

## 不做的事
- 不动 architecture grounding 主链
- 不重写语音流水线
- 不引入模板表替代生成
