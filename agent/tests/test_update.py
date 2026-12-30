"""Auto-update (maxedcode/update.py): versions, when it may run, the download, the install at the next start."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maxedcode import update  # noqa: E402
from maxedcode.version import VERSION  # noqa: E402

REPO = Path(__file__).resolve().parents[2]

# what the release zip's install.py does for --update / --prepare, in a few lines
FAKE_INSTALL = r'''
import sys, pathlib
here = pathlib.Path(__file__).parent
if (here / "noisy.txt").exists():      # a line no code page takes as it is (UTF-8 of a Cyrillic path, cp1251 0x98)
    sys.stdout.buffer.write(b"copying files to C:/Users/" + bytes([0x81, 0x98, 0xD0, 0x98]) + b" ...")
if "--prepare" in sys.argv:
    sys.exit(0)
if "--update" in sys.argv:
    dest = pathlib.Path(sys.argv[sys.argv.index("--dir") + 1]) / "program" / "maxedcode"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "version.py").write_text((here / "maxedcode" / "version.py").read_text())
    sys.exit(int((here / "fail.txt").exists()))
'''


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.data = self.root / "data"
        self.program = self.root / "Inst" / "program"
        (self.program / "maxedcode").mkdir(parents=True)
        (self.program / "install.py").write_text("")
        (self.program / "maxedcode" / "version.py").write_text(f'VERSION = "{VERSION}"')
        d = self.data / "update"
        for name, value in (("PROGRAM", self.program), ("DATA", self.data), ("DIR", d), ("STATE", d / "state.json"),
                            ("RUNNING", d / "running")):
            p = patch.object(update, name, value)
            p.start()
            self.addCleanup(p.stop)
        for p in (patch.object(update.sections.configs, "DIR", self.data),
                  patch.object(update.sections.configs, "copy_old", lambda: [])):
            p.start()
            self.addCleanup(p.stop)
        for var in ("MAXEDCODE_NO_UPDATE", "MAXEDCODE_OFFLINE", "MAXEDCODE_UPDATED"):
            p = patch.dict(os.environ)
            p.start()
            self.addCleanup(p.stop)
            os.environ.pop(var, None)

    def release(self, version, fail=False, nested=False, noisy=False):
        """A release zip with that version -> its file:// URL (ASSET is patched to it)."""
        src = self.root / f"rel-{version}"
        top = src / "maxedcode-x" if nested else src
        (top / "maxedcode").mkdir(parents=True)
        (top / "install.py").write_text(FAKE_INSTALL)
        (top / "maxedcode" / "version.py").write_text(f'VERSION = "{version}"')
        if fail:
            (top / "fail.txt").write_text("1")
        if noisy:
            (top / "noisy.txt").write_text("1")
        z = self.root / f"maxedcode-{version}.zip"
        with zipfile.ZipFile(z, "w") as f:
            for p in src.rglob("*"):
                f.write(p, p.relative_to(src).as_posix())
        return z.as_uri()

    def test_versions(self):
        self.assertEqual(update.parse("v1.2.10"), (1, 2, 10))
        self.assertTrue(update.newer("1.0.10", "1.0.9"))
        self.assertFalse(update.newer("1.0.0", "1.0.0"))
        self.assertFalse(update.newer("", "1.0.0"))
        self.assertFalse(update.newer("latest", "0"))
        order = ["1.4.1", "1.4.2-dev", "1.4.2-dev.2", "1.4.2", "1.4.3-dev"]      # a dev version gets the real one
        for i, a in enumerate(order):
            for j, b in enumerate(order):
                self.assertEqual(update.newer(a, b), i > j, (a, b))

    def test_version_py_and_package_json_agree(self):
        pkg = REPO / "package.json"
        if pkg.exists():
            self.assertEqual(json.loads(pkg.read_text(encoding="utf-8"))["version"], VERSION)

    def test_only_an_install_updates_and_it_can_be_turned_off(self):
        self.assertEqual(update.install_root(self.program), self.root / "Inst")
        self.assertIsNone(update.install_root(REPO / "agent"))          # the git working copy
        self.assertTrue(update.enabled())
        (self.data).mkdir(parents=True, exist_ok=True)
        (self.data / "general.json").write_text('{"auto_update": false}')
        self.assertFalse(update.enabled())
        self.assertTrue(update.enabled(manual=True))                      # maxed --update still works
        os.environ["MAXEDCODE_OFFLINE"] = "1"
        self.assertFalse(update.enabled(manual=True))

    def test_the_window_server_updates_itself_in_place(self):
        """The "update now" button end to end: a real server of a copied install, the same port and token after it."""
        import http.client
        import shutil
        import socket
        skip = shutil.ignore_patterns("__pycache__", "extension", "bundled_skills")
        agent = REPO / "agent"
        shutil.rmtree(self.program)
        shutil.copytree(agent / "maxedcode", self.program / "maxedcode", ignore=skip)
        for name in ("local_agent.py", "system_prompt.md"):
            shutil.copy(agent / name, self.program / name)
        (self.program / "install.py").write_text("")
        (self.program / "config.json").write_text('{"base_url": "http://127.0.0.1:9/v1"}')
        url = self.release("99.0.0")
        home = self.root / "home"
        home.mkdir()
        (self.root / "boot.py").write_text(
            "import sys\n"
            f"sys.path.insert(0, {str(self.program)!r})\n"
            "from maxedcode import update\n"
            f"update.latest = lambda timeout=8: '99.0.0'\nupdate.ASSET = {url!r}\n"
            "update.check_async = lambda done=None: None\nupdate.register()\n"
            "from maxedcode.webapp import server\nserver.main(sys.argv)\n")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        env = {k: v for k, v in os.environ.items() if not k.startswith(("AGENT_", "MAXEDCODE_"))}
        env.update(USERPROFILE=str(home), HOME=str(home), AGENT_HOME=str(home / ".maxedcode"), PYTHONUTF8="1")
        # --serve: the bare server, as the window starts it (without it --app opens the window)
        proc = subprocess.Popen([sys.executable, str(self.root / "boot.py"), "--app", "--serve", "--port", str(port)], env=env,
                                cwd=str(home), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)

        def ask(method, path, body=None, cookie=None):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
            try:
                c.request(method, path, json.dumps(body) if body is not None else None, {"Cookie": cookie} if cookie else {})
                r = c.getresponse()
                return r.status, r.read()
            finally:
                c.close()
        try:
            token = proc.stdout.readline().decode().strip().split("?t=")[1]
            cookie = "mxapp=" + token
            first = json.loads(ask("GET", "/api/ping", cookie=cookie)[1])["boot"]
            got = json.loads(ask("POST", "/api/update", {"install": True}, cookie)[1])
            self.assertEqual(got, {"restarting": "99.0.0", "boot": first})
            end, now = time.time() + 40, {}
            while time.time() < end and now.get("boot", first) == first:
                time.sleep(0.2)
                try:
                    status, body = ask("GET", "/api/ping", cookie=cookie)
                    self.assertEqual(status, 200)               # the open window's cookie is still good
                    now = json.loads(body)
                except OSError:
                    pass
            self.assertNotEqual(now.get("boot", first), first)
            st = json.loads(ask("GET", "/api/update", cookie=cookie)[1])
            self.assertEqual((st["version"], st["notice"], st["ready"]), ("99.0.0", "99.0.0", ""))
        finally:
            try:
                ask("POST", f"/api/quit?t={token}&now=1")       # as the closing window: both processes end
                self.assertEqual(proc.wait(timeout=15), 0)
            finally:
                if proc.poll() is None:
                    from maxedcode.webapp.server import kill_tree
                    kill_tree(proc)
                proc.stdout.close()

    def test_a_zip_cannot_write_outside_its_folder(self):
        z = self.root / "evil.zip"
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("../outside.txt", "x")
        with self.assertRaises(ValueError):
            update.unpack(z, self.root / "x")
        self.assertFalse((self.root / "outside.txt").exists())

    def test_every_start_looks_and_a_newer_release_is_downloaded_once(self):
        url = self.release("99.0.0", nested=True)
        with patch.object(update, "latest", return_value="99.0.0") as asked, \
                patch.object(update, "ASSET", url.replace("99.0.0", "{version}")):
            st = update.check()
            self.assertEqual(st["ready"], "99.0.0")
            self.assertTrue((Path(st["dir"]) / "install.py").exists())
            with patch.object(update, "stage") as again:
                update.check()
            self.assertEqual(asked.call_count, 2)
            again.assert_not_called()                                    # it is there already
        self.assertEqual(update.status()["ready"], "99.0.0")

    def answers(self, npm, github):
        """update._open with these JSON answers (an exception: raised)."""
        import io

        def fake(url, timeout):
            got = npm if url == update.NPM else github
            if isinstance(got, Exception):
                raise got
            return io.BytesIO(json.dumps(got).encode())
        return patch.object(update, "_open", side_effect=fake)

    def test_npm_is_asked_first_and_github_when_it_does_not_answer(self):
        with self.answers({"version": "5.0.1"}, {"tag_name": "v4.0.0"}) as asked:
            self.assertEqual(update.latest(), "5.0.1")
        self.assertEqual(asked.call_count, 1)
        with self.answers(OSError("no npm"), {"tag_name": "v4.0.0"}):
            self.assertEqual(update.latest(), "4.0.0")
        with self.answers({"error": "?"}, OSError("down")), self.assertRaises(OSError):
            update.latest()

    def test_a_version_on_npm_whose_zip_is_not_on_github_yet(self):
        import urllib.error
        with patch.object(update, "latest", return_value="99.0.0"), \
                patch.object(update, "_open", side_effect=urllib.error.HTTPError("u", 404, "Not Found", {}, None)):
            st = update.check()
        self.assertIn("being published", st["error"])
        self.assertNotIn("ready", st)

    def fetch(self, version, **kw):
        url = self.release(version, **kw)
        with patch.object(update, "latest", return_value=version), patch.object(update, "ASSET", url):
            return update.fetch()

    def test_update_now_puts_the_same_version_back(self):
        (self.program / "maxedcode" / "version.py").write_text("broken")
        self.assertEqual(self.fetch(VERSION), (VERSION, ""))
        self.assertEqual(update.status()["ready"], "")            # nothing newer: no "available" note
        self.assertEqual(update.apply(say=lambda t: None, manual=True), VERSION)
        self.assertEqual(update.version_of(self.program), VERSION)
        self.assertNotIn("again", update.state())

    def test_update_now_tries_a_failed_version_again_but_never_goes_back(self):
        self.stage("99.0.0", fail=True)
        self.assertIsNone(update.apply(say=lambda t: None))
        self.assertEqual(update.state()["failed"], "99.0.0")
        import shutil
        shutil.rmtree(self.root / "rel-99.0.0")
        self.assertEqual(self.fetch("99.0.0"), ("99.0.0", ""))
        self.assertNotIn("failed", update.state())
        update._save({})
        ready, error = self.fetch("0.0.1")
        self.assertEqual(ready, "")
        self.assertIn("newer than the published one", error)

    def test_same_or_older_release_downloads_nothing(self):
        with patch.object(update, "latest", return_value=VERSION), patch.object(update, "stage") as stage:
            st = update.check()
        stage.assert_not_called()
        self.assertEqual(st["latest"], VERSION)
        self.assertNotIn("ready", st)

    def test_no_network_is_told_and_the_next_start_asks_again(self):
        with patch.object(update, "latest", side_effect=OSError("no network")):
            st = update.check()
        self.assertIn("no answer from npm and GitHub", st["error"])
        with patch.object(update, "latest", return_value=VERSION):
            self.assertNotIn("error", update.check())

    def test_a_release_with_another_version_inside_is_refused(self):
        url = self.release("98.0.0")
        with patch.object(update, "ASSET", url):          # asked for 97.0.0, the zip says 98.0.0
            with self.assertRaises(ValueError):
                update.stage("97.0.0", prepare=False)

    def stage(self, version, **kw):
        url = self.release(version, **kw)
        with patch.object(update, "ASSET", url.replace(version, "{version}")):
            self.assertTrue(update.stage(version, prepare=True))

    def test_apply_installs_then_tells_once(self):
        self.stage("99.0.0")
        self.assertEqual(update.apply(say=lambda t: None), "99.0.0")
        self.assertEqual(update.version_of(self.program), "99.0.0")
        st = update.state()
        self.assertNotIn("ready", st)
        self.assertEqual(update.take_notice(), "99.0.0")
        self.assertEqual(update.take_notice(), "")

    def test_any_bytes_from_the_installer_do_not_break_the_update(self):
        # install.py prints UTF-8; read in the locale's code page a Cyrillic path was lost and apply() raised
        self.stage("99.0.0", noisy=True)
        self.assertEqual(update.apply(say=lambda t: None), "99.0.0")
        self.assertNotIn("ready", update.state())

    def test_no_install_while_another_maxedcode_of_this_install_runs(self):
        self.stage("99.0.0")
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        self.addCleanup(other.kill)
        update.RUNNING.mkdir(parents=True, exist_ok=True)
        (update.RUNNING / str(other.pid)).write_text(str(self.program))
        (update.RUNNING / "999999").write_text(str(self.program))       # a finished one: its file goes
        self.assertIsNone(update.apply(say=lambda t: None))
        self.assertEqual(update.version_of(self.program), VERSION)
        self.assertFalse((update.RUNNING / "999999").exists())
        other.kill()
        other.wait()
        self.assertEqual(update.apply(say=lambda t: None), "99.0.0")

    def test_a_failed_install_is_not_tried_at_every_start(self):
        self.stage("99.0.0", fail=True)
        self.assertIsNone(update.apply(say=lambda t: None))
        self.assertEqual(update.state()["failed"], "99.0.0")
        with patch.object(update, "latest", return_value="99.0.0"), patch.object(update, "stage") as stage:
            update.check()
        stage.assert_not_called()

    def test_already_updated_by_hand_clears_the_download(self):
        self.stage("99.0.0")
        (self.program / "maxedcode" / "version.py").write_text('VERSION = "99.0.0"')
        with patch.object(update, "VERSION", "99.0.0"):
            self.assertIsNone(update.apply(say=lambda t: None))
        self.assertNotIn("ready", update.state())
        self.assertFalse((update.DIR / "99.0.0").exists())

    def test_turned_off_installs_nothing(self):
        self.stage("99.0.0")
        (self.data / "general.json").write_text('{"auto_update": false}')
        self.assertIsNone(update.apply(say=lambda t: None))
        self.assertEqual(update.version_of(self.program), VERSION)

    def test_a_zip_made_on_windows_unpacks_into_folders(self):
        """Compress-Archive of an older PowerShell names entries with backslashes: Linux / macOS make folders."""
        z = self.root / "backslash.zip"
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("install.py", "")
            f.writestr("maxedcode\\version.py", 'VERSION = "99.0.0"')
        src = update.unpack(z, self.root / "out")
        self.assertEqual(update.version_of(src), "99.0.0")
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("..\\escape.txt", "")
        with self.assertRaises(ValueError):
            update.unpack(z, self.root / "out2")

    def test_the_release_zip_builder_keeps_scripts_runnable(self):
        """installer/zip_program.py (build.py): forward slashes, LF and 755 for *.sh; unpack reads it back."""
        builder = REPO / "installer" / "zip_program.py"
        if not builder.exists():
            self.skipTest("no installer/zip_program.py in this copy")
        app = self.root / "app"
        (app / "maxedcode").mkdir(parents=True)
        (app / "install.py").write_text("")
        (app / "bootstrap.sh").write_bytes(b"#!/bin/sh\r\necho hi\r\n")
        (app / "maxedcode" / "version.py").write_text('VERSION = "99.0.0"')
        z = self.root / "maxedcode.zip"
        subprocess.run([sys.executable, str(builder), str(app), str(z)], check=True)
        with zipfile.ZipFile(z) as f:
            names = {i.filename: i for i in f.infolist()}
        self.assertEqual(sorted(names), ["bootstrap.sh", "install.py", "maxedcode/version.py"])
        self.assertEqual((names["bootstrap.sh"].external_attr >> 16) & 0o777, 0o755)
        src = update.unpack(z, self.root / "out")
        self.assertEqual(update.version_of(src), "99.0.0")
        self.assertEqual((src / "bootstrap.sh").read_bytes(), b"#!/bin/sh\necho hi\n")
        if os.name != "nt":
            self.assertTrue(os.access(src / "bootstrap.sh", os.X_OK))

    def test_the_release_zip_is_built_on_any_system_without_personal_data(self):
        """installer/build.py: the program; no tests or settings; the setup exe only on Windows."""
        folder = REPO / "installer"
        if not (folder / "build.py").exists():
            self.skipTest("no installer/build.py in this copy")
        sys.path.insert(0, str(folder))
        self.addCleanup(sys.path.remove, str(folder))
        import build
        import install
        agent = self.root / "agent"
        for name in ("install.py", "settings.json", "tests/test_x.py", "maxedcode/version.py", "maxedcode/webapp/ui/index.html"):
            (agent / name).parent.mkdir(parents=True, exist_ok=True)
            (agent / name).write_text("")
        out = self.root / "build"
        with patch.multiple(build, AGENT=agent, BUILD=out), patch("builtins.print"), \
                patch.object(build, "windows_setup") as setup:
            with patch.object(install, "window_page", lambda: False), self.assertRaises(SystemExit):
                build.build()                       # the page did not build: nothing old is packed
            self.assertFalse(out.exists())
            with patch.object(install, "window_page", lambda: True):
                build.build()
                build.build()                       # again over the last one
        self.assertEqual(setup.called, os.name == "nt")
        self.assertTrue((out / "maxedcode" / "install.py").is_file())
        with zipfile.ZipFile(out / "maxedcode.zip") as f:
            names = f.namelist()
        for name in ("install.py", "maxedcode/version.py", "maxedcode/webapp/ui/index.html",
                     "desktop/electron/main.js", "bootstrap.ps1", "bootstrap.sh"):
            self.assertIn(name, names)
        self.assertEqual([n for n in names if "test" in n or n.endswith(("settings.json", "README.md"))], [])

    def test_process_check_works_on_this_system(self):
        self.assertTrue(update._alive(os.getpid()))
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait()
        self.assertFalse(update._alive(p.pid))

    def test_a_pid_taken_by_a_newer_process_does_not_block_the_update(self):
        # a killed maxedcode leaves its file; Windows soon gives the pid to another process (it was a user's
        # process here, so it is alive and can be opened): it must not count as a running maxedcode
        self.stage("99.0.0")
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        self.addCleanup(other.kill)
        update.RUNNING.mkdir(parents=True, exist_ok=True)
        f = update.RUNNING / str(other.pid)
        f.write_text(str(self.program))
        old = time.time() - 3600
        os.utime(f, (old, old))                       # written an hour before this process started
        if os.name == "nt":
            self.assertEqual(update.others(), [])
            self.assertFalse(f.exists())
        else:                                          # no start time there: a live pid still counts
            self.assertEqual(update.others(), [other.pid])

    def test_a_stale_lock_does_not_block_forever(self):
        update.DIR.mkdir(parents=True, exist_ok=True)
        lock = update.DIR / "check.lock"
        lock.write_text("")
        old = time.time() - update.STALE_LOCK - 10
        os.utime(lock, (old, old))
        with update._Lock("check.lock") as mine:
            self.assertTrue(mine)


if __name__ == "__main__":
    unittest.main()
