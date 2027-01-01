"""Mouse, keyboard and clipboard for tools/computer.py, and the user's own hands on them.

Everything sent from here carries MARK, so a low-level hook tells it from what the user does. While the tool acts,
Esc stops it, and when the user takes the mouse or types, it gives way instead of fighting for the cursor
(the idea: Freefall, MIT; BUA Dive, MIT).
"""
import ctypes
import os
import re
import threading
import time
from contextlib import suppress

WINDOWS = os.name == "nt"
MARK = 0x6D786364                        # dwExtraInfo of our own input
PACE = 0.015                             # s between characters: Windows 11's Notepad loses some when they come faster
PASTE_FROM = 48                          # characters: longer text, and text with line breaks, is pasted
CLIP_LIMIT = 64 << 20                    # bytes: a bigger clipboard could not be put back, the text is typed then
MOVED = 120                              # px of the user's own mouse that mean "I am using it"
IDLE = 0.5                               # s without the user's input before the tool takes mouse or keyboard
AT_WORK = 3.0                            # s since the user's last key or click: they still work in the window in front

VK = {"enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B, "tab": 0x09, "space": 0x20, "backspace": 0x08,
      "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
      "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "printscreen": 0x2C, "capslock": 0x14, "apps": 0x5D,
      "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "meta": 0x5B,
      "volumemute": 0xAD, "volumedown": 0xAE, "volumeup": 0xAF, "medianext": 0xB0, "mediaprev": 0xB1,
      "mediastop": 0xB2, "mediaplaypause": 0xB3, "playpause": 0xB3, "plus": 0xBB, "minus": 0xBD, "comma": 0xBC,
      "period": 0xBE, **{f"f{i}": 0x6F + i for i in range(1, 13)}}
EXTENDED = {0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x5B, 0x5D, 0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3}
# Win+R / Win+X lead to a command line, past every check the shell tool makes
BLOCKED_KEYS = {frozenset({"win", "r"}), frozenset({"win", "x"})}


class Stopped(Exception):
    """The user stopped the tool, or uses the mouse and keyboard; the text is for the model."""


if WINDOWS:
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ULONG_PTR = ctypes.c_size_t
    LRESULT = ctypes.c_ssize_t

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

    class _KeyEvent(ctypes.Structure):
        _fields_ = [("vk", wintypes.DWORD), ("scan", wintypes.DWORD), ("flags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("extra", ULONG_PTR)]

    class _MouseEvent(ctypes.Structure):
        _fields_ = [("pt", wintypes.POINT), ("data", wintypes.DWORD), ("flags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("extra", ULONG_PTR)]

    class _LastInput(ctypes.Structure):
        _fields_ = [("size", wintypes.UINT), ("time", wintypes.DWORD)]

    HOOK = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int]
    user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOK, wintypes.HINSTANCE, wintypes.DWORD]
    user32.SetWindowsHookExW.restype = wintypes.HANDLE
    user32.CallNextHookEx.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
    user32.CallNextHookEx.restype = LRESULT
    user32.UnhookWindowsHookEx.argtypes = [wintypes.HANDLE]
    user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalSize.restype = ctypes.c_size_t
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.ReleaseMutex.argtypes = [wintypes.HANDLE]
    with suppress(AttributeError):
        user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p


def real_pixels():
    """This thread counts real pixels on a scaled screen."""
    with suppress(AttributeError):
        user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))


