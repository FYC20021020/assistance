# Phase 2.2 测试计划

## 自动化
```powershell
$env:PYTHONPATH="."
python -m pytest -q backend/tests/test_phase22_architecture_grounding.py
```

## 手工测试 1｜文件架构解释
输入：
- `你帮我解释一下现在的 backend/app 文件架构吧`
- `按 backend/app 里的模块来讲`

通过标准：
- 回答里优先贴 `backend/app` 真实目录
- 至少能较稳定提到真实存在的模块，如 `audio/`、`core/`、`memory/`、`models/`、`persona/`、`storage/`
- 如果没把握，不会继续编造 DeepSpeech/Kaldi/BERT 之类未接入技术栈

不通过标准：
- 仍然以“语音交互层 / NLP / 任务处理层”通用模板为主
- 编造当前仓库不存在的中心模块

## 手工测试 2｜纠错后再次问文件架构
流程：
1. 先让它解释一次文件架构
2. 再输入：`你刚才还是有点跑偏，我问的是现在这个项目的 backend/app 目录结构`

通过标准：
- 纠错后能回到真实目录快照
- 不会主要围绕旧错误主题继续跑
