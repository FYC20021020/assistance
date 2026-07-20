# P3.8.1a 兼容修补说明

这个修补包用于解决如下问题：

- 已覆盖 P3.8.1 浏览器麦克风页补丁
- 但当前主体代码仍停在 P3.7.1 或未合入 P3.8 的 `main.py`
- 导致 `GET /dev/realtime` 返回 404

根因：`/dev/realtime` 路由是在 P3.8 的 `backend/app/main.py` 中新增的，而 P3.8.1 本身只包含页面与测试文件。

本补丁包含：
- `backend/app/main.py`：补入 `/dev/realtime` 路由
- `backend/app/static/dev_realtime.html`：浏览器调试页
- `backend/tests/test_dev_realtime.py`：页面可用性测试

覆盖后重新运行：

```powershell
$env:PYTHONPATH="."
python -m pytest backend/tests/test_dev_realtime.py -q
```

若通过，再执行全量：

```powershell
$env:PYTHONPATH="."
python -m pytest -q
```