# ── The user's own input ──
class Watch:
    """Sees the user's mouse and keyboard while the tool acts (`with WATCH:`); nothing is held back from them."""

    def __init__(self):
        self.esc = self.took = False
        self.moved, self.thread, self.tid = 0, None, 0
        self.sent = self.users = 0.0     # when the last input was sent from here; when the user's own was seen

    def key(self, message, vk, extra):
        if extra == MARK or message not in (0x100, 0x104):
            return
        self.users = time.monotonic()
        if vk == 0x1B:
            self.esc = True
        else:
            self.took = True

    def mouse(self, message, dx, dy, injected, extra):
        if extra == MARK or injected and message == 0x200:       # SetCursorPos comes as a move without our mark
            return
        self.users = time.monotonic()
        if message == 0x200:
            self.moved += abs(dx) + abs(dy)
        else:
            self.took = True

    def _run(self, ready):
        real_pixels()

        def on_key(code, wp, lp):
            if code == 0:
                e = ctypes.cast(lp, ctypes.POINTER(_KeyEvent)).contents
                self.key(wp, e.vk, e.extra)
            return user32.CallNextHookEx(None, code, wp, lp)

        def on_mouse(code, wp, lp):
            if code == 0:
                e, at = ctypes.cast(lp, ctypes.POINTER(_MouseEvent)).contents, wintypes.POINT()
                user32.GetCursorPos(ctypes.byref(at))
                self.mouse(wp, e.pt.x - at.x, e.pt.y - at.y, bool(e.flags & 1), e.extra)
            return user32.CallNextHookEx(None, code, wp, lp)

        calls = HOOK(on_key), HOOK(on_mouse)
        module = kernel32.GetModuleHandleW(None)
        hooks = [user32.SetWindowsHookExW(kind, call, module, 0) for kind, call in zip((13, 14), calls, strict=True)]
        self.tid = kernel32.GetCurrentThreadId()
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)     # makes the queue that WM_QUIT comes to
        ready.set()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        for h in hooks:
            if h:
                user32.UnhookWindowsHookEx(h)

    def __enter__(self):
        self.esc = self.took = False
        self.moved = 0
        ready = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(ready,), daemon=True)
        self.thread.start()
        ready.wait(2)
        return self

    def __exit__(self, *_):
        user32.PostThreadMessageW(self.tid, 0x12, 0, 0)
        self.thread.join(2)

    def check(self, hands=False):
        """Raises Stopped after the user's Esc; with hands, also when the mouse or keyboard is in their use."""
        if self.esc:
            raise Stopped("the user pressed Esc. Do nothing more on the screen; say what is done and ask what they want.")
        if hands and (self.took or self.moved > MOVED):
            raise Stopped("the user is using the mouse or keyboard. Do not repeat it now: say what is left, or ask to go on.")


WATCH = Watch()


class Turn:
    """One maxedcode at the mouse and keyboard at a time (`with TURN:`, inside WATCH): every chat is a process of its own,
    and the input of another one is not the user's, so they would type into each other's windows. Windows frees it when
    the process that has it dies (the idea: Freefall, MIT)."""

    LONGEST = 30.0                       # s to wait for the other one's call to end

    def __init__(self, name="Local\\maxedcode-desktop"):
        self.name, self.handle = name, None

    def __enter__(self):
        if self.handle is None:
            self.handle = kernel32.CreateMutexW(None, False, self.name)
        until = time.monotonic() + self.LONGEST
        while kernel32.WaitForSingleObject(self.handle, 50) not in (0, 0x80):        # 0x80: its owner was killed
            WATCH.check()
            if time.monotonic() > until:
                raise Stopped("another maxedcode chat is working with the windows now. Nothing was done: try again a little later, or tell the user.")
        return self

    def __exit__(self, *_):
        kernel32.ReleaseMutex(self.handle)


TURN = Turn()


def _quiet():
    """Seconds since anybody's last input."""
    last = _LastInput(ctypes.sizeof(_LastInput), 0)
    user32.GetLastInputInfo(ctypes.byref(last))
    return ((kernel32.GetTickCount() - last.time) & 0xFFFFFFFF) / 1000


def at_work():
    """The user has just used the mouse or the keyboard themselves."""
    quiet, now = _quiet(), time.monotonic()
    if now - WATCH.sent > quiet + 0.1:   # the last input was not ours
        WATCH.users = max(WATCH.users, now - quiet)
    return now - WATCH.users < AT_WORK


def take_hands(wait=4.0):
    """Before the first real click or key of a call: the user has to let go of the mouse and keyboard for a moment."""
    until = time.monotonic() + wait
    while _quiet() < IDLE:
        if time.monotonic() > until:
            raise Stopped("the user is using the mouse or keyboard. Nothing was done; ask to go on when they are ready.")
        time.sleep(0.05)
    WATCH.took, WATCH.moved = False, 0


def _free_modifiers():
    """A Ctrl the user still holds (the voice's hotkey) would turn typed letters into commands."""
    until = time.monotonic() + 2
    while any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
        if time.monotonic() > until:
            raise Stopped("the user holds Ctrl, Alt, Shift or Win. Nothing was typed.")
        time.sleep(0.03)


# ── Sending ──
def send(*inputs):
    arr = (_Input * len(inputs))(*inputs)
    if user32.SendInput(len(inputs), arr, ctypes.sizeof(_Input)) != len(inputs):
        raise OSError("Windows did not take the input (a program running as administrator is in front?)")
    WATCH.sent = time.monotonic()


def key_input(vk, up=False):
    i = _Input(type=1)
    i.u.ki = _Key(vk, 0, (2 if up else 0) | (1 if vk in EXTENDED else 0), 0, MARK)
    return i


def _char(unit, up=False):
    i = _Input(type=1)
    i.u.ki = _Key(0, unit, 4 | (2 if up else 0), 0, MARK)
    return i


