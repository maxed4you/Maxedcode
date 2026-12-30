"""computer: the user's own Windows desktop — windows, buttons, keyboard, volume, a screenshot.

What the shell and the browser tool cannot do: press a button in a normal program, type into it, look at the
screen. A window is read as text first (UI Automation: every button, field and link with a number [N]), so a model
without vision works too; a screenshot is for what has no text. The numbers live in this process only: a new turn
reads the window again.

The tool is in the catalog only when the user turned it on (voice.json "computer_tool"), like browser.

What it never does, whatever the model asks: act on maxedcode's own window (it would press its own approval
buttons), type into a terminal or the Run box (the shell tool has the checks for commands), fill a password field.
"""
import asyncio
import ctypes
import json
import os
import queue
import re
import subprocess
import threading
import time
from contextlib import suppress
from pathlib import Path

from ..settings.config import HOME, NO_VISION

WINDOWS = os.name == "nt"
DO = ("windows", "read", "screenshot", "open", "focus", "click", "type", "key", "scroll", "volume")
READ_DO = {"windows", "read", "screenshot"}          # change nothing: allowed in Plan mode, never ask
NEEDS = {"open": ("name",), "focus": ("window",), "type": ("text",), "key": ("keys",), "volume": ("level",)}
SHOTS = HOME / "outputs" / "computer"
SHOTS_KEEP = 20
SHOT_SIDE = 1400                         # px: a whole 2560x1440 screen stays readable
MAX_ITEMS = 160                          # controls and texts of one window
MAX_CHARS = 7000
TERMINALS = {"windowsterminal.exe", "conhost.exe", "openconsole.exe", "powershell_ise.exe", "wezterm-gui.exe",
             "alacritty.exe", "mintty.exe", "putty.exe"}
CONSOLE = "ConsoleWindowClass"           # the classic console window, whatever program runs in it
OWN = {"maxedcode.exe"}
SCRIPTS = {".bat", ".cmd", ".ps1", ".vbs", ".js", ".jse", ".wsf", ".py", ".pyw", ".reg", ".msi", ".scr", ".hta"}
UIA = Path(__file__).with_name("computer_uia.ps1")

VK = {"enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B, "tab": 0x09, "space": 0x20, "backspace": 0x08,
      "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
      "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "printscreen": 0x2C, "capslock": 0x14, "apps": 0x5D,
      "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "meta": 0x5B,
      "volumemute": 0xAD, "volumedown": 0xAE, "volumeup": 0xAF, "medianext": 0xB0, "mediaprev": 0xB1,
      "mediastop": 0xB2, "mediaplaypause": 0xB3, "playpause": 0xB3, "plus": 0xBB, "minus": 0xBD, "comma": 0xBC,
      "period": 0xBE, **{f"f{i}": 0x6F + i for i in range(1, 13)}}
EXTENDED = {0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x5B, 0x5D, 0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3}
MODIFIERS = {"ctrl", "control", "alt", "shift", "win", "meta"}
MEDIA = re.compile(r"^(volume|media|playpause)", re.I)
# Win+R / Win+X lead to a command line, past every check the shell tool makes
BLOCKED_KEYS = {frozenset({"win", "r"}), frozenset({"win", "x"})}

LOCK = threading.Lock()                  # one mouse and one keyboard
SEEN = {"hwnd": 0, "rect": None, "items": {}, "shot": None}     # the last read / screenshot


# ── Win32 ──
if WINDOWS:
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ULONG_PTR = ctypes.c_size_t

    class _Mouse(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD),
                    ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ULONG_PTR)]

    class _Key(ctypes.Structure):
        _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("extra", ULONG_PTR)]

    class _Union(ctypes.Union):
        _fields_ = [("mi", _Mouse), ("ki", _Key)]

    class _Input(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _Union)]

    ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [ENUM, wintypes.LPARAM]
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int]
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.WindowFromPoint.argtypes = [wintypes.POINT]
    user32.WindowFromPoint.restype = wintypes.HWND
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    for _name in ("IsWindowVisible", "IsIconic", "SetForegroundWindow", "GetWindowTextLengthW", "IsWindow"):
        getattr(user32, _name).argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD)]
    with suppress(AttributeError):
        user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p


