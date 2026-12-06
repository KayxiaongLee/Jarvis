"""Tests jarvis/camera.py against a pretend XIAO (no hardware, no models).

    uv run python bench/test_camera_link.py

The pretend XIAO behaves like XiaoZhi's firmware: it stores the vision address from the
"initialize" message, and on a "self.camera.take_photo" call it POSTs a multipart upload
(fields "question" and "file", with the bearer token) and then answers the call.
"""

import asyncio
import json
import sys
from pathlib import Path

import aiohttp
from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jarvis.camera import CameraError, CameraLink  # noqa: E402

FAKE_JPEG = b"\xff\xd8\xff\xe0" + bytes(range(256)) * 40 + b"\xff\xd9"  # Starts like a JPEG.


async def fake_xiao(url: str, mode: str, results: dict) -> None:
    """mode: ok | error | silent | bad_token | not_jpeg"""
    async with aiohttp.ClientSession() as http, http.ws_connect(url) as ws:
        vision = None
        async for m in ws:
            if m.type != aiohttp.WSMsgType.TEXT:
                continue
            msg = json.loads(m.data)
            if msg.get("type") != "mcp":
                continue
            p = msg["payload"]
            if p["method"] == "initialize":
                vision = p["params"]["capabilities"]["vision"]
                results["vision"] = vision
                reply = {"jsonrpc": "2.0", "id": p["id"], "result": {"protocolVersion": "2024-11-05"}}
                await ws.send_str(json.dumps({"type": "mcp", "payload": reply}))
            elif p["method"] == "tools/call":
                assert p["params"]["name"] == "self.camera.take_photo"
                question = p["params"]["arguments"]["question"]
                if mode == "silent":
                    continue
                if mode == "error":
                    reply = {"jsonrpc": "2.0", "id": p["id"], "error": {"code": -32000,
                                                                       "message": "Failed to capture photo"}}
                else:
                    form = aiohttp.FormData()
                    form.add_field("question", question)
                    form.add_field("file", FAKE_JPEG if mode != "not_jpeg" else b"hello",
                                   filename="camera.jpg", content_type="image/jpeg")
                    token = "wrong" if mode == "bad_token" else vision["token"]
                    async with http.post(vision["url"], data=form,
                                         headers={"Authorization": f"Bearer {token}"}) as r:
                        results["status"] = r.status
                        body = await r.text()
                    ok = r.status == 200
                    reply = {"jsonrpc": "2.0", "id": p["id"], "result": {
                        "content": [{"type": "text", "text": body if ok else "Failed to upload photo"}],
                        "isError": not ok}}
                await ws.send_str(json.dumps({"type": "mcp", "payload": reply}))
                return


async def run_case(mode: str, timeout: float = 5.0) -> dict:
    cam = CameraLink()
    ready = asyncio.Event()
    conn: dict = {}
    results: dict = {}

    async def ws_handler(request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        conn["ws"] = ws
        port = request.transport.get_extra_info("sockname")[1]
        await ws.send_str(json.dumps(cam.initialize_message(f"http://127.0.0.1:{port}/xiaozhi/vision", "s1")))
        ready.set()
        async for m in ws:
            if m.type == web.WSMsgType.TEXT:
                msg = json.loads(m.data)
                if msg.get("type") == "mcp":
                    cam.on_mcp(msg["payload"])
        return ws

    app = web.Application()
    app.router.add_get("/ws", ws_handler)
    app.router.add_post("/xiaozhi/vision", cam.upload)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    xiao = asyncio.create_task(fake_xiao(f"http://127.0.0.1:{port}/ws", mode, results))
    try:
        await asyncio.wait_for(ready.wait(), 5)
        await asyncio.sleep(0.2)  # Let the pretend XIAO store the vision address.
        try:
            results["photo"] = await cam.take_photo(
                lambda s: conn["ws"].send_str(s), "s1", "What am I holding?", timeout=timeout)
        except CameraError as e:
            results["error"] = str(e)
        await asyncio.wait_for(asyncio.shield(xiao), 2) if mode != "silent" else None
    finally:
        xiao.cancel()
        await runner.cleanup()
    return results


async def main() -> None:
    failures = []

    def check(name: str, cond: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if cond else 'FAIL'} {name} {detail}")
        if not cond:
            failures.append(name)

    print("photo taken")
    r = await run_case("ok")
    check("the XIAO got the vision address and token", r.get("vision", {}).get("token") == "jarvis", str(r.get("vision")))
    check("the JPEG arrives unchanged", r.get("photo") == FAKE_JPEG)
    check("the upload was answered with 200", r.get("status") == 200)

    print("the XIAO says it failed")
    r = await run_case("error")
    check("a CameraError with its message, quickly", r.get("error") == "Failed to capture photo", str(r.get("error")))

    print("the XIAO never answers")
    r = await run_case("silent", timeout=1.0)
    check("a CameraError after the timeout", "no photo arrived" in r.get("error", ""), str(r.get("error")))

    print("bad uploads")
    r = await run_case("bad_token")
    check("wrong token is refused (401), no photo", r.get("status") == 401 and "photo" not in r, str(r.get("status")))
    r = await run_case("not_jpeg")
    check("a non-JPEG is refused (400), no photo", r.get("status") == 400 and "photo" not in r, str(r.get("status")))

    print("PASS" if not failures else f"FAIL: {failures}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    asyncio.run(main())
