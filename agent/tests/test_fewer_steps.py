"""Fewer model steps: edits and their check in one reply, a search that shows the code it found, a broken file repaired in
parts, a word when the check has passed; and what a compaction carries over (whole requests, the files in work)."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from maxedcode.knowledge import hooks  # noqa: E402
from maxedcode.settings import config  # noqa: E402
from maxedcode.turn import batch, compact  # noqa: E402
from maxedcode.turn.loopguard import LoopGuard  # noqa: E402
from maxedcode.shelltool import NAME as SHELL  # noqa: E402
from maxedcode.tools import fs, undo  # noqa: E402


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        p = mock.patch.object(undo, "snap")
        p.start()
        self.addCleanup(p.stop)

    def put(self, name, text):
        f = self.root / name
        f.write_bytes(text.encode("utf-8"))
        return str(f)


class Batch(unittest.TestCase):
    def test_groups_keep_the_order(self):
        self.assertEqual(batch.groups([True, True, False, True, False, True, True]), [[0, 1], [2], [3], [4], [5, 6]])
        self.assertEqual(batch.groups([]), [])

    def test_only_commands_wait_for_a_failed_edit(self):
        b = batch.Barrier()
        b.done("edit_file", {"path": "C:/p/a.py"}, "OK, edited a.py")
        self.assertIsNone(b.skip(SHELL))
        b.done(SHELL, {}, "Error: exit code 1")                    # a failed command stops nothing
        self.assertIsNone(b.skip(SHELL))
        b.done("patch", {"path": "C:/p/b.py"}, "Error: old_text found 0 times")
        self.assertIn("patch of b.py failed", b.skip(SHELL))
        self.assertTrue(b.skip("py_run"))
        for name in ("read_file", "grep", "edit_file", "write_file"):
            self.assertIsNone(b.skip(name))
        b = batch.Barrier()
        b.done("write_file", {"path": "x"}, "The user rejected the action.")
        self.assertTrue(b.skip(SHELL))


class HeadlessBatch(Folder):
    """The real loop against a scripted server: what ran, in which order."""

    def run_replies(self, *replies):
        import http.server
        import subprocess
        import threading
        seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def send(self, o):
                b = json.dumps(o).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                self.send({"object": "list", "data": [{"id": "m"}]})

            def do_POST(self):
                q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append(q)
                calls = replies[len(seen) - 1] if len(seen) <= len(replies) else None
                msg = {"role": "assistant", "content": None if calls else "done"}
                if calls:
                    msg["tool_calls"] = [{"index": i, "id": f"c{len(seen)}{i}", "type": "function",
                                          "function": {"name": n, "arguments": json.dumps(a)}} for i, (n, a) in enumerate(calls)]
                fin = "tool_calls" if calls else "stop"
                if not q.get("stream"):
                    return self.send({"id": "1", "object": "chat.completion", "created": 1, "model": "m", "choices": [
                        {"index": 0, "message": msg, "finish_reason": fin}], "usage": {"prompt_tokens": 9, "completion_tokens": 9, "total_tokens": 18}})
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                for c in ({"delta": msg, "finish_reason": None}, {"delta": {}, "finish_reason": fin}):
                    self.wfile.write(b"data: " + json.dumps({"id": "1", "object": "chat.completion.chunk", "created": 1, "model": "m",
                                                            "choices": [{"index": 0, **c}]}).encode() + b"\n\n")
                self.wfile.write(b"data: [DONE]\n\n")
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("AGENT_", "MAXEDCODE_"))}
        agent = Path(__file__).resolve().parent.parent / "local_agent.py"
        r = subprocess.run([sys.executable, str(agent), "--home", str(self.root / "home"), "--base-url",
                            f"http://127.0.0.1:{srv.server_port}/v1", "--model", "m", "--ctx", "65536", "--print", "fix a.py and run it"],
                           cwd=self.root, env={**env, "MAXEDCODE_NO_UPDATE": "1"}, capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        return [m["content"] for m in seen[-1]["messages"] if m["role"] == "tool"]

    def test_edit_and_check_in_one_reply(self):
        a = self.put("a.py", "x = 1\nprint(x)\n")
        run = {"command": f'& "{sys.executable}" a.py' if SHELL == "powershell" else f'"{sys.executable}" a.py'}
        out = self.run_replies([("edit_file", {"path": a, "old_text": "x = 1", "new_text": "x = 42"}), (SHELL, run)],
                               [("edit_file", {"path": a, "old_text": "no such text", "new_text": "y"}), (SHELL, run), ("read_file", {"path": a})])
        self.assertIn("42", out[1])
        self.assertIn("ran without an error", out[1])            # the word after a passing check
        self.assertTrue(out[2].startswith("Error"), out[2])
        self.assertTrue(out[3].startswith("Not executed: edit_file of a.py failed"), out[3])
        self.assertIn("x = 42", out[4])                          # reads still run


def LoopGuardWith(name):
    g = LoopGuard()
    g.after("edit_file", {"path": "C:/p/" + name}, "OK", True)
    return g


class Check(unittest.TestCase):
    def after(self, g, name, a, out="ok", ok=True):
        return g.after(name, a, out, ok)

    def test_said_once_after_each_change(self):
        g = LoopGuard()
        self.assertNotIn("ran without an error", self.after(g, SHELL, {"command": "pytest -q"}))      # nothing was changed yet
        self.after(g, "edit_file", {"path": "C:/p/solve.py"}, "OK")
        self.assertNotIn("ran without an error", self.after(g, SHELL, {"command": "git status"}))      # not a check
        for c in ("Remove-Item C:/p/solve.py -Force", "cd C:/p; Get-Content solve.py | Select-Object -First 5", "rm solve.py"):
            self.assertNotIn("ran without an error", self.after(LoopGuardWith("solve.py"), SHELL, {"command": c}), c)
        self.assertNotIn("ran without an error", self.after(g, SHELL, {"command": "python solve.py"}, "Error: exit code 1", False))
        for bad in ("FAILED (failures=3)", "2 failed, 1 passed", "AssertionError: 1 != 2", "Traceback (most recent call last)", "WRONG on n=3"):
            self.assertNotIn("ran without an error", self.after(g, SHELL, {"command": "pytest -q | tail"}, bad), bad)
        self.after(g, "edit_file", {"path": "C:/p/solve.py"}, "OK")
        self.assertIn("ran without an error", self.after(g, SHELL, {"command": "python solve.py < in.txt"}, "5 ok, 0 failed, errors=0"))
        self.assertNotIn("ran without an error", self.after(g, SHELL, {"command": "pytest -q"}, "3 passed"))
        self.after(g, "edit_file", {"path": "C:/p/solve.py"}, "OK")
        self.assertIn("ran without an error", self.after(g, SHELL, {"command": "pytest -q"}, "4 passed"))


class Search(Folder):
    BODY = "".join(f"    line_{i} = {i}\n" for i in range(40))

    def both(self, *args, **kw):
        """The result with ripgrep (when there is one) and with the Python search: they must agree."""
        rg = os.environ.get("TEST_RG") or shutil.which("rg")
        with mock.patch.object(fs.shutil, "which", return_value=None):
            plain = fs.tool_grep(*args, **kw)
        if rg and "appdata" not in str(self.root).lower():
            with mock.patch.object(fs.shutil, "which", return_value=rg):
                self.assertEqual(fs.tool_grep(*args, **kw).replace("/", "\\"), plain.replace("/", "\\"))
        return plain

    def test_one_match_shows_the_code_around_with_its_indentation(self):
        self.put("a.py", "def f():\n" + self.BODY + "    TARGET = 1\n" + self.BODY)
        out = self.both("TARGET", str(self.root))
        self.assertIn("42:     TARGET = 1", out)
        self.assertIn("22-     line_20 = 20", out)
        self.assertIn("62-     line_19 = 19", out)
        self.assertNotIn("21-     ", out)
        self.assertEqual(self.both("TARGET", str(self.root), context=1).count("\n"), 3)     # asked for: as asked

    def test_many_matches_and_data_files_stay_short(self):
        self.put("a.py", ("x = TARGET\n" + self.BODY) * 5)
        self.assertEqual(self.both("TARGET", str(self.root)).count("\n"), 5)
        self.put("b.log", self.BODY + "ONLY\n" + self.BODY)
        self.assertEqual(self.both("ONLY", str(self.root)).count("\n"), 1)

    def test_a_noisy_file_does_not_hide_the_others(self):
        self.put("a_noisy.py", "needle\n" * 500)
        self.put("b.py", "needle = 1\n")
        out = self.both("needle", str(self.root))
        self.assertIn("480 more matches in this file after line 20", out)
        self.assertIn("1: needle = 1", out)

    def test_files_left_out_are_named(self):
        for i in range(12):
            self.put(f"f{i:02}.py", "needle\n" * 15)
        out = self.both("needle", str(self.root))
        self.assertIn("first 100 matches; not shown:", out)
        self.assertIn("f11.py: 15", out)

    def test_one_file_and_no_match(self):
        a = self.put("a.txt", "one\n\ttwo\n")
        self.assertEqual(self.both("two", a), "2: \ttwo")
        self.assertEqual(self.both("three", a), "No matches.")


class Broken(Folder):
    def test_two_errors_are_fixed_one_at_a_time(self):
        a = self.put("a.py", "def f(:\n    pass\n\ndef g(:\n    pass\n")
        out = fs.tool_edit(a, "def f(:", "def f():")
        self.assertTrue(out.startswith("OK"), out)
        self.assertIn("validation FAILED", out)                  # what is left is said
        out = fs.tool_patch(a, [{"old_text": "def g(:", "new_text": "def g():"}])
        self.assertTrue(out.startswith("OK"), out)
        self.assertNotIn("FAILED", out)

    def test_a_good_file_is_still_protected(self):
        a = self.put("a.py", "def f():\n    pass\n")
        for out in (fs.tool_edit(a, "def f():", "def f(:"), fs.tool_patch(a, [{"old_text": "def f():", "new_text": "def f(:"}])):
            self.assertIn("File was not changed", out)
        self.assertEqual(Path(a).read_text(encoding="utf-8"), "def f():\n    pass\n")

    def test_the_end_of_a_test_run_is_kept(self):
        text = hooks._ends("start " + "x" * 20000 + " 3 failed")
        self.assertTrue(text.startswith("start ") and text.endswith(" 3 failed") and len(text) < 5200)


class Compaction(Folder):
    def call(self, name, path, i=0):
        return {"role": "assistant", "content": "", "tool_calls": [{"id": f"c{i}", "type": "function",
                "function": {"name": name, "arguments": json.dumps({"path": path})}}]}

    def body(self, msgs, window, kept=()):
        with mock.patch.object(config, "CTX_WINDOW", window), mock.patch.object(config, "BASE_URL", "http://127.0.0.1:8080/v1"):
            return compact.anchor_body("# Objective\nx", msgs, kept)

    def test_a_long_request_is_whole_on_a_big_window(self):
        task = "Do this. " + "detail " * 1000 + "Do not touch config.py."
        msgs = [{"role": "user", "content": task}]
        self.assertIn(task, self.body(msgs, 131072))
        small = self.body(msgs, 16384)
        self.assertNotIn(task, small)
        self.assertIn("Do this.", small)
        self.assertIn("Do not touch config.py.", small)          # the condition at the end stays

    def test_files_in_work_come_along_as_they_are_now(self):
        a, b, big = self.put("a.py", "OLD\n"), self.put("b.py", "B_TEXT\n"), self.put("big.py", "z = 1\n" * 20000)
        msgs = [self.call("read_file", b), self.call("read_file", big), self.call("edit_file", a)]
        Path(a).write_text("NEW_TEXT\n", encoding="utf-8")
        out = self.body(msgs, 131072)
        self.assertIn("NEW_TEXT", out)
        self.assertIn("B_TEXT", out)
        self.assertLess(len(out), 3000)                          # the big one is only named
        self.assertNotIn("NEW_TEXT", self.body(msgs, 32768))     # no room on a small window
        self.assertNotIn("NEW_TEXT", self.body(msgs, 131072, [self.call("read_file", a)]))     # its text stays anyway
        os.remove(a)
        self.assertIn("B_TEXT", self.body(msgs, 131072))         # deleted since: no error

    def test_they_are_not_copied_from_summary_to_summary(self):
        a = self.put("a.py", "TEXT_ONE\n")
        first = self.body([self.call("edit_file", a)], 131072)
        Path(a).write_text("TEXT_TWO\n", encoding="utf-8")
        old = {"role": "user", "content": f'<compact id="s">\n{first}\n</compact>'}
        again = self.body([old], 131072)
        self.assertIn("TEXT_TWO", again)
        self.assertNotIn("TEXT_ONE", again)
        self.assertEqual(again.count("<open_files>"), 1)
        self.assertNotIn("TEXT_ONE", compact.transcript([old], 131072, 1000))
        self.assertNotIn("TEXT_ONE", compact.summary_text(old))  # the person sees the summary, not the files

    def test_secrets_stay_here(self):
        env = self.put(".env", "KEY=secret_value\n")
        with mock.patch.object(config, "CTX_WINDOW", 131072), mock.patch.object(config, "BASE_URL", "https://api.openai.com/v1"):
            self.assertNotIn("secret_value", compact.anchor_body("x", [self.call("read_file", env)]))


if __name__ == "__main__":
    unittest.main()