def _send(*inputs):
    arr = (_Input * len(inputs))(*inputs)
    if user32.SendInput(len(inputs), arr, ctypes.sizeof(_Input)) != len(inputs):
        raise OSError("Windows did not take the input (a program running as administrator is in front?)")


def _key(vk, up=False):
    i = _Input(type=1)
    i.u.ki = _Key(vk, 0, (2 if up else 0) | (1 if vk in EXTENDED else 0), 0, 0)
    return i


def _char(unit, up=False):
    i = _Input(type=1)
    i.u.ki = _Key(0, unit, 4 | (2 if up else 0), 0, 0)
    return i


def _mouse(flags, data=0):
    i = _Input(type=0)
    i.u.mi = _Mouse(0, 0, data & 0xFFFFFFFF, flags, 0, 0)
    return i


def _exe(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)
    if not h:
        return ""
    try:
        buf, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        return os.path.basename(buf.value).lower() if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)) else ""
    finally:
        kernel32.CloseHandle(h)


def _title(hwnd):
    buf = ctypes.create_unicode_buffer(user32.GetWindowTextLengthW(hwnd) + 1)
    user32.GetWindowTextW(hwnd, buf, len(buf))
    return buf.value


def _class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(wintypes.HWND(hwnd), buf, 256)
    return buf.value


def _rect(hwnd):
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def _cloaked(hwnd):
    """A Store app that is suspended keeps an invisible window that still counts as visible."""
    value = wintypes.DWORD()
    with suppress(OSError):
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(value), 4)
    return bool(value.value)


def windows():
    """[{"hwnd", "title", "exe", "min"}], front to back."""
    found = []

    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) and not _cloaked(hwnd):
            title, exe = _title(hwnd), _exe(hwnd)
            if title != "Program Manager" and not (exe == "textinputhost.exe"):
                found.append({"hwnd": hwnd, "title": title, "exe": exe, "min": bool(user32.IsIconic(hwnd))})
        return True
    user32.EnumWindows(ENUM(each), 0)
    return found


def match(name, found):
    """The window the model means: an exact title, then a part of the title, then the program's name."""
    want = str(name).strip().lower()
    for test in (lambda w: w["title"].lower() == want, lambda w: want in w["title"].lower(),
                 lambda w: want.removesuffix(".exe") == w["exe"].removesuffix(".exe"), lambda w: want in w["exe"]):
        for w in found:
            if test(w):
                return w
    return None


def terminal(hwnd, exe):
    return exe in TERMINALS or _class(hwnd) == CONSOLE


def own(exe, title):
    """maxedcode's own window; as a window of Edge (webapp/window.edge_window) only its title tells."""
    return exe in OWN or title.strip().lower() == "maxedcode"


def forbidden(hwnd, do):
    """Why the tool must not act on this window, else None."""
    exe = _exe(hwnd)
    if own(exe, _title(hwnd)):
        return "Error: this is maxedcode's own window: it is for the user only."
    if do in ("click", "type", "key") and terminal(hwnd, exe):
        return "Error: not in a terminal window. Run commands with the shell tool."
    return None


def front(hwnd):
    """Brings a window to the front; Windows allows it only to a program that has just had input, hence the Alt."""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    if user32.GetForegroundWindow() == hwnd:
        return True
    for _ in range(3):
        _send(_key(0x12), _key(0x12, True))
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.12)
        if user32.GetForegroundWindow() == hwnd:
            return True
    return False


