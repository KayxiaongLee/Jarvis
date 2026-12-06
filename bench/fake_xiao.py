"""Pretend to be the XIAO, to test the bridge without hardware.

    (in one terminal)  uv run python -m jarvis --xiao --no-face
    (in another)       uv run python bench/fake_xiao.py [--host 192.168.x.y]

Does what XiaoZhi 2.6.0 does: asks the setup address (OTA) where to connect, opens the
WebSocket, says hello, reports the wake word, streams a spoken question as 60 ms Opus frames
in real time, then stays quiet in the follow-up window. Prints every message the bridge sends.
PASS needs: hello, stt with the question, an emotion, tts start/sentence/stop, and the bridge
hanging up after the follow-up window.
"""

import argparse
import asyncio
import fractions
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jarvis import config  # noqa: E402

RATE = 16000
FRAME = RATE * 60 // 1000  # 960 samples


def speech(text: str) -> np.ndarray:
    from kokoro_onnx import Kokoro

    from jarvis.config import project_path

    cfg = config.load()
    k = Kokoro(project_path(cfg["tts"]["kokoro_model"]), project_path(cfg["tts"]["kokoro_voices"]))
    a, r = k.create(text, voice="am_michael")
    a = np.interp(np.linspace(0, len(a), int(len(a) * RATE / r), endpoint=False), np.arange(len(a)), a)
    return (a * 0.6).astype(np.float32)


def opus_frames(audio: np.ndarray) -> list[bytes]:
    import av

    enc = av.CodecContext.create("libopus", "w")
    enc.sample_rate, enc.layout, enc.format = RATE, "mono", "s16"
    enc.options = {"frame_duration": "60", "application": "voip"}
    enc.time_base = fractions.Fraction(1, RATE)
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
    pcm = np.concatenate([pcm, np.zeros(-len(pcm) % FRAME, np.int16)])
    out = []
    for i in range(0, len(pcm), FRAME):
        f = av.AudioFrame.from_ndarray(pcm[i:i + FRAME][None, :], format="s16", layout="mono")
        f.sample_rate, f.pts = RATE, i
        out += [bytes(p) for p in enc.encode(f)]
    return out


async def main(host: str, port: int, question: str) -> None:
    import aiohttp

    frames = opus_frames(np.concatenate([speech(question), np.zeros(int(2.5 * RATE), np.float32)]))
    got: list[dict] = []
    t0 = time.perf_counter()
    log = lambda s: print(f"  {time.perf_counter() - t0:5.1f}s  {s}", flush=True)  # noqa: E731
    async with aiohttp.ClientSession() as http:
        async with http.post(f"http://{host}:{port}/xiaozhi/ota/", json={
                "application": {"version": "2.6.0"}, "board": {"ip": "fake"}},
                headers={"User-Agent": "jarvis-xiao-s3-sense/2.6.0"}) as r:
            ota = await r.json()
        log(f"setup answer: connect to {ota['websocket']['url']}")
        async with http.ws_connect(ota["websocket"]["url"]) as ws:
            await ws.send_str(json.dumps({"type": "hello", "version": 1, "transport": "websocket",
                                          "audio_params": {"format": "opus", "sample_rate": 16000,
                                                           "channels": 1, "frame_duration": 60}}))

            async def reader():
                async for m in ws:
                    if m.type == aiohttp.WSMsgType.TEXT:
                        msg = json.loads(m.data)
                        got.append(msg)
                        log(f"<- {msg}")
                        if msg.get("type") == "tts" and msg.get("state") == "stop":
                            # Like the XIAO in auto mode: back to listening, and say so.
                            await ws.send_str(json.dumps({"type": "listen", "state": "start", "mode": "auto"}))
                            log("-> listen start (follow-up window; staying quiet)")
                log("bridge hung up")

            task = asyncio.create_task(reader())
            await asyncio.sleep(0.3)
            await ws.send_str(json.dumps({"type": "listen", "state": "detect", "text": "Hey Jarvis"}))
            await ws.send_str(json.dumps({"type": "listen", "state": "start", "mode": "auto"}))
            log(f"-> streaming {question!r} ({len(frames)} frames)")
            for f in frames:
                await ws.send_bytes(f)
                await asyncio.sleep(0.06)  # Real time, like the microphone.
            await asyncio.wait_for(task, timeout=120)

    kinds = [(m.get("type"), m.get("state")) for m in got]
    stt = [m["text"] for m in got if m.get("type") == "stt"]
    ok = (("hello", None) in kinds and stt and ("llm", None) in kinds
          and ("tts", "start") in kinds and ("tts", "sentence_start") in kinds and ("tts", "stop") in kinds)
    print(f"heard as: {stt}")
    print("PASS" if ok else "FAIL")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--question", default="What's your favourite thing about the desk?")
    a = ap.parse_args()
    asyncio.run(main(a.host, a.port, a.question))
