"""A window on the laptop that shows Jarvis's face, standing in for the round display.

States (what Jarvis is doing): idle, listening, thinking, speaking.
Moods (how Jarvis feels, from the model's emotion tag): neutral, happy, sad,
surprised, curious, sleepy, angry. The mood fades back to neutral after a while.

set_state() and set_mood() are safe to call from any thread.
"""

import math
import random
import time
import tkinter as tk

SIZE = 320
BG = "#000000"
EYE = "#00dcff"
RING = "#1a1a1a"
EYE_W, EYE_H, EYE_GAP = 62, 80, 30
MOOD_HOLD_S = 12


class Face:
    def __init__(self, on_close=None):
        self.state = "idle"
        self.mood = "neutral"
        self._mood_since = 0.0
        self._on_close = on_close
        self.root = tk.Tk()
        self.root.title("Jarvis")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)
        self.root.attributes("-topmost", True)
        self.canvas = tk.Canvas(self.root, width=SIZE, height=SIZE, bg=BG, highlightthickness=0)
        self.canvas.pack()
        self.label = tk.Label(self.root, text="", fg="#777777", bg=BG, font=("Segoe UI", 9))
        self.label.pack(fill="x")
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        # Animation state.
        self.look_x = self.look_y = 0.0
        self.target_x = self.target_y = 0.0
        self.open = 1.0
        self.next_blink = time.time() + 2
        self.blink_start = None
        self.next_glance = time.time() + 3

    # ---- Called from other threads ----
    def set_state(self, state: str) -> None:
        self.state = state

    def set_mood(self, mood: str) -> None:
        self.mood = mood
        self._mood_since = time.time()

    def set_caption(self, text: str) -> None:
        self.caption = text

    # ---- Window ----
    def run(self) -> None:
        self.caption = ""
        self._tick()
        self.root.mainloop()

    def close(self) -> None:
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        if self._on_close:
            self._on_close()

    def _tick(self) -> None:
        now = time.time()
        if self.mood != "neutral" and self.state == "idle" and now - self._mood_since > MOOD_HOLD_S:
            self.mood = "neutral"
        self._animate(now)
        self._draw(now)
        self.label.config(text=getattr(self, "caption", ""))
        self.root.after(33, self._tick)

    def _animate(self, now: float) -> None:
        # Blinking.
        lid = 0.45 if self.mood == "sleepy" else 1.0
        if self.blink_start is None and now >= self.next_blink and self.state != "thinking":
            self.blink_start = now
        if self.blink_start is not None:
            t = now - self.blink_start
            if t < 0.09:
                lid *= 1 - t / 0.09
            elif t < 0.21:
                lid *= (t - 0.09) / 0.12
            else:
                self.blink_start = None
                self.next_blink = now + (0.18 if random.random() < 0.2 else random.uniform(2, 5.5))
        self.open += (lid - self.open) * (1.0 if self.blink_start else 0.3)

        # Where to look.
        if self.state == "thinking":
            self.target_x, self.target_y = 22, -20  # Up and to the side, as if pondering.
        elif self.state in ("listening", "speaking"):
            self.target_x, self.target_y = 0, 0
        elif now >= self.next_glance:
            if random.random() < 0.35:
                self.target_x, self.target_y = 0, 0
            else:
                self.target_x, self.target_y = random.uniform(-30, 30), random.uniform(-14, 14)
            self.next_glance = now + random.uniform(1.2, 3.5)
        self.look_x += (self.target_x - self.look_x) * 0.18
        self.look_y += (self.target_y - self.look_y) * 0.18

    def _draw(self, now: float) -> None:
        c = self.canvas
        c.delete("all")
        c.create_oval(4, 4, SIZE - 4, SIZE - 4, outline=RING, width=3)  # The round screen's edge.
        cx, cy = SIZE / 2 + self.look_x, SIZE / 2 + self.look_y
        w, h = EYE_W, EYE_H
        if self.state == "listening":
            w, h = w * 1.08, h * 1.12
        if self.mood == "surprised":
            w, h = w * 1.15, h * 1.15
        if self.state == "speaking":
            cy += 3 * math.sin(now * 9)
        for side in (-1, 1):
            ex = cx + side * (EYE_GAP / 2 + w / 2)
            eh = h
            if self.mood == "curious":
                eh = h * (1.12 if side < 0 else 0.8)
            self._eye(ex, cy, w, max(6, eh * self.open), side)

        if self.state == "thinking":
            for i in range(3):
                on = int(now * 3) % 3 >= i
                r = 6
                x = SIZE / 2 - 24 + i * 24
                c.create_oval(x - r, 245 - r, x + r, 245 + r, fill=EYE if on else RING, outline="")
        elif self.state == "listening":
            r = 10 + 3 * math.sin(now * 6)
            c.create_oval(SIZE / 2 - r, 255 - r, SIZE / 2 + r, 255 + r, outline=EYE, width=2)

    def _eye(self, x: float, y: float, w: float, h: float, side: int) -> None:
        c = self.canvas
        r = min(24, h / 2, w / 2)
        if self.mood == "surprised":
            r = min(w, h) / 2
        x0, y0, x1, y1 = x - w / 2, y - h / 2, x + w / 2, y + h / 2
        _round_rect(c, x0, y0, x1, y1, r, EYE)
        inner = x1 if side < 0 else x0  # Edge of the eye nearest the nose.
        outer = x0 if side < 0 else x1
        if self.mood == "happy" and self.open > 0.5:
            # A black circle covering the bottom makes a smiling "^ ^" eye.
            c.create_oval(x - w * 0.85, y1 - h * 0.35, x + w * 0.85, y1 + h * 1.2, fill=BG, outline="")
        elif self.mood == "angry":
            c.create_polygon(outer, y0 - 4, inner + side * -4, y0 - 4, inner + side * -4, y0 + h * 0.45,
                             fill=BG, outline="")
        elif self.mood == "sad":
            c.create_polygon(inner, y0 - 4, outer - side * -4, y0 - 4, outer - side * -4, y0 + h * 0.4,
                             fill=BG, outline="")


def _round_rect(c: tk.Canvas, x0, y0, x1, y1, r, fill) -> None:
    """A rectangle with rounded corners, as one smooth-edged polygon."""
    points = []
    corners = ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180))
    for cx, cy, start in corners:
        for i in range(9):
            a = math.radians(start + i * 90 / 8)
            points += [cx + r * math.cos(a), cy + r * math.sin(a)]
    c.create_polygon(points, fill=fill, outline="")


if __name__ == "__main__":
    # Demo: cycle through every state and mood.
    import threading

    face = Face()

    def demo():
        for state in ["idle", "listening", "thinking", "speaking"]:
            for mood in ["neutral", "happy", "sad", "surprised", "curious", "sleepy", "angry"]:
                face.set_state(state)
                face.set_mood(mood)
                face.set_caption(f"{state} / {mood}")
                time.sleep(1.2)
        face.close()

    threading.Thread(target=demo, daemon=True).start()
    face.run()
