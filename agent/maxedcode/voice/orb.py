"""The orb: a small mark above the taskbar that shows whether it hears, thinks or speaks, with the last words next to
it. It is on the screen while there is something to show and goes away when the talk is over (setting "orb"). Click:
talk / stop. Drag: move. The mouse over it (or a right click): what it does now and the buttons microphone, new
conversation, close. It never takes the keyboard focus, so the program the user (or the computer tool) works in stays
in front.

No Tk menu here: on Windows an open one holds the main loop, and "quit" waited until somebody closed the menu."""
import json
import math
import os
import sys
import time
import tkinter as tk
from contextlib import suppress

from . import HOME, language
from .text import to_speech

PLACE = HOME / "orb.json"
KEY = "#010203"                          # this colour is transparent
BG, FG, DIM, RAISED = "#111827", "#e5e7eb", "#9ca3af", "#1f2937"
COLORS = {"sleep": "#4b5563", "listen": "#0284c7", "dictate": "#0891b2", "think": "#7c3aed", "speak": "#059669",
          "ask": "#d97706", "learn": "#db2777", "off": "#374151", "nomic": "#dc2626"}
TEXT = {
    "ru": {"off": "Микрофон выключен", "nomic": "Нет микрофона", "listen": "Слушаю", "think": "Думаю", "dictate": "Диктовка",
           "speak": "Говорю", "ask": "Жду ответа", "sleep": "Жду, когда позовут", "yes": "Да", "no": "Нет",
           "mute": "Выключить микрофон", "unmute": "Включить микрофон", "new": "Новый разговор", "quit": "✕  Закрыть",
           "call": "Скажи «{name}» или нажми {key}", "call_name": "Скажи «{name}»", "call_key": "Чтобы позвать: {key}",
           "back": "Включить: {key}", "learn": "Запоминаю голос", "read": "Прочитай вслух ({n} из {of}):",
           "short": "Слишком коротко, ещё раз.", "other": "Не похоже на прошлую фразу, ещё раз.", "stranger": "Другой голос, не отвечаю"},
    "en": {"off": "Microphone is off", "nomic": "No microphone", "listen": "Listening", "think": "Thinking", "dictate": "Dictation",
           "speak": "Speaking", "ask": "Waiting for your answer", "sleep": "Waiting to be called", "yes": "Yes", "no": "No",
           "mute": "Microphone off", "unmute": "Microphone on", "new": "New conversation", "quit": "✕  Close",
           "call": "Say \"{name}\" or press {key}", "call_name": "Say \"{name}\"", "call_key": "To call it: {key}",
           "back": "Turn it on: {key}", "learn": "Learning your voice", "read": "Read aloud ({n} of {of}):",
           "short": "Too short, once more.", "other": "Unlike the line before, once more.", "stranger": "Another voice, not answering"},
}
SIZE, WIDE = 56, 340
IDLE = ("sleep", "off", "nomic")
NOTE = 7                                 # seconds a hint stands next to it
LINGER = 3                               # seconds it stays after the last thing it had to show
OPEN_AFTER, CLOSE_AFTER = 0.35, 0.7      # the mouse over it / away from it