# ── UI Automation: a PowerShell child kept for the process's life (.NET has the client; starting it takes ~1 s) ──
class Uia:
    def __init__(self):
        self.proc = None

    def start(self):
        self.proc = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(UIA)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.lines = queue.Queue()
        threading.Thread(target=self._pump, args=(self.proc, self.lines), daemon=True).start()

    @staticmethod
    def _pump(proc, lines):
        for raw in proc.stdout:
            lines.put(raw)
        lines.put(None)

    def ask(self, request, timeout=20):
        if self.proc is None or self.proc.poll() is not None:
            self.start()
        self.proc.stdin.write((json.dumps(request) + "\n").encode("ascii"))
        self.proc.stdin.flush()
        try:
            raw = self.lines.get(timeout=timeout)
        except queue.Empty:
            raw = None
        if raw is None:                  # hung on a frozen program, or died: a new one next time
            self.stop()
            raise OSError("the window did not describe itself in time")
        return json.loads(raw.decode("utf-8"))

    def stop(self):
        if self.proc is not None:
            with suppress(OSError):
                self.proc.kill()
        self.proc = None


HELPER = Uia()
KINDS = {"Button": "button", "Edit": "field", "Hyperlink": "link", "CheckBox": "checkbox", "RadioButton": "radio",
         "ComboBox": "list", "ListItem": "item", "TreeItem": "item", "MenuItem": "menu", "TabItem": "tab",
         "Document": "document", "Slider": "slider", "SplitButton": "button", "DataItem": "row", "Text": ""}


def describe(items):
    """The window as text and {number: item}: controls get [N], plain text is a line of its own."""
    lines, numbered, last = [], {}, None
    for it in items:
        kind = KINDS.get(it.get("t"), None)
        name = " ".join(str(it.get("n") or "").split())[:160]
        value = " ".join(str(it.get("v") or "").split())[:300]
        if kind is None or (not name and not value and kind not in ("field", "document")):
            continue
        if kind == "":
            if name != last:             # a button's own caption comes as a text of the same words
                lines.append(name)
        else:
            n = len(numbered) + 1
            numbered[n] = it
            state = "" if it.get("e", True) else " (disabled)"
            secret = it.get("p")
            shown = " = ***" if secret else f' = "{value}"' if value and value != name else ""
            lines.append(f"[{n}] {kind} {name}{shown}{state}".rstrip())
        last = name
    text = "\n".join(lines)
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS].rsplit("\n", 1)[0] + "\n(cut: the window has more; use find=text)"
    return text, numbered


def target(a, do):
    """The window of the call: the named one, else the one in front. (window, error)"""
    found = windows()
    if a.get("window"):
        w = match(a["window"], found)
        if not w:
            return None, (f"Error: no window matches {a['window']!r}. Open windows:\n" + listing(found))
    else:
        hwnd = user32.GetForegroundWindow()
        w = next((x for x in found if x["hwnd"] == hwnd), None)
        if w is None or own(w["exe"], w["title"]):             # the user talks to maxedcode: the window behind it is meant
            w = next((x for x in found if not own(x["exe"], x["title"]) and not terminal(x["hwnd"], x["exe"]) and not x["min"]), None)
        if w is None:
            return None, "Error: no window is open. Use do=open."
    return w, forbidden(w["hwnd"], do)


def listing(found):
    return "\n".join(f"- {w['title'][:110]} ({w['exe']}{', minimized' if w['min'] else ''})" for w in found[:40]) or "(none)"


def read(w, find=None):
    if w["min"]:
        front(w["hwnd"])
    got = HELPER.ask({"hwnd": int(w["hwnd"]), "max": MAX_ITEMS * 4 if find else MAX_ITEMS})
    if got.get("error"):
        return "Error: " + got["error"], {}
    items = got.get("items") or []
    text, numbered = describe(items)
    SEEN.update(hwnd=w["hwnd"], rect=_rect(w["hwnd"]), items=numbered)
    if find:
        want = str(find).lower()
        text = "\n".join(x for x in text.splitlines() if want in x.lower()) or f"(nothing with {find!r} in this window)"
    elif got.get("more"):
        text += "\n(the window has more; use find=text)"
    return f"Window: {w['title']} ({w['exe']})\n{text or '(this window has no readable controls: try screenshot, or keys)'}", numbered


