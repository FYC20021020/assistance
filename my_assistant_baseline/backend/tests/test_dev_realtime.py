from fastapi.testclient import TestClient

import backend.app.main as main_module


def test_dev_realtime_page_available():
    client = TestClient(main_module.app)
    resp = client.get('/dev/realtime')
    assert resp.status_code == 200
    assert 'Realtime Dev Console' in resp.text
    assert 'ws://127.0.0.1:8000/ws/chat' in resp.text
    assert 'MediaRecorder' in resp.text
    assert 'getUserMedia' in resp.text
    assert '开始录音' in resp.text
    assert '停止并提交' in resp.text
    assert '开始自动监听' in resp.text
    assert '停止自动监听' in resp.text
    assert 'wakeWord' in resp.text


def test_dev_realtime_page_contains_busy_and_mic_guards():
    client = TestClient(main_module.app)
    resp = client.get('/dev/realtime')
    assert resp.status_code == 200
    assert 'turn already active' in resp.text
    assert 'maybeSendMicCommit' in resp.text
    assert '丢弃尾部音频块：session_id 为空' in resp.text
    assert 'uiTurnBusy' in resp.text
    assert 'updateUiLocks()' in resp.text
    assert 'monitorAutoListen' in resp.text
    assert 'barge-in requested' in resp.text
    assert 'owner phrase 只是文本门控' in resp.text


def test_dev_realtime_page_uses_summarized_logs_and_js_error_hook():
    client = TestClient(main_module.app)
    resp = client.get('/dev/realtime')
    assert resp.status_code == 200
    assert 'function summarizePayload' in resp.text
    assert '[js_error]' in resp.text
    assert '错误：' in resp.text
    assert 'tts_chunk session=' in resp.text
