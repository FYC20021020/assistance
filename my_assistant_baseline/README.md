# my_assistant

本项目是一个**本地优先（local-first）**、**隐私优先（privacy-first）**的个人助手后端内核。  
当前阶段重点不是“花哨前端”，而是把下面几件事先做稳：

1. 事件日志（event log）与快照（snapshot）可追踪。
2. 记忆写入、候选化、清理、压缩具备治理能力。
3. persona（角色）与 voice profile（声音画像）从硬编码走向外置配置。
4. 为后续的 **4B 前台人格层 + 8B 主助手增强层 + STT/TTS** 预留稳定接口。

---

## 当前项目定位

这不是最终的语音陪伴版，也不是最早的最小 Demo。  
它对应的是一个**治理型后端内核中期版**：

- 已完成：
  - event log / snapshot
  - memory classifier / writer / retriever / cleanup / compactor
  - privacy redaction 与基本 policy engine
  - persona registry 与 voice profile 外置结构
  - FastAPI 基本接口
- 未完成：
  - 4B / 8B 模型分层与自动路由
  - STT / TTS / transcript store
  - 流式语音交互
  - 前端桌面化封装

---

## 目录说明

```text
my_assistant/
├─ backend/
│  ├─ app/
│  │  ├─ core/             # 编排层 / 路由层 / 会话状态
│  │  ├─ governance/       # 治理策略
│  │  ├─ memory/           # 记忆分类、写入、检索、清理、压缩
│  │  ├─ models/           # 本地模型适配与路由
│  │  ├─ observability/    # 日志脱敏、可观测性
│  │  ├─ persona/          # persona profile 与 registry
│  │  ├─ schemas/          # API schema
│  │  ├─ storage/          # event log / snapshot
│  │  └─ main.py           # FastAPI 入口
│  ├─ data/
│  │  ├─ memory/
│  │  └─ voices/
│  └─ tests/
├─ data/
│  ├─ db/
│  ├─ logs/
│  └─ snapshots/
├─ docs/
├─ runtime/
│  └─ configs/
└─ scripts/
```

---

## 必须先补齐的文件

### P0：缺了就会影响真实 `/chat`

下面这些 persona 文件必须存在，否则 `PersonaRegistry` 回退到 `core.json` 时会直接失败：

```text
backend/data/personas/core.json
backend/data/personas/omniscient.json
backend/data/personas/companion_main.json
```

### P1：工程包装层

- `README.md`
- `pyproject.toml`
- `docs/architecture_v1.md`

### P2：后续 4B/8B 升级桥

- `backend/app/models/router.py`
- `backend/app/core/router.py`
- `backend/app/core/session_state.py`

---

## 本地开发启动

### 1. 安装依赖

推荐 Python 3.10 或 3.11。

```bash
pip install -e ".[dev]"
```

### 2. 启动 Ollama（示例）

确保本地已有模型，例如：

```bash
ollama run qwen3:8b
```

默认后端会访问：

```text
http://localhost:11434/api
```

### 3. 启动 API

```bash
uvicorn backend.app.main:app --reload
```

### 4. 健康检查

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/doctor
curl http://127.0.0.1:8000/status
```

---

## 当前可用接口

### 系统接口
- `GET /health`
- `GET /doctor`
- `GET /status`

### 记忆接口
- `GET /memory/status`
- `GET /memory/candidates`
- `POST /memory/candidates/review`
- `POST /maintenance/run`

### persona 接口
- `GET /personas`
- `GET /personas/{persona_id}`

### 对话接口
- `POST /chat`

示例：

```json
{
  "message": "记住我更喜欢偏冷色调的界面。",
  "session_id": "dev-session-001",
  "persona_id": "core",
  "workspace_id": "default",
  "remember": true,
  "auto_candidate": true
}
```

---

## 测试

本项目的 `pyproject.toml` 已经为 pytest 配好了 `pythonpath = ["."]`，所以不需要再手工写 `PYTHONPATH=.`。

```bash
pytest
```

如果只测核心链路：

```bash
pytest backend/tests/test_chat_flow.py
pytest backend/tests/test_candidate_memory_v3.py
```

---

## 下一阶段目标（P3）

P3 不是单纯“再接一个更大的模型”，而是把系统真正拆成两层：

### 第一层：前台人格层（4B）
负责：
- 日常陪聊
- 快速响应
- 低时延语音对话
- 角色感表达

### 第二层：主助手增强层（8B）
负责：
- 复杂解释
- 深度分析
- 代码/架构问题
- 长上下文梳理
- 明确触发后的高质量回答

### 配套新增能力
- transcript store（保留文字轨迹）
- STT（语音转文字）
- TTS（文字转语音）
- streaming reply（边生成边播）

---

## 设计原则

1. **先稳内核，再上语音。**  
   如果日志、快照、记忆、路由都没收束，语音只会把问题放大。

2. **前台低时延，后台高能力。**  
   不是所有轮次都值得用 8B；否则你现在的实时语音目标很难成立。

3. **persona 与 model 解耦。**  
   persona 决定“怎么说”；model tier 决定“用多强的算力说”。

4. **文字轨迹不能丢。**  
   即使以语音为主，也要保留 transcript，方便你回顾、查错和做长期记忆治理。

---

## 当前最推荐的落地顺序

1. 补齐 persona JSON。
2. 接入本次提供的 P1 / P2 文件。
3. 在 `main.py` 中把 `AssistantRouter` 和 `ModelRouter` 串起来。
4. 把默认前台模型降到 4B。
5. 用显式触发词和复杂度判定切换 8B。
6. 再进入 STT / TTS / streaming 语音链路。

---

## 备注

这份 README 刻意写得偏工程说明书，而不是宣传文案。  
你的项目现在最缺的不是“讲故事”，而是任何一个月后回头看还能迅速接起来的**自说明能力**。