def screenshot(w):
    """A picture of one window (its controls numbered as in read) or, without a window, of the whole screen."""
    from PIL import ImageDraw, ImageGrab
    box, text, numbered = None, "Whole screen", {}
    if w:
        front(w["hwnd"])
        time.sleep(0.2)
        with suppress(OSError, ValueError):
            text, numbered = read(w)
        box = _rect(w["hwnd"])
    im = ImageGrab.grab(box, all_screens=True)
    left, top = (box[0], box[1]) if box else (user32.GetSystemMetrics(76), user32.GetSystemMetrics(77))
    if numbered:
        draw = ImageDraw.Draw(im)
        for n, it in numbered.items():
            x, y, r, b = it["r"][0] - left, it["r"][1] - top, it["r"][2] - left, it["r"][3] - top
            draw.rectangle((x, y, r, b), outline=(255, 60, 60))
            draw.rectangle((x, y, x + 8 * len(str(n)) + 4, y + 13), fill=(255, 60, 60))
            draw.text((x + 2, y + 1), str(n), fill=(255, 255, 255))
    full = im.size
    im.thumbnail((SHOT_SIDE, SHOT_SIDE))
    SEEN["shot"] = (left, top, full[0] / im.size[0])
    SHOTS.mkdir(parents=True, exist_ok=True)
    path = SHOTS / f"screen-{time.strftime('%Y%m%d-%H%M%S')}-{time.monotonic_ns() % 1000000:06d}.jpg"
    im.convert("RGB").save(path, "JPEG", quality=82)
    for old in sorted(SHOTS.glob("screen-*.jpg"))[:-SHOTS_KEEP]:
        with suppress(OSError):
            old.unlink()
    return f"[image {path}: {im.size[0]}x{im.size[1]} px]\n{text}\nx, y of a click are pixels of this picture."


# ── Acting ──
def point(a):
    """Where a call with ref or x, y points: (x, y, item) on the screen; ValueError says what to do instead."""
    if a.get("ref") not in (None, ""):
        item = SEEN["items"].get(int(a["ref"]))
        if not item:
            raise ValueError(f"there is no [{a['ref']}] now. Use do=read first, then a number from it.")
        hwnd = SEEN["hwnd"]
        if not user32.IsWindow(hwnd):
            raise ValueError("that window is closed. Use do=windows.")
        if not front(hwnd):
            raise ValueError("Windows did not bring that window to the front; ask the user to click on it.")
        now, was = _rect(hwnd), SEEN["rect"]
        if (now[2] - now[0], now[3] - now[1]) != (was[2] - was[0], was[3] - was[1]):
            raise ValueError("the window changed its size since the last read. Read it again.")
        dx, dy = now[0] - was[0], now[1] - was[1]
        left, top, right, bottom = item["r"]
        return (left + right) // 2 + dx, (top + bottom) // 2 + dy, item
    if a.get("x") not in (None, "") and a.get("y") not in (None, ""):
        if not SEEN["shot"]:
            raise ValueError("x, y need a screenshot first.")
        left, top, scale = SEEN["shot"]
        return int(left + float(a["x"]) * scale), int(top + float(a["y"]) * scale), None
    raise ValueError("give ref (a number from read) or x and y (pixels of the last screenshot).")


def guard_point(x, y, do):
    """What is really under the point: another program's window may lie over the one that was read."""
    hwnd = user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(x, y)), 2)
    error = forbidden(hwnd, do) if hwnd else None
    if error:
        raise ValueError(error.removeprefix("Error: "))


def click_at(x, y, button="left", times=1):
    down, up = {"right": (8, 16), "middle": (32, 64)}.get(button, (2, 4))
    user32.SetCursorPos(x, y)
    time.sleep(0.05)
    for _ in range(times):
        _send(_mouse(down), _mouse(up))
        time.sleep(0.05)


