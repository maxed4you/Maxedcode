"""The app window on every system: `maxed app` starts the Electron window (webapp/window.py), which Electron
build gets downloaded for which computer (webapp/electron.py), and the browser instead when there is no window.

Runs on any OS: the system and processor are patched where a test is about another one.
"""
import hashlib
import io
import json
import os
import sys
import subprocess
import tempfile
import threading
import time
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

_HOME = tempfile.TemporaryDirectory(prefix="maxedcode-window-tests-")
os.environ["AGENT_HOME"] = _HOME.name

from maxedcode.settings import configs  # noqa: E402
from maxedcode.webapp import electron, server, window       # noqa: E402

APP_DIR = Path(__file__).resolve().parents[2] / "desktop" / "electron"


class ChooseTests(unittest.TestCase):
    def test_window_unless_asked_for_the_browser_or_no_display(self):
        env = {"DISPLAY": ":0"}
        self.assertEqual(window.choose(["--app"], env), "window")
        self.assertEqual(window.choose(["--app", "--browser"], env), "browser")
        self.assertEqual(window.choose(["--app"], {**env, "MAXEDCODE_APP_BROWSER": "1"}), "browser")
        self.assertEqual(window.choose(["--app", "--no-window"], env), "none")
        for system, expected in (("linux", "browser"), ("darwin", "window"), ("win32", "window")):
            with patch.object(window.sys, "platform", system):
                self.assertEqual(window.choose(["--app"], {}), expected, system)    # Linux without X11 / Wayland

    def test_the_app_folder_is_found_in_the_repository(self):
        self.assertEqual(window.app_dir(), APP_DIR)


class LaunchTests(unittest.TestCase):
    URL = "http://127.0.0.1:3077/?t=abc"

    def launch(self, how, started=True, opened=True, edge=False):
        calls = []
        with patch.object(window, "choose", lambda argv: how), \
                patch.object(window, "start_window", lambda port: calls.append(("window", port)) or started), \
                patch.object(window, "ensure_server", lambda port: calls.append(("server", port)) or self.URL), \
                patch.object(window, "quit_server", lambda url, browser=False: calls.append(("quit", browser))), \
                patch.object(window, "edge_window", lambda url: edge and not calls.append(("edge", url))), \
                patch.object(window.plat, "open_path", lambda url: calls.append(("browser", url)) or opened), \
                patch.object(window, "say", lambda text: calls.append(("say", text))):
            self.assertEqual(window.launch(["--app"]), 0)
        return calls

    def test_the_window_starts_its_server_itself(self):
        self.assertEqual(self.launch("window"), [("window", 3077)])

    def test_without_a_window_the_browser_and_a_server_that_ends_when_idle(self):
        calls = self.launch("window", started=False)
        self.assertEqual(calls, [("window", 3077), ("server", 3077), ("browser", self.URL),
                                 ("say", "opened in your web browser"), ("quit", True)])

    def test_windows_without_electron_gets_a_window_of_edge(self):
        calls = self.launch("window", started=False, edge=True)
        self.assertEqual(calls, [("window", 3077), ("server", 3077), ("edge", self.URL), ("quit", True)])
        self.assertNotIn("edge", [c[0] for c in self.launch("browser", edge=True)])       # the browser was asked for

    def test_without_electron_the_webview2_window_on_windows_only(self):
        for system, expected in (("nt", ("webview2", 3077)), ("posix", False)):
            with patch.object(window, "electron_window", lambda port: False), \
                    patch.object(window, "app_dir", lambda: APP_DIR), \
                    patch.object(window, "os", type("os", (), {"name": system})), \
                    patch.object(window, "webview2_window", lambda folder, port: (folder.name, port)):
                self.assertEqual(window.start_window(3077), expected)

    @unittest.skipUnless(os.name == "nt", "WebView2 is Windows only")
    def test_the_webview2_window_compiles_and_a_failure_is_told(self):
        script = APP_DIR.parent / "webview2" / "maxedcode.ps1"
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-STA", "-File", str(script), "-Check"],
                           capture_output=True, text=True, errors="replace", timeout=120)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "compiled"), r.stderr)
        with tempfile.TemporaryDirectory() as d, patch.object(window, "APP_HOME", Path(d) / "home"), \
                patch.object(electron, "processor", lambda: "x64"):
            self.assertFalse(window.webview2_window(Path(d), 3099))                  # no script: Edge
            (Path(d) / "maxedcode.ps1").write_text("exit 1", encoding="ascii")
            self.assertFalse(window.webview2_window(Path(d), 3099))

    def test_both_windows_give_the_page_the_same(self):
        import re
        names = r"^  (?:  )?(\w+): "
        preload = (APP_DIR / "preload.js").read_text(encoding="utf-8")
        bridge = (APP_DIR.parent / "webview2" / "maxedcode.cs").read_text(encoding="utf-8-sig")
        bridge = bridge[bridge.index("window.maxedcodeDesktop = "):bridge.index('})()";')]
        self.assertEqual(sorted(re.findall(names, preload[preload.index("exposeInMainWorld"):], re.M)),
                         sorted(re.findall(names, bridge, re.M)))

    def test_asked_for_the_browser(self):
        self.assertEqual(self.launch("browser")[0], ("server", 3077))
        self.assertEqual(self.launch("browser", opened=False)[-1], ("say", f"open this address in a browser: {self.URL}"))

    def test_server_main_hands_app_to_the_window_on_every_system(self):
        with patch.object(window, "launch", lambda argv: 7):
            with self.assertRaises(SystemExit) as stop:
                server.main(["local_agent.py", "--app"])
        self.assertEqual(stop.exception.code, 7)


