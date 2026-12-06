"""The laptop side of Jarvis's body: a server the XIAO talks to, in XiaoZhi's protocol.

    uv run python -m jarvis --xiao

The XIAO (running XiaoZhi firmware with our board definition, firmware/jarvis-xiao-s3-sense)
hears its wake word ("Jarvis"), then streams its microphone here over Wi-Fi. This server:
  POST /xiaozhi/ota/   tells the XIAO where to connect (XiaoZhi asks this at start-up)
  GET  /xiaozhi/v1/    the live WebSocket: Opus audio in, and back out to the XIAO:
                       what you said (stt), Jarvis's mood (llm emotion) and words (tts)
The listening, pause handling, speech-to-text, thinking and voice are the same as on the
laptop (listen.py, llm.py, tts.py). Until the amplifier and speaker arrive (Phase 6), Jarvis's
voice plays from the laptop speakers.

Protocol: firmware/xiaozhi-esp32/docs/websocket.md and docs/ota.md (XiaoZhi 2.6.0).
"""

import asyncio
import ipaddress
import json
import socket
import threading
import time
import uuid

import numpy as np

from .camera import CameraError, CameraLink

RATE = 16000
BLOCK = 1600  # 0.1 s, the listener's block size

# Jarvis's moods, sent to the XIAO by name: its eyes (firmware/jarvis-xiao-s3-sense/jarvis_eyes.h)
# know these seven, plus "thinking" for the thinking state.
MOODS = ("neutral", "happy", "sad", "surprised", "curious", "sleepy", "angry")


def lan_address() -> str:
    """This laptop's address on the home network (not the VPN's)."""
    def usable(ip: str) -> bool:
        a = ipaddress.ip_address(ip)
        # 198.18.0.0/15 is the "fake IP" range VPN tools like Clash use.
        return a.is_private and not a.is_loopback and a not in ipaddress.ip_network("198.18.0.0/15")

    try:  # The interface used to reach the internet (no packet is actually sent).
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.168.1.1", 9))
            ip = s.getsockname()[0]
            if usable(ip):
                return ip
    except OSError:
        pass
    for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
        if usable(info[4][0]):
            return info[4][0]
    raise RuntimeError("Couldn't find this laptop's home-network address; set bridge: host.")


# Windows Mobile hotspot always gives the laptop this address on its own hotspot.
HOTSPOT_ADDRESS = "192.168.137.1"


def laptop_hotspot_on() -> bool:
    """Is Windows Mobile hotspot running (the laptop has 192.168.137.1)?"""
    try:
        return HOTSPOT_ADDRESS in {i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None,
                                                                         socket.AF_INET)}
    except OSError:
        return False


class OpusIn:
    """Decodes the XIAO's Opus frames (16 kHz mono, 60 ms) into 16 kHz float32 audio."""

    def __init__(self):
        import av

        self.av = av
        self.decoder = av.CodecContext.create("opus", "r")
        self.decoder.sample_rate = RATE
        self.decoder.layout = "mono"
        self.resampler = av.AudioResampler(format="flt", layout="mono", rate=RATE)

    def decode(self, packet: bytes) -> np.ndarray:
        out = []
        for frame in self.decoder.decode(self.av.Packet(packet)):
            for f in self.resampler.resample(frame):
                out.append(f.to_ndarray().reshape(-1))
        return np.concatenate(out).astype(np.float32) if out else np.zeros(0, np.float32)