def parse_keys(keys):
    """"ctrl+shift+s" -> its virtual keys, several combinations separated by spaces."""
    combos = []
    for combo in str(keys).split():
        names = [k.lower() for k in re.split(r"\+(?=.)", combo) if k]
        if frozenset("win" if k == "meta" else k for k in names) in BLOCKED_KEYS:
            raise ValueError(f"{combo} opens a command line: use the shell tool for commands, do=open for programs.")
        codes = []
        for k in names:
            if k in VK:
                codes.append(VK[k])
            elif re.fullmatch(r"[a-z0-9]", k):
                codes.append(ord(k.upper()))
            else:
                raise ValueError(f"unknown key {k!r}. Examples: Enter, Escape, ctrl+s, alt+F4, win+d, MediaPlayPause.")
        combos.append(codes)
    return combos


def press(keys, times=1):
    for _ in range(times):
        for codes in parse_keys(keys):
            _send(*[_key(c) for c in codes], *[_key(c, True) for c in reversed(codes)])
            time.sleep(0.03)


def type_text(text):
    """Characters as they are, whatever keyboard layout is on."""
    for ch in str(text).replace("\r\n", "\n"):
        if ch == "\n":
            _send(_key(0x0D), _key(0x0D, True))
            time.sleep(0.01)
            continue
        raw = ch.encode("utf-16-le")
        units = [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]
        _send(*[_char(u) for u in units], *[_char(u, True) for u in units])
        time.sleep(0.002)


def set_volume(level):
    """One key press is 2 %: down to zero, then up."""
    level = max(0, min(100, int(float(level))))
    press("VolumeDown", 50)
    press("VolumeUp", round(level / 2))
    return f"volume {level // 2 * 2}%"


def start_apps():
    """{name in lower case: AppsFolder id}: everything the Start menu shows, Store apps too."""
    out = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                          "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"],
                         capture_output=True, timeout=25, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    data = json.loads(out.decode("utf-8", "replace") or "[]")
    return {str(x["Name"]): str(x["AppID"]) for x in (data if isinstance(data, list) else [data])}


def pick_app(name, apps):
    want = str(name).strip().lower()
    low = {k.lower(): v for k, v in apps.items()}
    if want in low:
        return low[want]
    near = sorted((k for k in low if want in k or all(w in k for w in want.split())), key=len)
    return low[near[0]] if near else None


def open_it(name):
    """A program from the Start menu, a web address, a folder or a document."""
    name = str(name).strip().strip('"')
    if re.match(r"^https?://", name, re.I):
        os.startfile(name)
        return f"opened {name} in the default browser"
    path = Path(os.path.expandvars(os.path.expanduser(name)))
    if path.is_absolute() and path.exists():
        if path.suffix.lower() in SCRIPTS:
            return "Error: a script is run with the shell tool, not opened."
        os.startfile(str(path))
        return f"opened {path}"
    if re.match(r"^[a-z][\w+.-]+:", name, re.I):
        return "Error: only http(s) addresses, files, folders and programs from the Start menu."
    apps = start_apps()
    app = pick_app(name, apps)
    if not app:
        return f"Error: no program {name!r} in the Start menu. Try its exact name, or its path."
    before = {w["hwnd"] for w in windows()}
    os.startfile("shell:AppsFolder\\" + app)
    for _ in range(20):                  # the next step needs its window
        time.sleep(0.25)
        new = [w for w in windows() if w["hwnd"] not in before]
        if new:
            return f"opened {name}: window \"{new[0]['title']}\" ({new[0]['exe']})"
    return f"started {name} (no new window yet; it may have been open: use do=windows)"