class StartWindowTests(unittest.TestCase):
    def start(self, program, no_sandbox=False):
        started = []
        with tempfile.TemporaryDirectory() as home, \
                patch.object(window, "APP_HOME", Path(home)), \
                patch.object(window.electron, "install", lambda folder, say: program), \
                patch.object(window.electron, "needs_no_sandbox", lambda path: no_sandbox), \
                patch.object(window.subprocess, "Popen", lambda command, **kw: started.append((command, kw))), \
                patch.object(window, "runs", lambda process: True), \
                patch.object(window.electron, "find", lambda folder: None), \
                patch.object(window.electron, "clean_up", lambda path: None), \
                patch.object(window, "download", lambda folder: program), \
                patch.object(window, "say", lambda text: None):
            result = window.electron_window(3091)
        return result, started

    def test_the_command_names_the_app_port_python_and_agent(self):
        ok, started = self.start(Path("/e/electron"))
        self.assertTrue(ok)
        command, options = started[0]
        self.assertEqual(command, [str(Path("/e/electron")), str(APP_DIR), "--port=3091",
                                   f"--python={sys.executable}", f"--agent={window.AGENT}",
                                   f"--configs={configs.DIR}"])
        self.assertEqual(options["stdin"], window.subprocess.DEVNULL)          # it outlives `maxed app`

    def test_linux_without_a_usable_sandbox(self):
        ok, started = self.start(Path("/e/electron"), no_sandbox=True)
        self.assertEqual(started[0][0][-1], "--no-sandbox")

    def test_no_electron_no_window(self):
        self.assertEqual(self.start(None), (False, []))


