# Phase 2.2 补丁范围

这包重点解决两件事：

1. **当前项目/文件架构解释如何基于真实工程树回答**
   - 不再要求模型“凭感觉知道自己文件结构”
   - 改为由本地 `backend/app` 目录扫描生成真实快照，再注入 grounding

2. **保留轻微人格道歉态，但要求正文先贴事实**
   - 不再进一步强压 persona
   - 允许一句轻微道歉/陪伴口气
   - 但 system_explain 场景必须优先引用真实目录快照

这包**不处理**：
- queued/overlap 的 turn-token 硬隔离
- ASR 入口/VAD 前滚
- ToolBus