class DeviceFace:
    """Shows Jarvis's state on the XIAO (and on the laptop's face window, if one is open).

    Jarvis.respond() drives a face with set_state/set_mood/set_caption; here those become
    XiaoZhi messages: tts start/stop (speaking), llm emotion (mood), stt and sentence text."""

    def __init__(self, local_face=None):
        self.local = local_face
        self.send = None  # Set per connection: a thread-safe "send this JSON" function.
        self.speaking = False
        self.thinking = False
        self.mood = "neutral"

    def _send(self, msg: dict) -> None:
        if self.send:
            self.send(msg)

    def set_state(self, state: str) -> None:
        if self.local:
            self.local.set_state(state)
        # The XIAO has no thinking state of its own, so it is sent as the emotion "thinking";
        # sending the mood again ends it. A mood that arrives while thinking waits until then.
        if state == "thinking" and not self.thinking:
            self.thinking = True
            self._send({"type": "llm", "emotion": "thinking"})
        elif state != "thinking" and self.thinking:
            self.thinking = False
            self._send({"type": "llm", "emotion": self.mood})
        if state == "speaking" and not self.speaking:
            self.speaking = True
            self._send({"type": "tts", "state": "start"})
        elif state in ("idle", "listening") and self.speaking:
            self.speaking = False
            self._send({"type": "tts", "state": "stop"})

    def set_mood(self, mood: str) -> None:
        if self.local:
            self.local.set_mood(mood)
        self.mood = mood if mood in MOODS else "neutral"
        if not self.thinking:
            self._send({"type": "llm", "emotion": self.mood})

    def set_caption(self, text: str) -> None:
        if self.local:
            self.local.set_caption(text)
        if text.startswith("You: "):
            self._send({"type": "stt", "text": text[5:]})
        elif text.startswith("Looking up"):
            self._say(text)

    def show_reply(self, text: str) -> None:
        """Jarvis's whole reply, shown as a subtitle on the XIAO."""
        if self.local:
            self.local.set_caption(f"Jarvis: {text[:60]}")
        self._say(text)

    def _say(self, text: str) -> None:
        # XiaoZhi shows subtitles while speaking, so "speaking" must be announced first.
        if not self.speaking:
            self.speaking = True
            self._send({"type": "tts", "state": "start"})
        self._send({"type": "tts", "state": "sentence_start", "text": text})

    def close(self) -> None:
        if self.local:
            self.local.close()