class ElectronBuildTests(unittest.TestCase):
    def test_the_version_comes_from_package_json(self):
        version = electron.version(APP_DIR)
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        self.assertEqual(json.loads((APP_DIR / "package.json").read_text(encoding="utf-8"))["devDependencies"]["electron"],
                         version)

    def test_every_system_and_processor_gets_its_own_build(self):
        cases = [("win32", "AMD64", "x64"), ("win32", "ARM64", "arm64"), ("darwin", "x86_64", "x64"),
                 ("darwin", "arm64", "arm64"), ("linux", "x86_64", "x64"), ("linux", "aarch64", "arm64"),
                 ("linux", "riscv64", "")]
        for system, machine, processor in cases:
            with patch.object(electron.sys, "platform", system), \
                    patch.object(electron.platform, "machine", lambda m=machine: m), \
                    patch.object(electron, "windows_machine", lambda: ""), \
                    patch.object(electron, "run_quietly", lambda command: ""):
                self.assertEqual((electron.system(), electron.processor()), (system, processor), (system, machine))

    def test_an_arm_computer_gets_arm_even_under_an_emulated_python(self):
        with patch.object(electron.sys, "platform", "win32"), \
                patch.object(electron.platform, "machine", lambda: "AMD64"), \
                patch.object(electron, "windows_machine", lambda: "arm64"):
            self.assertEqual(electron.processor(), "arm64")
        with patch.object(electron.sys, "platform", "darwin"), \
                patch.object(electron.platform, "machine", lambda: "x86_64"), \
                patch.object(electron, "run_quietly", lambda command: "1"):         # Rosetta on Apple silicon
            self.assertEqual(electron.processor(), "arm64")

    def test_sums_are_read_from_the_release_list(self):
        sums = "aa11 *electron-v1.0.0-linux-x64.zip\nbb22 *electron-v1.0.0-win32-arm64.zip\n"
        self.assertEqual(electron.expected_sha256(sums, "electron-v1.0.0-win32-arm64.zip"), "bb22")
        self.assertEqual(electron.expected_sha256(sums, "electron-v1.0.0-darwin-x64.zip"), "")


