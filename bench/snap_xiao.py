"""Takes photos from the real XIAO, with no models loaded. For testing the camera.

    uv run python bench/snap_xiao.py [--out FOLDER] [--count 3]

Stop Jarvis first (this uses the same port, 8765). Then say "Jarvis" to the XIAO (or press
BOOT): it connects, and this takes --count photos about 4 s apart, saving them in FOLDER.
Photos stay on this laptop. Ctrl+C to stop.
"""

import argparse
import asyncio
import json
import sys
import time
import uuid
from pathlib import Path

from aiohttp import WSMsgType, web

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jarvis.bridge import HOTSPOT_ADDRESS, laptop_hotspot_on  # noqa: E402
from jarvis.camera import CameraError, CameraLink  # noqa: E402

PORT = 8765


async def main(out: Path, count: int, question: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    cam = CameraLink()

    async def ota(request):
        sock = request.transport.get_extra_info("sockname")
        print(f"[XIAO checked in from {request.remote}]", flush=True)
        return web.json_response({
            "websocket": {"url": f"ws://{sock[0]}:{PORT}/xiaozhi/v1/", "token": "jarvis"},
            "server_time": {"timestamp": int(time.time() * 1000), "timezone_offset": 480},
            "firmware": {"version": "", "url": ""}})

    async def ws_handler(request):
        ws = web.WebSocketResponse(heartbeat=30)
        await ws.prepare(request)
        session = uuid.uuid4().hex[:8]
        sock = request.transport.get_extra_info("sockname")
        url = f"http://{sock[0]}:{PORT}/xiaozhi/vision"
        print(f"[XIAO connected from {request.remote}; photos go to {url}]", flush=True)

        async def photos():
            await asyncio.sleep(1.5)  # Let it finish its hello and our initialize.
            for i in range(count):
                t0 = time.perf_counter()
                try:
                    jpeg = await cam.take_photo(ws.send_str, session, question, timeout=20)
                except CameraError as e:
                    print(f"[photo {i + 1} FAILED: {e}]", flush=True)
                else:
                    path = out / f"xiao_{time.strftime('%H%M%S')}_{i + 1}.jpg"
                    path.write_bytes(jpeg)
                    print(f"[photo {i + 1}: {len(jpeg) / 1000:.0f} kB in {time.perf_counter() - t0:.1f} s -> {path}]",
                          flush=True)
                await asyncio.sleep(4)
            print("[done; Ctrl+C to stop, or say Jarvis again]", flush=True)

        task = asyncio.create_task(photos())
        try:
            async for m in ws:
                if m.type != WSMsgType.TEXT:
                    continue  # The XIAO's microphone audio: not needed here.
                msg = json.loads(m.data)
                if msg.get("type") == "hello":
                    await ws.send_str(json.dumps({
                        "type": "hello", "transport": "websocket", "session_id": session,
                        "audio_params": {"format": "opus", "sample_rate": 24000, "channels": 1,
                                         "frame_duration": 60}}))
                    await ws.send_str(json.dumps(cam.initialize_message(url, session)))
                elif msg.get("type") == "mcp":
                    cam.on_mcp(msg.get("payload") or {})
        finally:
            task.cancel()
            print("[XIAO disconnected]", flush=True)
        return ws

    app = web.Application()
    app.router.add_post("/xiaozhi/ota/", ota)
    app.router.add_post("/xiaozhi/ota/activate", lambda r: web.json_response({}))
    app.router.add_get("/xiaozhi/v1/", ws_handler)
    app.router.add_post("/xiaozhi/vision", cam.upload)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    where = "on the laptop's Mobile hotspot" if laptop_hotspot_on() else \
        f"WARNING: Mobile hotspot is OFF ({HOTSPOT_ADDRESS} not found)"
    print(f"Waiting for the XIAO {where}. Say \"Jarvis\" (or press BOOT). Photos go to {out}\n", flush=True)
    await asyncio.Event().wait()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "snaps"))
    ap.add_argument("--count", type=int, default=3)
    ap.add_argument("--question", default="What is in front of you?")
    a = ap.parse_args()
    try:
        asyncio.run(main(Path(a.out), a.count, a.question))
    except KeyboardInterrupt:
        pass
