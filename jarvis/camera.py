"""Jarvis's eye, laptop side: asks the XIAO for a photo and receives it.

How XiaoZhi's camera works (firmware 2.6.0, docs/mcp-protocol.md "Legacy flow"):
  1. When the XIAO connects, we send an MCP "initialize" whose capabilities.vision.url is an
     address on this laptop. The XIAO remembers it.
  2. To look, we send an MCP tools/call for "self.camera.take_photo".
  3. The XIAO captures a frame, encodes a JPEG and POSTs it (multipart: "question" and "file")
     to that address, then waits for the HTTP answer. So the answer must be immediate: we only
     store the JPEG and say ok. The slow part (the model reading the picture) happens afterwards.
  4. The XIAO then replies to the tools/call with the HTTP answer's text as the tool result.

The XIAO is only connected during a conversation (after "Jarvis" until Jarvis hangs up), so a
photo can only be taken then.
"""

import asyncio
import json
import time

VISION_TOKEN = "jarvis"  # The XIAO sends it back as "Authorization: Bearer ..."; not a real secret.
MAX_PHOTO_BYTES = 2_000_000  # A 640x480 JPEG is about 30-60 kB; refuse anything absurd.


class CameraError(Exception):
    """The XIAO couldn't take or send a photo (the message says why)."""


def shrink_jpeg(jpeg: bytes, width: int) -> bytes:
    """The same photo, `width` pixels wide. The model reads a picture at about 50 ms per image
    token on this CPU: 320 wide takes ~5 s, the XIAO's full 640 wide takes ~16 s (6 Dec 2026),
    and the descriptions stay good when small. Uses PyAV (already needed for the XIAO's audio)."""
    import io
    from fractions import Fraction

    import av

    with av.open(io.BytesIO(jpeg)) as container:
        frame = next(container.decode(video=0))
    if frame.width <= width:
        return jpeg
    height = width * frame.height // frame.width // 2 * 2
    frame = frame.reformat(width=width, height=height, format="yuvj420p")
    enc = av.CodecContext.create("mjpeg", "w")
    enc.width, enc.height, enc.pix_fmt, enc.time_base = width, height, "yuvj420p", Fraction(1, 25)
    enc.options = {"qscale": "3"}
    return b"".join(bytes(p) for p in enc.encode(frame) + enc.encode(None))


class CameraLink:
    def __init__(self):
        self._next_id = 10
        self._calls: dict[int, asyncio.Future] = {}  # MCP request id -> the XIAO's answer
        self._photo: asyncio.Future | None = None  # Resolved by the upload
        self.last_photo: bytes | None = None
        self.last_photo_at = 0.0

    # ---- Messages to the XIAO ----
    @staticmethod
    def initialize_message(url: str, session: str) -> dict:
        return {"session_id": session, "type": "mcp", "payload": {
            "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"vision": {"url": url, "token": VISION_TOKEN}},
                "clientInfo": {"name": "jarvis-bridge", "version": "1"}}}}

    def _call_message(self, session: str, question: str) -> tuple[int, dict]:
        self._next_id += 1
        return self._next_id, {"session_id": session, "type": "mcp", "payload": {
            "jsonrpc": "2.0", "id": self._next_id, "method": "tools/call", "params": {
                "name": "self.camera.take_photo", "arguments": {"question": question}}}}

    # ---- Messages from the XIAO ----
    def on_mcp(self, payload: dict) -> None:
        """The XIAO's answer to one of our MCP requests. Errors end a waiting photo early."""
        error = payload.get("error")
        result = payload.get("result") or {}
        text = " ".join(c.get("text", "") for c in result.get("content", []) if isinstance(c, dict))
        failed = error is not None or result.get("isError")
        if failed:
            message = (error or {}).get("message") or text or "unknown error"
            print(f"   [camera: the XIAO says: {message}]", flush=True)
            if self._photo is not None and not self._photo.done():
                self._photo.set_exception(CameraError(message))
        fut = self._calls.pop(payload.get("id"), None)
        if fut is not None and not fut.done():
            fut.set_result(payload)

    async def upload(self, request):
        """POST from the XIAO: the photo. Answer at once (the XIAO is waiting for us)."""
        from aiohttp import web

        if request.headers.get("Authorization") != f"Bearer {VISION_TOKEN}":
            return web.Response(status=401, text="no")
        if (request.content_length or 0) > MAX_PHOTO_BYTES:
            return web.Response(status=413, text="too big")
        question, jpeg = "", b""
        reader = await request.multipart()
        async for part in reader:
            data = await part.read(decode=False)
            if len(data) > MAX_PHOTO_BYTES:
                return web.Response(status=413, text="too big")
            if part.name == "question":
                question = data.decode("utf-8", "replace")
            elif part.name == "file":
                jpeg = bytes(data)
        if not jpeg.startswith(b"\xff\xd8"):
            return web.Response(status=400, text="not a JPEG")
        self.last_photo, self.last_photo_at = jpeg, time.time()
        print(f"   [camera: photo received, {len(jpeg) / 1000:.0f} kB, asked: {question!r}]", flush=True)
        if self._photo is not None and not self._photo.done():
            self._photo.set_result(jpeg)
        return web.json_response({"ok": True})

    # ---- Taking a photo ----
    async def take_photo(self, send, session: str, question: str = "What is in front of you?",
                         timeout: float = 15.0) -> bytes:
        """Ask the XIAO for a photo and return the JPEG. `send` is an async function that sends
        one JSON message to the XIAO. Raises CameraError if it fails or takes too long."""
        loop = asyncio.get_running_loop()
        self._photo = loop.create_future()
        call_id, message = self._call_message(session, question)
        self._calls[call_id] = loop.create_future()
        try:
            await send(json.dumps(message, ensure_ascii=False))
            return await asyncio.wait_for(asyncio.shield(self._photo), timeout)
        except asyncio.TimeoutError:
            raise CameraError(f"no photo arrived within {timeout:g} s") from None
        finally:
            self._calls.pop(call_id, None)
            self._photo = None
