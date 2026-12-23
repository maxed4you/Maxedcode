"""The orb: a small mark above the taskbar that shows whether it hears, thinks or speaks, with the last words next to
it. Click: talk / stop. Drag: move. Right click: menu. It never takes the keyboard focus, so the program the user (or
the computer tool) works in stays in front."""
import json
import math
import os
import time
import tkinter as tk
from contextlib import suppress

from . import HOME, language
from .text import to_speech

PLACE = HOME / "orb.json"
KEY = "#010203"                          # this colour is transparent
COLORS = {"sleep": "#4b5563", "listen": "#38bdf8", "dictate": "#22d3ee", "think": "#a78bfa", "speak": "#34d399",
          "ask": "#fbbf24", "off": "#374151", "nomic": "#ef4444"}
TEXT = {
    "ru": {"off": "Микрофон выключен", "nomic": "Нет микрофона", "listen": "Слушаю", "think": "Думаю", "dictate": "Диктовка",
           "yes": "Да", "no": "Нет", "mute": "Выключить микрофон", "unmute": "Включить микрофон", "new": "Новый разговор",
           "quit": "Закрыть Джарвиса"},
    "en": {"off": "Microphone is off", "nomic": "No microphone", "listen": "Listening", "think": "Thinking", "dictate": "Dictation",
           "yes": "Yes", "no": "No", "mute": "Turn the microphone off", "unmute": "Turn the microphone on",
           "new": "New conversation", "quit": "Close Jarvis"},
}
SIZE, WIDE = 56, 340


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
        self.box = tk.Label(self.root, bg="#111827", fg="#e5e7eb", font=("Segoe UI", 10), wraplength=self.wide - 24,
                            justify="left", padx=12, pady=8)
        self.ask = tk.Frame(self.root, bg="#111827")
        for ok, name, color in ((True, "yes", "#059669"), (False, "no", "#b91c1c")):
            tk.Button(self.ask, text=self.t[name], bg=color, fg="white", bd=0, padx=16, pady=3, font=("Segoe UI", 10),
                      command=lambda ok=ok: self.talk.answer_approval(ok)).pack(side="left", padx=4, pady=4)
        self.c = tk.Canvas(self.root, width=self.size, height=self.size, bg=KEY, highlightthickness=0)
        self.c.pack(side="bottom", anchor="e")
        self.shown, self.until, self.seen, self.phase, self.drag = None, 0.0, ("", ""), 0.0, None
        self.x = self.root.winfo_screenwidth() - int(24 * k)
        self.y = self.root.winfo_screenheight() - int(64 * k)
        with suppress(OSError, ValueError, KeyError):
            p = json.loads(PLACE.read_text(encoding="utf-8"))
            if self.size < p["x"] <= self.root.winfo_screenwidth() and self.size < p["y"] <= self.root.winfo_screenheight():
                self.x, self.y = p["x"], p["y"]
        self.c.bind("<ButtonPress-1>", lambda e: setattr(self, "drag", (e.x_root, e.y_root, self.x, self.y, False)))
        self.c.bind("<B1-Motion>", self.move)
        self.c.bind("<ButtonRelease-1>", self.up)
        self.c.bind("<Button-3>", self.menu)
        self.root.update_idletasks()
        self.no_focus()
        self.root.deiconify()
        self.no_focus()                  # Tk sets the window's style again when it shows it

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

    def move(self, e):
        x, y, ox, oy, _ = self.drag
        if abs(e.x_root - x) + abs(e.y_root - y) > 5:
            self.drag = (x, y, ox, oy, True)
            self.x, self.y = ox + e.x_root - x, oy + e.y_root - y
            self.place()

    def up(self, _):
        if self.drag and self.drag[4]:
            with suppress(OSError):
                PLACE.write_text(json.dumps({"x": self.x, "y": self.y}), encoding="utf-8")
        else:
            self.s.press()
        self.drag = None

    def menu(self, e):
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label=self.t["unmute" if self.talk.muted else "mute"], command=lambda: self.talk.mute(not self.talk.muted))
        m.add_command(label=self.t["new"], command=self.talk.local.new_chat)
        m.add_separator()
        m.add_command(label=self.t["quit"], command=self.s.quit.set)
        m.tk_popup(e.x_root, e.y_root)

    def place(self):
        """The orb's corner stays where it is; the words grow up and to the left."""
        self.root.update_idletasks()
        w, h = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        self.root.geometry(f"{w}x{h}+{max(0, self.x - w)}+{max(0, self.y - h)}")

    def words(self, state):
        """What stands next to the orb now: a question, what was heard, the answer; nothing after a while."""
        t, now = self.talk, time.monotonic()
        if t.approval:
            return t.approval["text"] + "\n" + t.approval["detail"][:300]
        if (t.heard, t.answer) != self.seen:
            self.seen, self.until = (t.heard, t.answer), now + 12
        if state in ("think", "speak"):
            self.until = now + 6
        if state in ("off", "nomic") or state in ("listen", "dictate") and now > self.until:
            return self.t[state]
        if now > self.until:
            return ""
        answer = to_speech(t.answer)
        return (answer[:320] + ("…" if len(answer) > 320 else "")) if answer else "— " + t.heard if t.heard else self.t.get(state, "")

    def tick(self):
        if self.s.quit.is_set():
            self.root.destroy()
            return
        state = self.talk.state or "sleep"
        text = self.words(state)
        if (text, bool(self.talk.approval)) != self.shown:
            self.shown = (text, bool(self.talk.approval))
            self.box.pack_forget()
            self.ask.pack_forget()
            if text:
                self.box.configure(text=text)
                self.box.pack(side="top", anchor="e", before=self.c)
            if self.talk.approval:
                self.ask.pack(side="top", anchor="e", before=self.c)
            self.place()
        self.draw(state)
        self.root.after(200 if state in ("sleep", "off", "nomic") else 40, self.tick)      # asleep it costs nothing

    def draw(self, state):
        self.phase += 0.16
        c, mid, k = self.c, self.size / 2, self.k
        c.delete("all")
        pulse = {"listen": min(1.0, self.talk.mic.level * 14), "dictate": min(1.0, self.talk.mic.level * 14),
                 "think": 0.35 + 0.35 * math.sin(self.phase), "speak": 0.4 + 0.4 * abs(math.sin(self.phase * 1.7)),
                 "ask": 0.5 + 0.5 * math.sin(self.phase)}.get(state, 0.0)
        r = (13 + 9 * pulse) * k
        color = COLORS.get(state, COLORS["sleep"])
        c.create_oval(mid - r - 3 * k, mid - r - 3 * k, mid + r + 3 * k, mid + r + 3 * k, outline=color, width=max(1, int(2 * k)))
        c.create_oval(mid - r, mid - r, mid + r, mid + r, fill=color, outline="")
        if state == "think":
            a = self.phase * 60 % 360
            c.create_arc(mid - r - 3 * k, mid - r - 3 * k, mid + r + 3 * k, mid + r + 3 * k, start=a, extent=80, style="arc",
                         outline="#ffffff", width=max(2, int(2 * k)))
        if state in ("off", "nomic"):
            c.create_line(mid - 7 * k, mid - 7 * k, mid + 7 * k, mid + 7 * k, fill="#ffffff", width=max(2, int(2 * k)))

    def run(self):
        self.place()
        self.tick()
        self.root.mainloop()
