"""`maxed app` (`python local_agent.py --app`): maxedcode's desktop window, the same on Windows, macOS and Linux.

The window is the Electron program in desktop/electron (see electron.py for how Electron itself gets here). It
starts the local server itself, or reuses the one already running (desktop/electron/server.js), so this only
starts the window and returns.

When no window can be had, the page opens in the default web browser instead:
* `--browser` or MAXEDCODE_APP_BROWSER=1 asks for that;
* Linux without a display (an SSH session) has nowhere to show a window;
* Electron could not be downloaded (no internet on the first start) or Windows does not let it run (Smart App Control).
On Windows desktop/webview2 (webview2_window) comes first: the same page and abilities, drawn by WebView2 from
Windows PowerShell, all signed by Microsoft. Else a window of Microsoft Edge without tabs and address bar (edge_window), which looks like the app.
Then the server is started here (`--app --serve`, output in ~/.maxedcode-app/server-<port>.log) and told that its
page is a browser tab: nobody reports a tab's closing, so the server exits once no page has asked anything for a
while. `--no-window` only prints the page address (tests, a remote browser).
"""
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from .. import plat
from . import electron

APP_HOME = Path.home() / ".maxedcode-app"
AGENT_DIR = Path(__file__).resolve().parents[2]
AGENT = AGENT_DIR / "local_agent.py"
DEFAULT_PORT = 3077
NOPROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


NOREDIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)


def say(text):
    print(f"maxedcode app: {text}", flush=True)


def port_of(argv, default=DEFAULT_PORT):
    if "--port" in argv:
        return int(argv[argv.index("--port") + 1])
    return default


def has_display(env=None):
    """Linux needs an X11 or Wayland session for any window; Windows and macOS always have one."""
    env = os.environ if env is None else env
    return not sys.platform.startswith("linux") or bool(env.get("DISPLAY") or env.get("WAYLAND_DISPLAY"))


def choose(argv, env=None):
    """How to show the page: "window" (Electron), "browser" (the default browser) or "none" (--no-window)."""
    env = os.environ if env is None else env
    if "--no-window" in argv:
        return "none"
    if "--browser" in argv or env.get("MAXEDCODE_APP_BROWSER") == "1":
        return "browser"
    return "window" if has_display(env) else "browser"


def old_window_asks(argv, stdout=1):
    """The window of 1.4 and older (desktop\\app\\maxedcode.exe) starts its server as `--app --port N`, without
    --serve, with the output in a file it reads the address from. While an update installs under it, that window is
    still open: it gets its server, not a second window. `maxed app` in a console or by a shortcut is no such call."""
    if os.name != "nt" or "--port" not in argv or {"--browser", "--no-window"} & set(argv):
        return False
    try:
        return stat.S_ISREG(os.fstat(stdout).st_mode)
    except OSError:
        return False


def remove_old_window():
    """desktop\\app of an install: the window of 1.4 and older. The update left it, since that window was open."""
    old = AGENT_DIR / "desktop" / "app"
    if old.is_dir() and not electron.in_use(old / "maxedcode.exe"):
        shutil.rmtree(old, ignore_errors=True)


def app_dir():
    """desktop/electron: inside the program folder of an install, next to the agent folder in the repository."""
    for desktop in (AGENT_DIR / "desktop", AGENT_DIR.parent / "desktop"):
        if (desktop / "electron" / "main.js").is_file():
            return desktop / "electron"
    return None


# ---------- the window ----------

def start_window(port):
    """The app's window: Electron, on Windows else WebView2. -> False when neither can be had here."""
    if electron_window(port):
        return True
    folder = app_dir()
    return os.name == "nt" and folder is not None and webview2_window(folder.parent / "webview2", port)


