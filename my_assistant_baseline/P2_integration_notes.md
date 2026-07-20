# P2 接入说明（给 main.py / orchestrator 用）

## 1. 在 main.py 初始化时新增

```python
from backend.app.core.router import AssistantRouter
from backend.app.core.session_state import SessionState
from backend.app.models.router import ModelRouter

model_router = ModelRouter.from_yaml("runtime/configs/models.yaml")
assistant_router = AssistantRouter(
    persona_registry=persona_registry,
    model_router=model_router,
)
session_states: dict[str, SessionState] = {}
```

## 2. 在 /chat 里先做路由，再调用 orchestrator

```python
state = session_states.get(req.session_id) or SessionState(
    session_id=req.session_id,
    workspace_id=req.workspace_id,
    active_persona_id=req.persona_id,
)

decision = assistant_router.resolve(
    user_text=req.message,
    current_persona_id=state.active_persona_id,
    requested_model=req.model,
    session_state=state,
)

state.bump_turn(req.message)
assistant_router.apply_to_state(decision, state)
session_states[req.session_id] = state

result = orchestrator.handle_user_message(
    session_id=req.session_id,
    text=req.message,
    persona_id=decision.resolved_persona_id,
    workspace_id=req.workspace_id,
    model=decision.selected_model_name,
    remember=req.remember,
    auto_candidate=req.auto_candidate,
)
```

## 3. 把 route 信息补回响应体

你可以在 `ChatResponse` 里新增字段：

- `model_alias`
- `model_name`
- `model_tier`
- `route_reason`
- `triggered_by`

这样前端调试时会非常直观。