def run(a):
    """One call, on a thread of its own; its answer as text."""
    do = a["do"]
    if do == "key":
        parse_keys(a["keys"])
    with suppress(AttributeError):
        user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))       # real pixels on a scaled screen
    with LOCK:
        if do == "windows":
            return "Open windows, front to back:\n" + listing(windows())
        if do == "open":
            return open_it(a["name"])
        if do == "volume":
            return set_volume(a["level"])
        if do == "key" and MEDIA.match(str(a["keys"])) and not a.get("window"):
            press(a["keys"], times_of(a))
            return f"pressed {a['keys']}"
        if do == "screenshot" and not a.get("window"):
            return screenshot(None)
        if do == "click" and a.get("ref") in (None, "") and not a.get("window"):
            w = None                     # x, y of a screenshot: guard_point looks at what is there
        elif do in ("click", "type", "scroll") and a.get("ref") not in (None, ""):
            w = None                     # the window the number came from
        else:
            w, error = target(a, do)
            if error:
                return error
        if do == "read":
            return read(w, a.get("find"))[0]
        if do == "screenshot":
            return screenshot(w)
        if do == "focus":
            return f"in front: {w['title']}" if front(w["hwnd"]) else "Error: Windows did not bring it to the front."
        if w and not front(w["hwnd"]):
            return "Error: Windows did not bring that window to the front; ask the user to click on it."
        if do == "click":
            x, y, item = point(a)
            guard_point(x, y, do)
            click_at(x, y, a.get("button") or "left", 2 if truth(a.get("double")) else 1)
            return f"clicked {item_name(item) if item else f'{x},{y}'}. Read the window again to see what changed."
        if do == "scroll":
            if a.get("ref") not in (None, ""):
                x, y, _ = point(a)
            else:
                left, top, right, bottom = _rect(w["hwnd"])
                x, y = (left + right) // 2, (top + bottom) // 2
            user32.SetCursorPos(x, y)
            _send(_mouse(0x0800, (-120 if a.get("direction") != "up" else 120) * 5 * times_of(a)))
            return "scrolled. Read the window again."
        if do == "type":
            if a.get("ref") not in (None, ""):
                x, y, item = point(a)
                if item.get("p"):
                    return "Error: a password field: the user types it."
                guard_point(x, y, do)
                click_at(x, y)
                if item.get("t") == "Edit" and not truth(a.get("append")):
                    press("ctrl+Home ctrl+shift+End")     # classic fields do not know ctrl+a
            type_text(a["text"])
            if truth(a.get("submit")):
                press("Enter")
            return "typed. Read the window again to check it."
        press(a["keys"], times_of(a))
        return f"pressed {a['keys']} in {w['title']}"


def truth(v):
    return str(v).strip().lower() in ("1", "true", "yes")


def times_of(a):
    with suppress(TypeError, ValueError):
        return max(1, min(50, int(a.get("times") or 1)))
    return 1


def item_name(item):
    return f"{KINDS.get(item.get('t'), '')} {str(item.get('n') or '')[:80]}".strip()


def key(a):
    """What the call does, for permission rules and "always": the target is part of it, so a yes to one button is
    not a yes to every button."""
    do = str(a.get("do") or "")
    if not do:
        return ""
    if a.get("ref") not in (None, ""):
        item = {}
        with suppress(TypeError, ValueError):
            item = SEEN["items"].get(int(a["ref"])) or {}
        what = item_name(item) or f"[{a['ref']}]"
        if WINDOWS and SEEN["hwnd"]:
            what += " @ " + _exe(SEEN["hwnd"])
    else:
        what = " ".join(str(a[k]) for k in ("window", "name", "keys", "level", "x", "y") if a.get(k) not in (None, ""))
    text = str(a.get("text") or "")
    return " ".join(x for x in (do, what, text[:200]) if x)


def check(a, read_only=False):
    """Error text for a call that must not run, else None."""
    if not WINDOWS:
        return "Error: the computer tool works on Windows only."
    do = a.get("do")
    if do not in DO:
        return f"Error: do must be one of: {', '.join(DO)}."
    if read_only and do not in READ_DO:
        return "Error: plan mode — only looking is allowed (windows, read, screenshot)."
    if do == "screenshot" and NO_VISION:
        return "Error: this model does not see pictures (no_vision); use read."
    missing = [k for k in NEEDS.get(do, ()) if a.get(k) in (None, "")]
    return f"Error: {do} needs {', '.join(missing)}." if missing else None


async def act(a, read_only=False):
    error = check(a, read_only)
    if error:
        return error
    try:
        return await asyncio.to_thread(run, a)
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return f"Error: {e}"