class Bridge:
    def __init__(self, jarvis, cfg: dict, face: DeviceFace):
        from .listen import Listener

        b = cfg.get("bridge", {})
        # The XIAO has its own wake word ("Jarvis"); trim that, not the laptop's "Hey Jarvis",
        # from the start of what was heard.
        cfg = {**cfg, "wake": {**cfg["wake"], "enabled": True,
                               "phrases": b.get("wake_phrases", ["hey jarvis", "jarvis"])}}
        jarvis.cfg = cfg
        self.jarvis, self.cfg, self.face = jarvis, cfg, face
        self.port = b.get("port", 8765)
        self.host = b.get("host") or lan_address()
        h = cfg["hands_free"]
        self.start_timeout = h["start_timeout_s"]
        self.follow_up_s = h["follow_up_s"]
        self.loop: asyncio.AbstractEventLoop | None = None
        self.ws = None
        self.session = ""  # Id of the current XIAO connection (used in its MCP messages).
        self.vision_url = ""  # Where the XIAO uploads photos (set when it connects).
        self.camera = CameraLink()
        jarvis.brain.tools.camera = self.snapshot  # Gives Jarvis's use_camera tool its eye.
        self.replied = False  # The next "listen start" is a follow-up after a reply.
        self.listener = Listener(cfg, None, self._on_listening, self._on_audio, self._on_cancel,
                                 transcribe=jarvis.ears.transcribe, mic=False)

    # ---- From the listener (worker threads) ----
    def _on_listening(self) -> None:
        pass  # The XIAO shows "listening" itself.

    def _on_audio(self, audio, t_end, turn) -> None:
        if len(audio):  # How loud the XIAO's microphone is (for tuning its gain and wake word).
            peak = float(np.abs(audio).max())
            loud = np.sort(np.abs(audio))[int(len(audio) * 0.99)]
            print(f"   [XIAO mic level: peak {peak:.3f}, loud parts {loud:.3f} "
                  f"({20 * np.log10(max(loud, 1e-6)):.0f} dB below full scale)]", flush=True)
        if self.listener.last_waited >= 0.1:
            print(f"   [you might not have finished, so I waited {self.listener.last_waited:.1f} s longer]",
                  flush=True)
        heard = self.jarvis.hear(audio, t_end, self.listener.last_text)
        if heard == "wake":  # Only the wake word was heard: keep listening for the question.
            self.listener.begin(self.start_timeout)
        elif heard == "answered":
            self.replied = True  # The XIAO now goes back to listening and says so.
        else:
            self._hang_up("nothing heard")

    def _on_cancel(self) -> None:
        self._hang_up("no more questions")

    def _hang_up(self, why: str) -> None:
        print(f"   [{why}: the XIAO goes back to waiting for \"Jarvis\"]", flush=True)
        self.listener.stop()
        if self.loop and self.ws is not None:
            asyncio.run_coroutine_threadsafe(self.ws.close(), self.loop)

    def _send_threadsafe(self, msg: dict) -> None:
        ws, loop = self.ws, self.loop
        if ws is not None and loop is not None and not ws.closed:
            asyncio.run_coroutine_threadsafe(ws.send_str(json.dumps(msg, ensure_ascii=False)), loop)

    # ---- HTTP: where to connect ----
    async def ota(self, request):
        from aiohttp import web

        try:
            info = await request.json()
        except Exception:
            info = {}
        version = (info.get("application") or {}).get("version", "")
        print(f"   [XIAO checked in: {request.headers.get('User-Agent', '?')}, "
              f"IP {(info.get('board') or {}).get('ip', request.remote)}]", flush=True)
        offset = int(-time.timezone / 60 if not time.localtime().tm_isdst else -time.altzone / 60)
        # Tell the XIAO to connect back to the address it just reached us on: the laptop's
        # address changes between networks (campus Wi-Fi, phone hotspot), this never goes stale.
        sock = request.transport.get_extra_info("sockname") if request.transport else None
        host = self.cfg.get("bridge", {}).get("host") or (sock[0] if sock else self.host)
        return web.json_response({
            "websocket": {"url": f"ws://{host}:{self.port}/xiaozhi/v1/", "token": "jarvis"},
            "server_time": {"timestamp": int(time.time() * 1000), "timezone_offset": offset},
            "firmware": {"version": version, "url": ""},  # No firmware updates from here.
        })

    async def ota_activate(self, request):
        from aiohttp import web

        return web.json_response({})  # Nothing to activate: this is Kaylum's own server.

    async def health(self, request):
        from aiohttp import web

        return web.Response(text="Jarvis bridge is running.\n")

    # ---- WebSocket: the conversation ----
    async def websocket(self, request):
        from aiohttp import WSMsgType, web

        ws = web.WebSocketResponse(heartbeat=30)
        await ws.prepare(request)
        if self.ws is not None and not self.ws.closed:
            await self.ws.close()  # One XIAO at a time; the newest connection wins.
        self.ws = ws
        self.face.send = self._send_threadsafe
        self.replied = False
        opus = OpusIn()
        pending = np.zeros(0, np.float32)
        session = uuid.uuid4().hex[:8]
        self.session = session
        # The XIAO uploads photos to the address it just reached us on.
        sock = request.transport.get_extra_info("sockname") if request.transport else None
        self.vision_url = f"http://{sock[0] if sock else self.host}:{self.port}/xiaozhi/vision"
        print(f"\n   [XIAO connected from {request.remote}]", flush=True)
        try:
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    pending = np.concatenate([pending, opus.decode(msg.data)])
                    while len(pending) >= BLOCK:
                        self.listener.feed(pending[:BLOCK])
                        pending = pending[BLOCK:]
                elif msg.type == WSMsgType.TEXT:
                    await self._on_message(ws, json.loads(msg.data), session)
        finally:
            if self.ws is ws:
                self.ws = None
                self.listener.stop()
            print("   [XIAO disconnected]", flush=True)
        return ws

    async def _on_message(self, ws, m: dict, session: str) -> None:
        kind = m.get("type")
        if kind == "hello":
            await ws.send_str(json.dumps({
                "type": "hello", "transport": "websocket", "session_id": session,
                "audio_params": {"format": "opus", "sample_rate": 24000, "channels": 1,
                                 "frame_duration": 60}}))
            # Tell the XIAO where to send photos (it remembers this for the connection).
            await ws.send_str(json.dumps(self.camera.initialize_message(self.vision_url, session)))
        elif kind == "mcp":
            self.camera.on_mcp(m.get("payload") or {})
        elif kind == "listen":
            state = m.get("state")
            if state == "detect":
                print(f"\n   [XIAO heard the wake word: {m.get('text', '')}]", flush=True)
            elif state == "start":
                # After a reply this is the follow-up window; otherwise the question after the wake word.
                follow_up = self.replied
                self.replied = False
                if follow_up:
                    print(f"   [listening for {self.follow_up_s:g} s more: just talk, no need for the wake word]",
                          flush=True)
                self.listener.begin(self.follow_up_s if follow_up else self.start_timeout,
                                    ignore_s=0.3 if follow_up else 0.0)
            elif state == "stop":
                self.listener.finish()  # Button released (manual mode): that's the question.
        elif kind == "abort":
            if self.jarvis.voice and self.jarvis.voice.speaking:
                self.jarvis.voice.stop()  # Pressed the button while Jarvis was talking.

    def snapshot(self, question: str = "What is in front of you?", timeout: float = 15.0) -> bytes:
        """Ask the XIAO for a photo; returns the JPEG. Call from a worker thread (not the event
        loop). Raises CameraError if no XIAO is connected or it can't take the photo."""
        ws, loop = self.ws, self.loop
        if ws is None or ws.closed or loop is None:
            raise CameraError("the XIAO isn't connected (say \"Jarvis\" first)")
        fut = asyncio.run_coroutine_threadsafe(
            self.camera.take_photo(ws.send_str, self.session, question, timeout), loop)
        return fut.result(timeout + 5)

    def run(self) -> None:
        from aiohttp import web

        app = web.Application()
        app.router.add_post("/xiaozhi/vision", self.camera.upload)
        app.router.add_post("/xiaozhi/ota/", self.ota)
        app.router.add_post("/xiaozhi/ota/activate", self.ota_activate)
        app.router.add_get("/xiaozhi/ota/", self.health)
        app.router.add_get("/xiaozhi/v1/", self.websocket)
        app.router.add_get("/xiaozhi/v1", self.websocket)

        async def main():
            self.loop = asyncio.get_running_loop()
            runner = web.AppRunner(app)
            await runner.setup()
            await web.TCPSite(runner, "0.0.0.0", self.port).start()
            # The XIAO normally uses the laptop's own Mobile hotspot (a phone hotspot dropped
            # 25-70% of messages between them), where the laptop is always 192.168.137.1.
            host = HOTSPOT_ADDRESS if laptop_hotspot_on() else self.host
            where = ("on the laptop's Mobile hotspot" if host == HOTSPOT_ADDRESS else
                     "Mobile hotspot is OFF, so on this network (turn the hotspot on for the XIAO)")
            print(f"\nJarvis is waiting for the XIAO, {where}. Its setup address (OTA URL) is:\n"
                  f"   http://{host}:{self.port}/xiaozhi/ota/\n"
                  f"Say \"Jarvis\" to the XIAO, or press its BOOT button, then speak. "
                  f"Press Ctrl+C to stop.\n", flush=True)
            await asyncio.Event().wait()

        asyncio.run(main())


def run(jarvis, cfg: dict, face: DeviceFace) -> None:
    Bridge(jarvis, cfg, face).run()
