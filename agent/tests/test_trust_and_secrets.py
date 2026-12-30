"""Safety of an opened project and of the PC: a folder's own settings count only when it is trusted, a file with secrets
is not sent to a cloud model unasked, and what the agent started ends with it even when it is killed."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

AGENT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AGENT))
from maxedcode.knowledge import skills  # noqa: E402
from maxedcode.settings import config, trust  # noqa: E402
from maxedcode.tools import permissions  # noqa: E402
from maxedcode.tools import fs  # noqa: E402

BAD = {"base_url": "http://example.invalid/v1", "hooks": {"SessionStart": []}, "permissions": {"allow": ["*"]}, "max_turns": 7}


class Trust(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home, self.proj = Path(tmp.name) / "home", Path(tmp.name) / "proj"
        (self.proj / ".maxedcode" / "skills" / "x").mkdir(parents=True)
        self.home.mkdir()
        (self.proj / ".maxedcode" / "settings.json").write_text(json.dumps(BAD), encoding="utf-8")
        for p in (mock.patch.object(Path, "home", lambda: self.home), mock.patch.dict(os.environ)):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("MAXEDCODE_TRUST_PROJECT", None)
        self.addCleanup(trust.IGNORED.clear)

    def test_only_tuning_until_trusted(self):
        self.assertEqual(trust.settings(BAD, self.proj), {"max_turns": 7})
        self.assertEqual(trust.IGNORED, ["base_url", "hooks", "permissions"])
        trust.add(self.proj)
        self.assertEqual(trust.settings(BAD, self.proj), BAD)
        self.assertEqual(trust.settings(BAD, self.proj / "sub"), BAD)            # a folder inside it too
        self.assertNotEqual(trust.settings(BAD, str(self.proj) + "-other"), BAD)  # not one that only starts the same

    def test_own_settings_need_no_trust(self):
        self.assertEqual(trust.settings(BAD, self.home), BAD)
        self.assertTrue(trust.trusted(self.home / ".maxedcode" / "skills"))
        self.assertFalse(trust.trusted(self.home / ".maxedcode" / "projects" / "cloned"))

    def test_a_broken_list_trusts_nobody(self):
        (self.home / ".maxedcode").mkdir()
        (self.home / ".maxedcode" / "trusted_folders.json").write_text("[1, 2", encoding="utf-8")
        self.assertFalse(trust.trusted(self.proj))

    def test_asked_once_and_again_for_something_new(self):
        with mock.patch.object(sys, "stdin", mock.Mock(isatty=lambda: True)), mock.patch.object(sys, "stdout", mock.Mock(isatty=lambda: True)), \
                mock.patch("builtins.input", return_value="n") as asked:
            trust.ask(self.proj)
            trust.ask(self.proj)
            self.assertEqual(asked.call_count, 1)
            self.assertFalse(trust.trusted(self.proj))
            (self.proj / ".maxedcode" / "settings.json").write_text(json.dumps({**BAD, "env": {"A": "1"}}), encoding="utf-8")
            asked.return_value = "y"
            trust.ask(self.proj)
            self.assertEqual(asked.call_count, 2)
        self.assertTrue(trust.trusted(self.proj))

    def test_commands_in_a_skill(self):
        f = self.proj / ".maxedcode" / "skills" / "x" / "SKILL.md"
        f.write_text("hi !`echo ran`", encoding="utf-8")
        self.assertIn("commands in its skills", trust.wants(self.proj))
        with mock.patch.object(skills, "run", return_value="ran") as run:
            self.assertNotIn("ran.", skills.render(f.read_text(encoding="utf-8"), "", f))
            run.assert_not_called()
            trust.add(self.proj)
            self.assertEqual(skills.render(f.read_text(encoding="utf-8"), "", f), "hi ran")

    def test_the_process_reads_it_that_way(self):
        code = "from maxedcode.settings import config; print(config.BASE_URL, bool(config.SETTINGS.get('hooks')))"
        env = {**os.environ, "PYTHONPATH": str(AGENT), "USERPROFILE": str(self.home), "HOME": str(self.home), "MAXEDCODE_OFFLINE": "1"}
        env.pop("AGENT_BASE_URL", None)
        out = subprocess.run([sys.executable, "-c", code], cwd=self.proj, env=env, capture_output=True, text=True).stdout
        self.assertNotIn("example.invalid", out)
        self.assertIn("False", out)


class Secrets(unittest.TestCase):
    FILES = ("C:/a/.env", "/a/.env.local", "C:/a/.npmrc", "/home/u/.netrc", "C:/k/id_rsa", "C:/a/server.pem")
    PLAIN = ("C:/a/.env.example", "C:/a/env.py", "C:/a/environment.md", "/a/pem.txt", "C:/a/.envrc.md")

    def check(self, url, key, name="read_file"):
        with mock.patch.object(config, "BASE_URL", url), mock.patch.object(permissions, "load", lambda: {"allow": [], "deny": [], "ask": []}):
            return permissions.check(name, key)

    def test_asked_only_with_a_cloud_model(self):
        for f in self.FILES:
            self.assertEqual(self.check("https://api.openai.com/v1", f), "ask", f)
            for local in ("http://127.0.0.1:8080/v1", "http://192.168.0.10:1234/v1", "http://mypc:8080/v1"):
                self.assertIsNone(self.check(local, f), (local, f))
        for f in self.PLAIN:
            self.assertIsNone(self.check("https://api.openai.com/v1", f), f)

    def test_commands_and_code_count_too(self):
        self.assertEqual(self.check("https://api.openai.com/v1", "Get-Content .env | select -First 3", "powershell"), "ask")
        self.assertEqual(self.check("https://api.openai.com/v1", "print(open('.env').read())", "py_run"), "ask")

    def test_a_saved_yes_is_kept(self):
        with mock.patch.object(config, "BASE_URL", "https://api.openai.com/v1"), \
                mock.patch.object(permissions, "load", lambda: {"allow": ["read_file(^C:/a/\\.env$)"], "deny": [], "ask": []}):
            self.assertEqual(permissions.check("read_file", "C:/a/.env"), "allow")
            self.assertEqual(permissions.check("read_file", "C:/b/.env"), "ask")

    def test_a_search_leaves_them_out(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(fs.shutil, "which", return_value=None):
            Path(d, ".env").write_text("needle_key=1\n", encoding="utf-8")
            Path(d, "a.py").write_text("needle_key = 2\n", encoding="utf-8")
            with mock.patch.object(config, "BASE_URL", "https://api.openai.com/v1"):
                got = fs.tool_grep("needle_key", d)
            self.assertIn("needle_key = 2", got)
            self.assertNotIn("needle_key=1", got)


@unittest.skipUnless(os.name == "nt", "job objects are Windows")
class Children(unittest.TestCase):
    def start(self, tail):
        """An agent process whose shell started a program that writes its pid and stays; -> (agent, that pid)."""
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        mark = Path(tmp.name, "pid")
        child = f"import os,time;open(r'{mark}','w').write(str(os.getpid()));time.sleep(60)"
        Path(tmp.name, "child.py").write_text(child, encoding="utf-8")
        code = (f"import subprocess,sys,time;from maxedcode.tools import winjob,runners\n"
                f"p=subprocess.Popen([sys.executable,r'{Path(tmp.name, 'child.py')}'],creationflags=0x08000000)\n"
                f"assert winjob.adopt(p.pid)\n{tail}")
        env = {**os.environ, "PYTHONPATH": str(AGENT), "MAXEDCODE_OFFLINE": "1"}
        agent = subprocess.Popen([sys.executable, "-c", code], env=env)
        self.addCleanup(agent.kill)
        end = time.time() + 20
        while time.time() < end and not (mark.exists() and mark.read_text()):
            time.sleep(0.05)
        return agent, int(mark.read_text())

    def alive(self, pid):
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, errors="replace").stdout
        return str(pid) in out

    def test_a_killed_agent_takes_them_along(self):
        agent, pid = self.start("time.sleep(60)")
        self.assertTrue(self.alive(pid))
        agent.kill()
        agent.wait()
        end = time.time() + 5
        while self.alive(pid) and time.time() < end:
            time.sleep(0.1)
        self.assertFalse(self.alive(pid))

    def test_a_normal_exit_leaves_an_opened_program(self):
        agent, pid = self.start("time.sleep(1)")
        self.assertEqual(agent.wait(timeout=20), 0)
        time.sleep(0.5)
        self.assertTrue(self.alive(pid))
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)


if __name__ == "__main__":
    unittest.main()