def electron_window(port):
    """Starts the Electron window (Electron is downloaded the first time). -> False when there is no window to be
    had here; the reason has been said."""
    folder = app_dir()
    if folder is None:
        say("desktop/electron is missing from this copy of maxedcode")
        return False
    program = electron.find(folder) or download(folder)
    if program is None:
        return False
    electron.clean_up(program)
    from ..settings import configs
    command = [str(program), str(folder), f"--port={port}", f"--python={sys.executable}", f"--agent={AGENT}",
               f"--configs={configs.DIR}"]
    if electron.needs_no_sandbox(program):
        command.append("--no-sandbox")
    APP_HOME.mkdir(parents=True, exist_ok=True)
    try:
        with open(APP_HOME / "window.log", "ab") as log:
            log.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} {command}\n".encode("utf-8", "replace"))
            log.flush()
            process = subprocess.Popen(command, cwd=str(Path.home()), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                       close_fds=True, **detached())
    except OSError as e:
        say(f"the window did not start: {e}")
        return False
    return runs(process)


def webview2_window(folder, port, seconds=30):
    """The window for where Electron cannot be had: Smart App Control refuses it, no internet (desktop/webview2). -> True when it is open, or was and came to the front."""
    script = folder / "maxedcode.ps1"
    if not script.is_file() or electron.processor() != "x64":       # its WebView2Loader.dll is x64 only
        return False
    shown = APP_HOME / f"window-{port}.hwnd"                         # the window writes it as soon as it exists
    APP_HOME.mkdir(parents=True, exist_ok=True)
    before = shown.stat().st_mtime_ns if shown.exists() else 0
    command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-STA", "-File", str(script),
               "-Port", str(port), "-Python", sys.executable, "-Agent", str(AGENT), "-Data", str(APP_HOME)]
    try:
        with open(APP_HOME / "window.log", "ab") as log:
            process = subprocess.Popen(command, cwd=str(Path.home()), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                       close_fds=True, creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError as e:
        say(f"the window did not start: {e}")
        return False
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if process.poll() is not None:
            return process.returncode == 0
        if shown.exists() and shown.stat().st_mtime_ns != before:
            return True
        time.sleep(0.1)
    process.kill()
    return False


def edge_window(url):
    """The page in a window of its own of Microsoft Edge (every Windows 10 / 11 has it, signed by Microsoft), with a
    profile of its own. -> True when it opened."""
    if os.name != "nt":
        return False
    program = next((p for p in (Path(os.environ.get(root) or "C:/none") / "Microsoft/Edge/Application/msedge.exe"
                                for root in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")) if p.is_file()), None)
    if program is None:
        return False
    profile = APP_HOME / "edge"
    command = [str(program), f"--app={url}", f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check"]
    if not profile.exists():
        command.append("--window-size=1500,950")          # later it remembers its own size
        copy_old_storage(profile / "Default" / "Local Storage")
    try:
        subprocess.Popen(command, cwd=str(Path.home()), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, close_fds=True, **detached())
    except OSError:
        return False
    return True


def copy_old_storage(target):
    """The settings of the window of 1.4 and older, once (as copyOldWindowStorage in desktop/electron/main.js)."""
    source = APP_HOME / "webview2" / "EBWebView" / "Default" / "Local Storage"
    try:
        shutil.copytree(source, target, ignore=shutil.ignore_patterns("LOCK"))
    except (OSError, shutil.Error):
        shutil.rmtree(target, ignore_errors=True)         # none there, or it is open: the page starts afresh


def runs(process, seconds=2):
    """False when the window ends at once with an error: a system library is missing (Linux), or Windows' Smart App
    Control blocked a part of it. 0 is fine: the window was open already and came to the front."""
    try:
        code = process.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        return True
    if code:
        say(f"the window did not start (exit code {code}, see {APP_HOME / 'window.log'})")
    return code == 0


def download(folder):
    """Electron, when setup or an update could not get it. Started by a shortcut there is no console to say so in:
    a small window shows how far it is."""
    if sys.stdout is not None and sys.stdout.isatty():
        return electron.install(folder, say)
    try:
        import tkinter as tk
        from tkinter import ttk
        root = tk.Tk()
    except Exception:                 # no Tk in this Python, no display
        return electron.install(folder, say)
    root.title("maxedcode")
    root.resizable(False, False)
    label = ttk.Label(root, text="Downloading the app window (only once) ...")
    label.pack(padx=24, pady=(20, 8))
    bar = ttk.Progressbar(root, length=340, maximum=100)
    bar.pack(padx=24, pady=(0, 22))
    root.protocol("WM_DELETE_WINDOW", lambda: None)       # closing it would only hide that the download goes on
    state = {"done": 0, "total": 0}
    result = []

    def work():
        result.append(electron.install(folder, say, lambda done, total: state.update(done=done, total=total)))

    def show():
        if not worker.is_alive():
            root.destroy()
            return
        if state["total"]:
            bar["value"] = 100 * state["done"] / state["total"]
            label["text"] = f"Downloading the app window (only once): {state['done'] >> 20} of {state['total'] >> 20} MB"
        root.after(150, show)
    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    show()
    root.mainloop()
    worker.join()
    return result[0] if result else None


def detached():
    """Popen options for a program that outlives this one and has no console of its own."""
    if os.name == "nt":
        return {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


# ---------- the server, for the browser instead of the window ----------

def listening(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def token_accepted(url):
    """A valid token answers with the redirect that sets the cookie; a stale one gets 401."""
    try:
        with NOREDIRECT.open(url, timeout=3) as r:
            return r.status == 302
    except urllib.error.HTTPError as e:
        e.close()
        return e.code == 302
    except (OSError, ValueError):
        return False


def url_file(port):
    return APP_HOME / f"app-url-{port}.txt"


def ensure_server(port, wait=90):
    """The page URL with its token: the running server's, or a new one started in the background. None + a
    reason said when it cannot be had."""
    if listening(port):
        try:
            known = url_file(port).read_text(encoding="utf-8").strip()
        except OSError:
            known = ""
        if f"127.0.0.1:{port}/" in known and token_accepted(known):
            return known
        say(f"port {port} is taken by another program: start with --port <other>")
        return None
    APP_HOME.mkdir(parents=True, exist_ok=True)
    log = APP_HOME / f"server-{port}.log"
    err = APP_HOME / f"server-{port}.log.err"
    cmd = [sys.executable, str(AGENT), "--app", "--serve", "--port", str(port)]
    with open(log, "wb") as out, open(err, "wb") as errs:
        proc = subprocess.Popen(cmd, cwd=str(Path.home()), stdin=subprocess.DEVNULL, stdout=out, stderr=errs,
                                close_fds=True, env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
                                **detached())
    start = time.monotonic()
    end, told = start + wait, False
    while time.monotonic() < end:
        time.sleep(0.15)
        if not told and time.monotonic() - start > 3:
            say("starting ...")           # the first start of a fresh install can take a while
            told = True
        try:
            m = re.search(r"maxedcode app: (http\S+)", log.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            m = None
        if m:
            url_file(port).write_text(m.group(1), encoding="ascii")
            return m.group(1)
        if proc.poll() is not None:
            break
    with_err = ""
    try:
        with_err = err.read_text(encoding="utf-8", errors="replace").strip()[-1500:]
    except OSError:
        pass
    say("the server did not start" + (f":\n{with_err}" if with_err else f" (see {log})"))
    return None


def quit_server(url, browser=False):
    """The page closed: the server exits once no turn runs (a running turn goes on). `browser`: the page is a browser
    tab whose closing nobody reports, so the server keeps that wish even when the page loads again and exits
    once no page has asked anything for a while (an open page pings every 10 s)."""
    try:
        quit_url = url.replace("/?t=", "/api/quit?t=") + ("&browser=1" if browser else "&now=1")
        req = urllib.request.Request(quit_url, data=b"", method="POST")
        with NOPROXY.open(req, timeout=3):
            pass
    except (OSError, ValueError):
        pass


# ---------- maxed app ----------

def launch(argv):
    """`--app`: the window, else the page in the browser. -> exit code."""
    port = port_of(argv)
    remove_old_window()
    how = choose(argv)
    if how == "window" and start_window(port):
        return 0
    url = ensure_server(port)
    if not url:
        return 1
    if how == "none":
        say(url)
        return 0
    if how == "window" and edge_window(url):
        quit_server(url, browser=True)
        return 0
    if not plat.open_path(url):
        # no browser here (an SSH session): the address is printed, the server stays until stopped
        say(f"open this address in a browser: {url}")
        return 0
    say("opened in your web browser")
    quit_server(url, browser=True)
    return 0