class ElectronDownloadTests(unittest.TestCase):
    """install(): the download is checked, unpacked into the shared folder, and older versions go."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        root = Path(self.dir.name)
        self.app = root / "app"
        self.app.mkdir()
        (self.app / "package.json").write_text(json.dumps({"devDependencies": {"electron": "9.9.9"}}), encoding="utf-8")
        self.cache = root / "cache"
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as z:
            info = zipfile.ZipInfo("electron")
            info.external_attr = 0o755 << 16
            z.writestr(info, b"program")
            z.writestr("resources/default_app.asar", b"app")
        self.archive = buffer.getvalue()
        self.messages = []
        self.patches = [patch.object(electron, "CACHE", self.cache),
                        patch.object(electron.sys, "platform", "linux"),
                        patch.object(electron, "processor", lambda: "arm64")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.dir.cleanup()

    def install(self, sums):
        def download_file(url, target, follow):
            Path(target).write_bytes(self.archive)
        with patch.object(electron, "download_text", lambda url: sums), \
                patch.object(electron, "download_file", download_file):
            return electron.install(self.app, self.messages.append)

    def test_a_good_download_is_unpacked_and_old_versions_go_at_the_start(self):
        old, recent = self.cache / "1.0.0-linux-arm64", self.cache / "2.0.0-linux-arm64"
        for folder in (old, recent):
            folder.mkdir(parents=True)
        month_ago = time.time() - 30 * 86400
        os.utime(old, (month_ago, month_ago))
        digest = hashlib.sha256(self.archive).hexdigest()
        program = self.install(f"{digest} *electron-v9.9.9-linux-arm64.zip\n")
        self.assertEqual(program, self.cache / "9.9.9-linux-arm64" / "electron")
        self.assertEqual(program.read_bytes(), b"program")
        if os.name != "nt":
            self.assertTrue(os.access(program, os.X_OK))
        self.assertTrue(old.exists())               # its window may be the one that downloads this update
        electron.clean_up(program)
        self.assertEqual(sorted(p.name for p in self.cache.iterdir()), ["2.0.0-linux-arm64", "9.9.9-linux-arm64"])
        self.assertEqual(electron.find(self.app), program)            # the next start downloads nothing

    def test_a_damaged_download_leaves_nothing(self):
        self.assertIsNone(self.install("0" * 64 + " *electron-v9.9.9-linux-arm64.zip\n"))
        self.assertIn("damaged", self.messages[-1])
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_a_release_without_this_build(self):
        self.assertIsNone(self.install("aa *electron-v9.9.9-linux-x64.zip\n"))
        self.assertIn("not in the release", self.messages[-1])

    def test_a_developer_copy_from_npm_comes_first(self):
        dist = self.app / "node_modules" / "electron" / "dist"
        dist.mkdir(parents=True)
        (dist / "electron").write_bytes(b"dev")
        self.assertEqual(electron.find(self.app), dist / "electron")


class SlowLineTests(unittest.TestCase):
    """download_file(): a connection that breaks goes on from where it stopped."""
    DATA = bytes(range(256)) * 4096                      # 1 MB
    RANGES = True

    def setUp(self):
        test = self
        self.asked = []

        class Cuts(BaseHTTPRequestHandler):
            def do_GET(self):
                start = int((self.headers.get("Range") or "bytes=0-")[6:-1]) if test.RANGES else 0
                test.asked.append(start)
                if start >= len(test.DATA):
                    self.send_response(416)
                    self.end_headers()
                    return
                self.send_response(206 if start else 200)
                self.send_header("Content-Length", str(len(test.DATA) - start))
                self.end_headers()
                piece = 400_000 if len(test.asked) < 3 else len(test.DATA)
                self.wfile.write(test.DATA[start:start + piece])         # then the connection is closed

            def log_message(self, *args):
                pass
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Cuts)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/x.zip"
        self.dir = tempfile.TemporaryDirectory()
        self.file = Path(self.dir.name) / "x.zip.part"
        sleep = patch.object(electron.time, "sleep", lambda seconds: None)
        sleep.start()
        self.addCleanup(sleep.stop)

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.dir.cleanup()

    def test_goes_on_after_a_cut(self):
        seen = []
        electron.download_file(self.url, self.file, lambda done, total: seen.append((done, total)))
        self.assertEqual(self.file.read_bytes(), self.DATA)
        self.assertGreater(self.asked[1], 0)
        self.assertEqual(seen[-1], (len(self.DATA), len(self.DATA)))
        electron.download_file(self.url, self.file)             # complete already: nothing after it, no error
        self.assertEqual(self.file.read_bytes(), self.DATA)

    def test_a_proxy_without_ranges_starts_over(self):
        self.RANGES = False
        electron.download_file(self.url, self.file)
        self.assertEqual(self.file.read_bytes(), self.DATA)

    def test_out_of_time_keeps_what_has_arrived(self):
        def stop(done, total):
            raise electron.OutOfTime("later")
        with self.assertRaises(electron.OutOfTime):
            electron.download_file(self.url, self.file, stop)
        self.assertGreater(self.file.stat().st_size, 0)

    def test_one_download_at_a_time_and_a_dead_one_does_not_block(self):
        lock = Path(self.dir.name) / "download.lock"
        self.assertTrue(electron.take_lock(lock))
        self.assertFalse(electron.take_lock(lock))
        long_ago = time.time() - 2 * electron.LOCK_STALE
        os.utime(lock, (long_ago, long_ago))
        self.assertTrue(electron.take_lock(lock))


class WindowProcessTests(unittest.TestCase):
    def run_code(self, code, seconds=20):
        process = subprocess.Popen([sys.executable, "-c", code])
        try:
            with patch.object(window, "say", lambda text: None):
                return window.runs(process, seconds)
        finally:
            process.kill()
            process.wait()

    def test_a_window_that_dies_at_once_is_no_window(self):
        self.assertFalse(self.run_code("raise SystemExit(127)"))         # a missing library, a blocked file
        self.assertTrue(self.run_code("pass"))                           # it was open: that one came to the front
        self.assertTrue(self.run_code("import time; time.sleep(60)", 0.5))

    @unittest.skipUnless(os.name == "nt", "a running program is locked on Windows")
    def test_a_running_program_is_in_use(self):
        import shutil
        with tempfile.TemporaryDirectory() as d:
            program = Path(d) / "ping.exe"
            shutil.copy(Path(os.environ["SystemRoot"]) / "System32" / "PING.EXE", program)
            self.assertFalse(electron.in_use(program))
            process = subprocess.Popen([str(program), "-n", "30", "127.0.0.1"], stdout=subprocess.DEVNULL)
            try:
                self.assertTrue(electron.in_use(program))
            finally:
                process.kill()
                process.wait()


class OldWindowTests(unittest.TestCase):
    """The C# window of 1.4 is still open when the update to this one installs under it."""

    @unittest.skipUnless(os.name == "nt", "that window was Windows only")
    def test_it_gets_its_server_and_a_console_the_new_window(self):
        with tempfile.TemporaryFile() as log:
            self.assertTrue(window.old_window_asks(["x", "--app", "--port", "3077"], log.fileno()))
            self.assertFalse(window.old_window_asks(["x", "--app"], log.fileno()))
            self.assertFalse(window.old_window_asks(["x", "--app", "--port", "1", "--no-window"], log.fileno()))
        read, write = os.pipe()
        try:
            self.assertFalse(window.old_window_asks(["x", "--app", "--port", "3077"], write))
        finally:
            os.close(read)
            os.close(write)

    def test_its_files_go_once_it_is_closed(self):
        with tempfile.TemporaryDirectory() as d, patch.object(window, "AGENT_DIR", Path(d)):
            old = Path(d) / "desktop" / "app"
            old.mkdir(parents=True)
            (old / "maxedcode.exe").write_bytes(b"x")
            with patch.object(electron, "in_use", lambda program: True):
                window.remove_old_window()
            self.assertTrue(old.exists())
            window.remove_old_window()
            self.assertFalse(old.exists())