def mouse_input(flags, data=0):
    i = _Input(type=0)
    i.u.mi = _Mouse(0, 0, data & 0xFFFFFFFF, flags, 0, MARK)
    return i


def cursor():
    at = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(at))
    return at.x, at.y


def click_at(x, y, button="left", times=1):
    WATCH.check(hands=True)
    down, up = {"right": (8, 16), "middle": (32, 64)}.get(button, (2, 4))
    user32.SetCursorPos(x, y)
    time.sleep(0.05)
    for _ in range(times):
        send(mouse_input(down), mouse_input(up))
        time.sleep(0.05)


def wheel(x, y, notches):
    WATCH.check(hands=True)
    user32.SetCursorPos(x, y)
    time.sleep(0.02)
    send(mouse_input(0x0800, 120 * notches))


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


def writes(keys):
    """Some of these keys put a character into a field."""
    return any(len(codes) == 1 and (codes[0] in range(0x30, 0x5B) or codes[0] in range(0xBA, 0xC0) or codes[0] == 0x20)
               or len(codes) == 2 and (codes[0] == 0x10 and codes[1] >= 0x30 or codes == [0x11, 0x56]) or codes == [0x10, 0x2D]
               for codes in parse_keys(keys))


def press(keys, times=1, guard=True):
    """guard=False: volume and media keys, which do not get in the user's way."""
    if guard:
        _free_modifiers()
    for _ in range(times):
        for codes in parse_keys(keys):
            WATCH.check(hands=guard)
            send(*[key_input(c) for c in codes], *[key_input(c, True) for c in reversed(codes)])
            time.sleep(0.03)


def type_text(text):
    """Characters as they are, whatever keyboard layout is on. Long text and lines go through the clipboard: at once,
    and a line break is not the Enter that sends a message."""
    text = str(text).replace("\r\n", "\n")
    if (len(text) >= PASTE_FROM or "\n" in text) and paste(text):
        return
    _free_modifiers()
    for ch in text:
        WATCH.check(hands=True)
        if ch == "\n":
            send(key_input(0x0D), key_input(0x0D, True))
        else:
            raw = ch.encode("utf-16-le")
            units = [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]
            send(*[_char(u) for u in units], *[_char(u, True) for u in units])
        time.sleep(PACE)


# ── Clipboard ──
# handles of pictures, not memory: Windows makes them again from CF_DIB; above 0x80 a program draws them itself
NOT_MEMORY = {2, 3, 9, 14, *range(0x80, 0x90), *range(0x200, 0x400)}


def _open_clipboard():
    for _ in range(20):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.02)
    return False


def _clip_bytes():
    """[(format, bytes)] of the open clipboard; None: too much, or something that cannot be put back."""
    kept, size, fmt = [], 0, 0
    while fmt := user32.EnumClipboardFormats(fmt):
        if fmt in NOT_MEMORY:
            continue
        h = user32.GetClipboardData(fmt)
        n = kernel32.GlobalSize(h) if h else 0
        size += n
        if size > CLIP_LIMIT:
            return None
        at = kernel32.GlobalLock(h) if n else None
        if at:
            kept.append((fmt, ctypes.string_at(at, n)))
            kernel32.GlobalUnlock(h)
    return kept


def _put(fmt, data):
    h = kernel32.GlobalAlloc(2, len(data) or 1)
    at = kernel32.GlobalLock(h)
    ctypes.memmove(at, data, len(data))
    kernel32.GlobalUnlock(h)
    if not user32.SetClipboardData(fmt, h):
        kernel32.GlobalFree(h)


def paste(text):
    """Ctrl+V of this text; what the user had in the clipboard is put back. False: not possible, nothing was done."""
    if not _open_clipboard():
        return False
    try:
        kept = _clip_bytes()
        if kept is None:
            return False
        user32.EmptyClipboard()
        _put(13, (text.replace("\n", "\r\n") + "\0").encode("utf-16-le"))
        for name in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory"):
            _put(user32.RegisterClipboardFormatW(name), b"\0\0\0\0")       # not for Win+V and clipboard managers
    finally:
        user32.CloseClipboard()
    mine = user32.GetClipboardSequenceNumber()
    try:
        press("ctrl+v")
        time.sleep(0.35)                 # the program takes it in its own time
    finally:
        if user32.GetClipboardSequenceNumber() == mine and _open_clipboard():
            try:
                user32.EmptyClipboard()
                for fmt, data in kept:
                    _put(fmt, data)
            finally:
                user32.CloseClipboard()
    return True