class Orb:
    def __init__(self, service):
        self.s, self.talk = service, service.talk
        self.t = TEXT[language()]
        if os.name == "nt":
            with suppress(Exception):
                import ctypes
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
        self.front = self.foreground()
        self.root = tk.Tk()
        self.root.withdraw()             # shown when it cannot take the focus any more
        self.root.title("maxedcode")     # the computer tool leaves windows of this name alone
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=KEY)
        with suppress(tk.TclError):
            self.root.attributes("-transparentcolor", KEY)
        k = self.k = max(1.0, self.root.winfo_fpixels("1i") / 96)
        self.size, self.wide = int(SIZE * k), int(WIDE * k)
        self.box = tk.Label(self.root, bg=BG, fg=FG, font=("Segoe UI", 10), wraplength=self.wide - 24,
                            justify="left", padx=12, pady=8)
        self.ask = tk.Frame(self.root, bg=BG)
        for ok, name, color in ((True, "yes", "#059669"), (False, "no", "#b91c1c")):
            self.button(self.ask, self.t[name], color, lambda ok=ok: self.talk.answer_approval(ok))
        self.panel = tk.Frame(self.root, bg=BG, padx=4, pady=4)
        self.title = tk.Label(self.panel, bg=BG, fg=FG, font=("Segoe UI", 10, "bold"), anchor="w", padx=8)
        self.title.pack(fill="x")
        self.hint = tk.Label(self.panel, bg=BG, fg=DIM, font=("Segoe UI", 9), anchor="w", padx=8)
        self.hint.pack(fill="x")
        self.mic = self.button(self.panel, "", RAISED, lambda: self.talk.mute(not self.talk.muted), "top")
        self.button(self.panel, self.t["new"], RAISED, lambda: self.talk.local.new_chat(), "top")
        self.button(self.panel, self.t["quit"], "#7f1d1d", self.close, "top")
        self.c = tk.Canvas(self.root, width=self.size, height=self.size, bg=KEY, highlightthickness=0, cursor="hand2")
        self.c.pack(side="bottom", anchor="e")
        now = time.monotonic()
        self.shown, self.until, self.seen, self.phase, self.drag = None, 0.0, ("", ""), 0.0, None
        self.was, self.changed, self.busy_at, self.visible, self.failed = "", now, now, True, ""
        self.open, self.over_at, self.away_at = False, 0.0, 0.0
        self.area = self.screens()
        left, top, right, bottom = self.area
        self.x = self.root.winfo_screenwidth() - int(24 * k)
        self.y = self.root.winfo_screenheight() - int(64 * k)
        with suppress(OSError, ValueError, KeyError, TypeError):
            p = json.loads(PLACE.read_text(encoding="utf-8"))
            if left + self.size <= p["x"] <= right and top + self.size <= p["y"] <= bottom:
                self.x, self.y = p["x"], p["y"]
        self.c.bind("<ButtonPress-1>", lambda e: setattr(self, "drag", (e.x_root, e.y_root, self.x, self.y, False)))
        self.c.bind("<B1-Motion>", self.move)
        self.c.bind("<ButtonRelease-1>", self.up)
        self.c.bind("<Button-3>", lambda e: self.unfold(not self.open))
        self.root.update_idletasks()
        self.no_focus()
        self.root.deiconify()
        self.no_focus()                  # Tk sets the window's style again when it shows it

    def button(self, where, text, color, do, side="left"):
        b = tk.Button(where, text=text, bg=color, fg="white", activebackground=color, activeforeground="white", bd=0,
                      relief="flat", padx=14, pady=4, font=("Segoe UI", 10), cursor="hand2", command=do)
        b.pack(side=side, padx=4, pady=3, **({"fill": "x"} if side == "top" else {}))
        return b

    def screens(self):
        """left, top, right, bottom of all the monitors together."""
        if os.name == "nt":
            with suppress(Exception):
                import ctypes
                x, y, w, h = (ctypes.windll.user32.GetSystemMetrics(n) for n in (76, 77, 78, 79))
                if w and h:
                    return x, y, x + w, y + h
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    @staticmethod
    def foreground():
        if os.name != "nt":
            return 0
        import ctypes
        ctypes.windll.user32.GetForegroundWindow.restype = ctypes.c_void_p
        return ctypes.windll.user32.GetForegroundWindow() or 0

    def no_focus(self):
        if os.name != "nt":
            return
        with suppress(Exception):
            import ctypes
            u = ctypes.windll.user32
            hwnd = ctypes.c_void_p(int(self.root.wm_frame(), 16))
            u.SetWindowLongW(hwnd, -20, u.GetWindowLongW(hwnd, -20) | 0x08000000 | 0x80)     # no activate, no taskbar
            if self.front and self.foreground() == hwnd.value:       # a new program's first window gets the focus: back
                u.SetForegroundWindow(ctypes.c_void_p(self.front))

    def show(self, on):
        """On or off the screen, never taking the focus."""
        if on == self.visible:
            return
        self.visible = on
        if os.name == "nt":
            import ctypes
            ctypes.windll.user32.ShowWindow(ctypes.c_void_p(int(self.root.wm_frame(), 16)), 4 if on else 0)
        else:
            (self.root.deiconify if on else self.root.withdraw)()
        if on:
            self.root.attributes("-topmost", True)

    # ── the mouse ──
    def move(self, e):
        if not self.drag:
            return
        x, y, ox, oy, moved = self.drag
        if moved or abs(e.x_root - x) + abs(e.y_root - y) > 5:
            self.drag = (x, y, ox, oy, True)
            left, top, right, bottom = self.area
            self.x = min(max(left + self.size, ox + e.x_root - x), right)
            self.y = min(max(top + self.size, oy + e.y_root - y), bottom)
            self.unfold(False)
            self.place()

    def up(self, _):
        if self.drag and self.drag[4]:
            with suppress(OSError):
                PLACE.write_text(json.dumps({"x": self.x, "y": self.y}), encoding="utf-8")
        elif self.drag:
            self.s.press()
        self.drag = None

    def close(self):
        """Gone at once; the process ends a moment later."""
        self.show(False)
        self.s.quit.set()

    def unfold(self, on):
        self.open, self.over_at, self.away_at = on, 0.0, 0.0

    def hover(self, now):
        """The panel opens when the mouse rests on the orb and closes when it has left the whole window."""
        x, y = self.root.winfo_pointerxy()
        x0, y0 = self.root.winfo_rootx(), self.root.winfo_rooty()
        w, h = self.root.winfo_width(), self.root.winfo_height()
        if self.open:
            inside = x0 <= x < x0 + w and y0 <= y < y0 + h
            self.away_at = 0.0 if inside else self.away_at or now
            if self.away_at and now - self.away_at > CLOSE_AFTER:
                self.unfold(False)
        else:
            inside = self.visible and not self.drag and self.x - self.size <= x < self.x and self.y - self.size <= y < self.y
            self.over_at = (self.over_at or now) if inside else 0.0
            if self.over_at and now - self.over_at > OPEN_AFTER:
                self.unfold(True)

    # ── what is shown ──
    def place(self):
        """The orb's corner stays where it is; the words grow up and to the left."""
        self.root.update_idletasks()
        w, h = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        self.root.geometry(f"{w}x{h}+{max(self.area[0], self.x - w)}+{max(self.area[1], self.y - h)}")

    def how_to_call(self):
        cfg = self.s.cfg
        name, key = self.talk.names().split(",")[0].strip().capitalize() if cfg["wake"] else "", cfg["hotkey"].title()
        kind = "call" if name and key else "call_name" if name else "call_key" if key else ""
        return self.t[kind].format(name=name, key=key) if kind else ""

    def explain(self, state):
        """The line under the state: how to call it, or how to get the microphone back."""
        if state == "off":
            key = self.s.cfg["hotkey"].title()
            return self.t["back"].format(key=key) if key else ""
        if state == "nomic":
            return self.talk.mic.error.splitlines()[0][:80] if self.talk.mic.error else ""
        return self.how_to_call() if state == "sleep" else ""

    def words(self, state, now):
        """What stands next to the orb now: a question, what was heard, the answer; nothing after a while."""
        t, asked = self.talk, self.talk.approval
        if asked:
            return asked["text"] + "\n" + asked["detail"][:300]
        lesson = t.owner.lesson() if t.owner else None
        if lesson:
            return "\n".join(x for x in (self.t.get(lesson["why"], ""), self.t["read"].format(n=lesson["n"] + 1, of=lesson["of"]), lesson["line"]) if x)
        if t.stranger_at and now - t.stranger_at < 3 and state not in ("think", "speak"):
            return self.t["stranger"]
        if (t.heard, t.answer) != self.seen:
            self.seen, self.until = (t.heard, t.answer), now + 12
        if state in ("think", "speak"):
            self.until = now + 6
        if self.open:                    # the panel says it
            return ""
        if state in ("off", "nomic") or state == "sleep" and not (t.heard or t.answer):
            text = "\n".join(x for x in (self.t[state] if state != "sleep" else "", self.explain(state)) if x)
            return text if now - self.changed < NOTE else ""
        if state in ("listen", "dictate") and now > self.until:
            return self.t[state]
        if now > self.until:
            return ""
        answer = to_speech(t.answer)
        return (answer[:320] + ("…" if len(answer) > 320 else "")) if answer else "— " + t.heard if t.heard else self.t.get(state, "")

    def wanted(self, state, text, now):
        """Whether it is on the screen now."""
        if state not in IDLE or text or self.open or self.drag or self.talk.speaking or self.talk.brain.busy:      # muted, it still reads
            self.busy_at = now
        how = self.s.cfg["orb"]
        return how == "always" or how == "active" and now - self.busy_at < LINGER

    def update(self):
        now, state = time.monotonic(), self.talk.state or "sleep"
        if state != self.was:
            self.was, self.changed = state, now
        self.hover(now)
        text = self.words(state, now)
        about = (self.t[state], self.explain(state), self.t["unmute" if self.talk.muted else "mute"]) if self.open else None
        look = (text, bool(self.talk.approval), about)
        if look != self.shown:
            self.shown = look
            for part in (self.box, self.ask, self.panel):
                part.pack_forget()
            if text:
                self.box.configure(text=text)
                self.box.pack(side="top", anchor="e", before=self.c)
            if look[1]:
                self.ask.pack(side="top", anchor="e", before=self.c)
            if about:
                self.title.configure(text=about[0])
                self.hint.configure(text=about[1])
                self.mic.configure(text=about[2])
                self.panel.pack(side="top", anchor="e", before=self.c)
            self.place()
        self.show(self.wanted(state, text, now))
        if self.visible:
            self.draw(state)
        return 200 if state in IDLE and not self.open else 40            # asleep it costs nothing

    def tick(self):
        if self.s.quit.is_set():
            self.root.destroy()
            return
        wait = 200
        try:
            wait = self.update()
        except Exception as e:           # one bad frame must not leave a dead mark on the screen
            if repr(e) != self.failed:
                self.failed = repr(e)
                print(f"orb: {e!r}", file=sys.stderr, flush=True)
        self.root.after(wait, self.tick)

    def draw(self, state):
        self.phase += 0.16
        c, mid, k = self.c, self.size / 2, self.k
        c.delete("all")
        pulse = {"listen": min(1.0, self.talk.mic.level * 14), "dictate": min(1.0, self.talk.mic.level * 14), "learn": min(1.0, self.talk.mic.level * 14),
                 "think": 0.35, "speak": 0.4, "ask": 0.5 + 0.5 * math.sin(self.phase)}.get(state, 0.0)
        r = (15 + 7 * pulse) * k
        color = COLORS.get(state, COLORS["sleep"])
        ring = (mid - r - 3 * k, mid - r - 3 * k, mid + r + 3 * k, mid + r + 3 * k)
        c.create_oval(*ring, outline=color, width=max(1, int(2 * k)))
        c.create_oval(mid - r, mid - r, mid + r, mid + r, fill=color, outline="")
        thin = max(1, round(1.6 * k))
        if state == "think":
            c.create_arc(*ring, start=self.phase * 60 % 360, extent=80, style="arc", outline="#ffffff", width=max(2, int(2 * k)))
        if state in ("think", "ask"):                    # three dots
            for i in (-1, 0, 1):
                x, y, d = mid + 6 * i * k, mid - 1.5 * k * math.sin(self.phase * 1.5 - i), 1.9 * k
                c.create_oval(x - d, y - d, x + d, y + d, fill="#ffffff", outline="")
        elif state == "speak":                           # bars of a voice
            for i in (-2, -1, 0, 1, 2):
                h = (2 + 5 * abs(math.sin(self.phase * 1.4 + i * 1.3))) * k
                c.create_line(mid + 4 * i * k, mid - h, mid + 4 * i * k, mid + h, fill="#ffffff", width=max(2, round(2 * k)), capstyle="round")
        else:                                            # a microphone, crossed out when it does not hear
            c.create_line(mid, mid - 5 * k, mid, mid, fill="#ffffff", width=round(6 * k), capstyle="round")
            c.create_arc(mid - 6 * k, mid - 7 * k, mid + 6 * k, mid + 5 * k, start=180, extent=180, style="arc", outline="#ffffff", width=thin)
            c.create_line(mid, mid + 5 * k, mid, mid + 8 * k, fill="#ffffff", width=thin)
            if state in ("off", "nomic"):
                c.create_line(mid - 9 * k, mid - 9 * k, mid + 9 * k, mid + 9 * k, fill=color, width=max(4, round(5 * k)))
                c.create_line(mid - 9 * k, mid - 9 * k, mid + 9 * k, mid + 9 * k, fill="#ffffff", width=max(2, round(2 * k)))

    def run(self):
        self.place()
        self.tick()
        self.root.mainloop()