class SandboxTests(unittest.TestCase):
    def test_only_linux_with_restricted_namespaces_and_no_root_helper(self):
        with patch.object(electron.sys, "platform", "darwin"):
            self.assertFalse(electron.needs_no_sandbox("/x/electron"))
        values = {"/proc/sys/kernel/apparmor_restrict_unprivileged_userns": 1}
        with patch.object(electron.sys, "platform", "linux"), \
                patch.object(electron, "read_number", lambda path: values.get(path)):
            self.assertTrue(electron.needs_no_sandbox("/nowhere/electron"))      # Ubuntu 24.04, helper not set up
            values.clear()
            self.assertFalse(electron.needs_no_sandbox("/nowhere/electron"))     # user namespaces are allowed


class ServerForTheBrowserTests(unittest.TestCase):
    """Without a window the page opens in a browser tab: the server is reused or started, and told when to end."""

    def serve(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        serving = threading.Thread(target=httpd.serve_forever, daemon=True)
        serving.start()
        return httpd, serving, f"http://127.0.0.1:{httpd.server_address[1]}/?t={server.TOKEN}"

    def tearDown(self):
        for flag in (server.QUIT_WHEN_IDLE, server.QUIT_STICKY, server.QUIT_NOW):
            flag.clear()

    def test_reuses_a_running_server_and_a_tab_ends_it_when_idle(self):
        httpd, _, url = self.serve()
        port = httpd.server_address[1]
        try:
            with tempfile.TemporaryDirectory() as d, patch.object(window, "APP_HOME", Path(d)):
                window.url_file(port).write_text(url, encoding="ascii")
                self.assertEqual(window.ensure_server(port), url)
                window.url_file(port).write_text(url[:-3] + "bad", encoding="ascii")
                with patch.object(window, "say", lambda text: None):
                    self.assertIsNone(window.ensure_server(port))       # someone else's server on the port
                window.quit_server(url, browser=True)
                self.assertTrue(server.QUIT_WHEN_IDLE.is_set())
                self.assertTrue(server.QUIT_STICKY.is_set())
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_closing_the_window_ends_an_idle_server_at_once(self):
        # the next window must start a new server: reusing the old one kept a downloaded update from installing
        httpd, serving, url = self.serve()
        try:
            check = window.urllib.request.Request(url.replace("/?t=", "/api/quit?t=") + "&check=1", data=b"",
                                                  method="POST")
            with window.NOPROXY.open(check, timeout=5) as r:
                self.assertEqual(json.loads(r.read()), {"running": 0})
            self.assertFalse(server.QUIT_WHEN_IDLE.is_set())        # asking is not closing
            window.quit_server(url)
            serving.join(timeout=5)
            self.assertFalse(serving.is_alive())
            self.assertTrue(server.QUIT_NOW.is_set())
        finally:
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
