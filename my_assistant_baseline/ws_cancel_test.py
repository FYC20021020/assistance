import asyncio
import json
import websockets

async def main():
    uri = "ws://127.0.0.1:8000/ws/chat"
    session_id = "cancel-demo-1"

    async with websockets.connect(uri) as ws:
        # 建连确认
        raw = await ws.recv()
        print("RECV:", raw)

        # 发文本输入
        await ws.send(json.dumps({
            "type": "text_input",
            "payload": {
                "session_id": session_id,
                "message": "请非常详细地分十个部分分析实时语音助手系统架构，每一部分都展开说明并举例，不要简写。",
                "persona_id": "companion_main",
                "workspace_id": "default",
                "enable_transcript": True,
                "agent_preference": "core",
                "prefer_low_latency": False,
                "resume_session": True,
                "reset_session": True
            }
        }))

        delta_count = 0
        cancelled = False
        saw_final = False

        while True:
            raw = await ws.recv()
            print("RECV:", raw)
            obj = json.loads(raw)

            t = obj.get("type")
            payload = obj.get("payload", {})

            if t == "delta":
                delta_count += 1

                # 收到第 3 个 chunk 再取消，确保是“中途打断”
                if delta_count == 3 and not cancelled:
                    await ws.send(json.dumps({
                        "type": "cancel_turn",
                        "payload": {
                            "session_id": session_id
                        }
                    }))
                    print("SEND: cancel_turn")
                    cancelled = True

            elif t == "final":
                saw_final = True
                print("FINAL STATUS:", payload.get("status"))
                print("PARTIAL REPLY:", payload.get("partial_reply"))

            elif t == "state":
                # 一定要等到 busy=false 再结束
                if payload.get("busy") is False:
                    print("END: session idle")
                    break

            elif t == "error":
                print("ERROR:", payload)
                break

asyncio.run(main())