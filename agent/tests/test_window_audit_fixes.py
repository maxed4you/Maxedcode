"""What an audit of the app window found, and messages sent into a running turn.

The real server and the real headless agent run in subprocesses with a temporary home against a scripted local
model server: no network, the real ~\\.maxedcode is never touched. The page's markdown runs under node when it is there.
"""
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_stress_webapp import AGENT_DIR, NO_WINDOW, STATIC, App  # noqa: E402


class Model:
    """A local OpenAI-compatible server. script(n, last, messages) -> {"text", "calls": [(name, args)], "hold": s}."""

    def __init__(self, script):
        self.script, self.requests, self.lock = script, [], threading.Lock()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def send_json(self, body):
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self.send_json({"data": [{"id": "fake"}]})

            def do_POST(self):
                req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                msgs = req.get("messages") or []
                last = next((plain(m) for m in reversed(msgs) if m.get("role") == "user"), "")
                with fake.lock:
                    fake.requests.append(msgs)
                    n = len(fake.requests)
                step = fake.script(n, last, msgs) or {}
                delta = {"role": "assistant", "content": step.get("text", "")}
                if step.get("calls"):
                    delta["tool_calls"] = [{"index": i, "id": f"c{n}_{i}", "type": "function",
                                            "function": {"name": name, "arguments": json.dumps(args)}}
                                           for i, (name, args) in enumerate(step["calls"])]
                finish = "tool_calls" if step.get("calls") else "stop"
                usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
                base = {"id": "x", "created": 1, "model": "fake"}
                with contextlib.suppress(OSError):          # a stopped turn is gone
                    if not req.get("stream"):
                        return self.send_json({**base, "object": "chat.completion", "usage": usage,
                                               "choices": [{"index": 0, "message": delta, "finish_reason": finish}]})
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()

                    def chunk(d, end=None, **extra):
                        body = {**base, "object": "chat.completion.chunk", **extra,
                                "choices": [{"index": 0, "delta": d, "finish_reason": end}]}
                        self.wfile.write(("data: " + json.dumps(body) + "\n\n").encode())
                        self.wfile.flush()
                    until = time.time() + step.get("hold", 0)
                    while time.time() < until:
                        chunk({"reasoning_content": f"t{time.time()} "})
                        time.sleep(0.05)
                    chunk(delta)
                    chunk({}, finish, usage=usage)
                    self.wfile.write(b"data: [DONE]\n\n")

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address):
                pass
        self.httpd = Server(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}/v1"

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def plain(m):
    c = m.get("content")
    return " ".join(str(p.get("text") or "") for p in c) if isinstance(c, list) else str(c or "")


def wait_for(check, timeout=20):
    until = time.time() + timeout
    while time.time() < until:
        got = check()
        if got:
            return got
        time.sleep(0.05)
    raise AssertionError("timed out")


class TempCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def model(self, script):
        m = Model(script)
        self.addCleanup(m.stop)
        return m


# ── headless: messages into a running turn ──
class SteerTests(TempCase):
    def turn(self, script, *flags, prompt="first question"):
        """One headless turn -> its stream-json lines; the script may drop files into self.control."""
        home, self.control, work = self.root / "home", self.root / "control", self.root / "work"
        for d in (home, self.control, work):
            d.mkdir(exist_ok=True)
        self.fake = self.model(script)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("AGENT_", "MAXEDCODE_"))}
        env.update(USERPROFILE=str(home), HOME=str(home), AGENT_HOME=str(home / ".maxedcode"), PYTHONUTF8="1",
                   MAXEDCODE_OFFLINE="1", MAXEDCODE_NO_UPDATE="1", AGENT_BASE_URL=self.fake.base, AGENT_MODEL="fake",
                   AGENT_SERVER="llamacpp", AGENT_CONTROL_DIR=str(self.control), AGENT_MODE="auto", AGENT_FINISH_TOOL="1",
                   MAXEDCODE_MANAGED_SETTINGS=str(self.root / "none.json"))
        r = subprocess.run([sys.executable, str(AGENT_DIR / "local_agent.py"), "--print", "--output-format", "stream-json",
                            "--session", "app-steer", *flags], input=prompt.encode(), cwd=str(work), env=env,
                           capture_output=True, timeout=60, creationflags=NO_WINDOW)
        lines = [json.loads(x) for x in r.stdout.decode("utf-8").splitlines() if x.startswith("{")]
        self.assertTrue(lines, r.stderr.decode("utf-8", "replace")[-2000:])
        saved = next((home / ".maxedcode" / "sessions").rglob("app-steer.json"))
        self.saved = json.loads(saved.read_text(encoding="utf-8"))
        return lines

    def send(self, text, name="steer-1"):
        (self.control / f"{name}.json").write_text(json.dumps({"id": name, "text": text, "shown": text}), encoding="utf-8")

    def users(self, msgs):
        from maxedcode import util
        return [t for t in (util.visible_user_text(m.get("content")) for m in msgs if m.get("role") == "user") if t]

    def test_a_message_after_a_tool_step_reaches_the_next_request(self):
        def script(n, last, msgs):
            if n == 1:
                self.send("also this")
                return {"calls": [("glob", {"pattern": "*.none"})]}
            return {"text": "both done"}
        lines = self.turn(script)
        self.assertEqual([x["text"] for x in lines if x["type"] == "steer"], ["also this"])
        self.assertEqual(self.users(self.fake.requests[1]), ["first question", "also this"])
        self.assertEqual(self.fake.requests[1][:len(self.fake.requests[0])], self.fake.requests[0])     # the prefix stays
        self.assertEqual(self.users(self.saved["msgs"]), ["first question", "also this"])

    def test_a_message_during_the_final_answer_goes_on_in_the_same_turn(self):
        def script(n, last, msgs):
            if n == 1:
                self.send("one more")
                return {"text": "answer one"}
            return {"text": "answer two"}
        lines = self.turn(script)
        kinds = [x["type"] for x in lines if x["type"] in ("assistant", "steer", "result")]
        self.assertEqual(kinds, ["assistant", "steer", "assistant", "result"])
        self.assertEqual(lines[-1]["result"], "answer two")

    def test_a_message_waiting_at_finish(self):
        def script(n, last, msgs):
            if n == 1:
                self.send("wait, also that")
                return {"calls": [("finish", {"text": "finished one"})]}
            return {"text": "finished two"}
        lines = self.turn(script)
        said = [(x["type"], x.get("text") or (x.get("message") or {}).get("content") or x.get("result")) for x in lines
                if x["type"] in ("assistant", "steer", "result")]
        self.assertLess(said.index(("assistant", "finished one")), said.index(("steer", "wait, also that")))
        self.assertEqual(said[-1], ("result", "finished two"))

    def test_the_last_step_leaves_the_message_for_the_next_turn(self):
        def script(n, last, msgs):
            if n == 2:
                self.send("too late")
            return {"calls": [("glob", {"pattern": f"*.none{n}"})]} if n < 3 else {"text": "out of steps"}
        lines = self.turn(script, "--max-turns", "2")
        self.assertFalse([x for x in lines if x["type"] == "steer"])
        self.assertTrue((self.control / "steer-1.json").exists())


# ── headless: compaction keeps what it replaces ──
class ArchiveTests(TempCase):
    def test_replaced_messages_and_the_title_stay(self):
        from maxedcode import util
        with patch.object(util, "session_file", lambda sid, cwd=None: self.root / f"{sid}.json"), \
             patch.object(util, "index_session"), patch.dict(util._EXTRAS, clear=True):
            old = [{"role": "user", "content": "the first question"}, {"role": "assistant", "content": "a"}]
            util.save_session(old, "app-x")
            util.archive_messages("app-x", old)
            new = [{"role": "user", "content": '<compact id="a">\nsummary\n</compact>'}, {"role": "user", "content": "later"}]
            util.save_session(new, "app-x")
            util.archive_messages("app-x", new[:1])
            util.save_session(new[1:], "app-x")
            data = json.loads((self.root / "app-x.json").read_text(encoding="utf-8"))
        self.assertEqual(data["archive"], old + new[:1])
        self.assertEqual(data["title"], "the first question")
        self.assertEqual(data["msgs"], new[1:])

    def test_headless_compaction_archives(self):
        import asyncio
        from maxedcode import headless
        msgs = [{"role": "system", "content": "s"}]
        for i in range(12):
            msgs += [{"role": "user", "content": f"question {i} " + "x" * 400}, {"role": "assistant", "content": "answer " + "y" * 400}]
        before, kept = [dict(m) for m in msgs], []

        async def summary(*a, **k):
            return "## Goal\nsummary " + "details " * 60
        with patch.object(headless, "HEAD", 1), patch.object(headless, "PREFIX", msgs[:1]), \
             patch.object(headless, "inplace_summary", summary), \
             patch.object(headless, "archive_messages", lambda sid, old: kept.extend(old)):
            self.assertTrue(asyncio.run(headless.compact_history(None, msgs, "app-c")))
        self.assertEqual(kept, before[1:1 + len(kept)])
        self.assertEqual(kept + msgs[2:], before[1:])          # nothing is lost between the archive and the tail


# ── settings files ──
class SettingsFileTests(TempCase):
    def test_bom_is_read_and_a_broken_file_is_never_replaced(self):
        from maxedcode import config
        f = self.root / "a.json"
        f.write_bytes(b'\xef\xbb\xbf{"a": 1}')
        self.assertEqual(config.load_json(f), {"a": 1})
        self.assertEqual(config.load_json(self.root / "none.json", strict=True), {})
        for broken in ('{"a": 1,}', "[1]", "", b"\xff\xfe{"):
            f.write_bytes(broken if isinstance(broken, bytes) else broken.encode())
            self.assertEqual(config.load_json(f), {})
            with self.assertRaises(ValueError) as e:
                config.load_json(f, strict=True)
            self.assertIn(str(f), str(e.exception))

    def test_window_settings_keep_what_they_cannot_read(self):
        from maxedcode import appcli, appsettings, config
        user, cfg, perms, mcp, state = (self.root / n for n in ("settings.json", "config.json", "permissions.json", "mcp.json", "state.json"))
        broken = '{"hooks": {"Stop": []},}'
        for f in (user, perms, mcp, state):
            f.write_text(broken, encoding="utf-8")
        cfg.write_text("{}", encoding="utf-8")
        with patch.object(appsettings, "USER_SETTINGS", user), patch.object(appsettings, "CONFIG_FILE", cfg), \
             patch.object(config, "STATE_FILE", state), patch.object(config, "HOME", self.root), \
             patch.object(appcli, "PERMS_FILE", perms), patch.object(appcli, "MCP_FILE", mcp):
            for change in ({"auto_update": False}, {"model": "m"}, {"temperature": 0.5}):
                with self.assertRaises(ValueError, msg=str(change)):
                    appsettings.apply(change)
            for action in ({"do": "rule-add", "kind": "allow", "rule": "read_file"}, {"do": "mcp-remove", "name": "x"},
                           {"do": "agent-limits", "timeout": "60", "out": "1000"}):
                with self.assertRaises(ValueError, msg=str(action)):
                    appcli.apply(action, str(self.root))
        for f in (user, perms, mcp, state):
            self.assertEqual(f.read_text(encoding="utf-8"), broken)


# ── the window's server ──
class ServerTests(TempCase):
    def app(self, script):
        self.fake = self.model(script)
        a = App(self.root / "app", self.fake.base)
        self.addCleanup(a.stop)
        self.work = self.root / "work"
        self.work.mkdir()
        return a

    def start(self, a, prompt, sid, effort=None):
        """A turn in the background -> its lines, filled as they come; .done when the stream is over."""
        lines, done = [], threading.Event()

        def run():
            _, _, body = a.request("POST", "/api/turn", {"session": sid, "cwd": str(self.work), "prompt": prompt,
                                                         "mode": "auto", "effort": effort}, timeout=90)
            lines.extend(json.loads(x) for x in body.decode("utf-8").splitlines() if x.strip())
            done.set()
        threading.Thread(target=run, daemon=True).start()
        return lines, done

    def users(self, a, sid):
        status, d = a.api("GET", f"/api/session?id={sid}&cwd={self.work}")
        self.assertEqual(status, 200, d)
        return [m["text"] for m in d["items"] if m["role"] == "user"]

    def test_trust_button(self):
        """A project's own hook does not run until the window's button trusts the folder; the notice says what was left out."""
        a = self.app(lambda n, last, msgs: {"text": "ok"})
        mark, own = self.root / "hook-ran.txt", self.work / ".maxedcode"
        own.mkdir()
        (self.root / "mark.py").write_text(f"open({str(mark)!r}, 'w').write('x')", encoding="utf-8")
        command = f'"{sys.executable}" "{self.root / "mark.py"}"'
        (own / "settings.json").write_text(json.dumps({"max_turns": 9, "hooks": {"SessionStart": [
            {"hooks": [{"type": "command", "command": command}]}]}}), encoding="utf-8")

        def notices(sid):
            lines, done = self.start(a, "hello", sid)
            self.assertTrue(done.wait(60))
            return [x for x in lines if x["type"] == "notice" and x["kind"] == "trust"]
        note = notices("app-trust1")
        self.assertEqual([x["keys"] for x in note], [["hooks"]])
        self.assertEqual(os.path.realpath(note[0]["folder"]), os.path.realpath(self.work))
        self.assertFalse(mark.exists())
        self.assertEqual(a.api("POST", "/api/trust", {"cwd": str(self.root / "missing")})[0], 400)
        self.assertEqual(a.api("POST", "/api/trust", {"cwd": str(self.root)})[1], {"trusted": False})    # asks for nothing
        self.assertEqual(a.api("POST", "/api/trust", {"cwd": note[0]["folder"]})[1], {"trusted": True})
        self.assertEqual(notices("app-trust2"), [])
        self.assertTrue(mark.exists())

    def test_stop_before_the_first_step(self):
        """The message stays in the chat, a waiting /btw starts no run, unread messages come back."""
        a = self.app(lambda n, last, msgs: {"text": "ok", "hold": 0 if "quick" in last else 40})
        sid = "app-stop"
        lines, done = self.start(a, "think long", sid)
        wait_for(lambda: self.fake.requests)
        self.assertTrue(a.api("POST", "/api/btw", {"session": sid, "cwd": str(self.work), "question": "side?"})[1]["queued"])
        first = a.api("POST", "/api/steer", {"session": sid, "text": "one"})[1]
        a.api("POST", "/api/steer", {"session": sid, "text": "two", "shown": "two!"})
        self.assertEqual(a.api("POST", "/api/steer", {"session": sid, "take": first["id"]})[1], {"taken": True})
        self.assertEqual(a.api("POST", "/api/steer", {"session": sid, "take": first["id"]})[1], {"taken": False})
        asked, t0 = len(self.fake.requests), time.time()
        self.assertEqual(a.api("POST", "/api/stop", {"session": sid})[1], {"stopped": True})
        self.assertTrue(done.wait(15))
        self.assertLess(time.time() - t0, 10)
        self.assertEqual(len(self.fake.requests), asked)
        self.assertEqual([(x["question"], x["stopped"]) for x in lines if x["type"] == "btw"], [("side?", True)])
        left = [x for x in lines if x["type"] == "steer_left"]
        self.assertEqual([(i["text"], i["shown"]) for i in left[0]["items"]], [("two", "two!")])
        self.assertEqual(lines[-1]["type"], "exit")
        self.assertEqual(self.users(a, sid), ["think long"])
        self.assertEqual(len(a.api("GET", f"/api/session?id={sid}&cwd={self.work}")[1]["steer"]), 1)
        self.assertEqual(a.api("POST", "/api/steer", {"session": sid, "text": "late"})[1], {"idle": True})
        a.api("POST", "/api/steer", {"session": sid, "clear": True})
        self.assertEqual(a.api("GET", f"/api/session?id={sid}&cwd={self.work}")[1]["steer"], [])

    def test_steer_splits_the_turn_times(self):
        def script(n, last, msgs):
            return {"text": "ok", "hold": 1.5 if n == 1 else 0}
        a = self.app(script)
        lines, done = self.start(a, "first", "app-times")
        wait_for(lambda: self.fake.requests)
        self.assertTrue(a.api("POST", "/api/steer", {"session": "app-times", "text": "second"})[1]["queued"])
        self.assertTrue(done.wait(30))
        self.assertEqual(self.users(a, "app-times"), ["first", "second"])
        turns = a.api("GET", f"/api/session?id=app-times&cwd={self.work}")[1]["times"]["turns"]
        self.assertEqual(sorted(turns), ["1", "2"])
        self.assertGreater(turns["1"]["ms"], turns["2"]["ms"])

    def test_rename_and_delete_while_it_runs(self):
        a = self.app(lambda n, last, msgs: {"text": "ok", "hold": 1.5 if "short" in last else 40})
        cwd = str(self.work)
        _, done = self.start(a, "short one", "app-ren")
        wait_for(lambda: self.fake.requests)
        self.assertEqual(a.api("POST", "/api/rename", {"session": "app-ren", "cwd": cwd, "title": "My  name"})[0], 200)

        def title():
            return next(s["title"] for s in a.api("GET", "/api/sessions")[1] if s["id"] == "app-ren")
        self.assertEqual(title(), "My name")
        self.assertTrue(done.wait(30))
        self.assertEqual(title(), "My name")
        _, done = self.start(a, "long one", "app-ren")
        wait_for(lambda: len(self.fake.requests) > 1)
        self.assertEqual(a.api("POST", "/api/delete", {"session": "app-ren", "cwd": cwd})[0], 400)
        self.assertEqual(a.api("POST", "/api/delete", {"session": "app-ren", "cwd": cwd, "stop": True})[0], 200)
        self.assertTrue(done.wait(10))
        self.assertEqual([s for s in a.api("GET", "/api/sessions")[1] if s["id"] == "app-ren"], [])
        self.assertEqual(a.api("POST", "/api/delete", {"session": ["x"], "stop": True})[0], 400)

    def test_cookies_of_other_local_sites(self):
        a = self.app(lambda *x: {"text": "ok"})
        for cookie in (f'prefs={{"a":1}}; {a.cookie}', f"{a.cookie}; bad cookie=\"x", f"a=b;{a.cookie};c"):
            self.assertEqual(a.request("GET", "/api/ping", auth=False, headers={"Cookie": cookie})[0], 200, cookie)
        for cookie in ("", "mxapp=", "mxapp=wrong", "x" + a.cookie, 'prefs={"a":1}'):
            self.assertEqual(a.request("GET", "/api/ping", auth=False, headers={"Cookie": cookie})[0], 401, cookie)

    def test_agent_limits_come_back(self):
        a = self.app(lambda *x: {"text": "ok"})
        cwd = str(self.work)
        d = a.api("POST", "/api/cli", {"cwd": cwd, "do": "agent-limits", "timeout": "77", "out": "1234"}, timeout=60)[1]
        self.assertEqual((d.get("agent_timeout"), d.get("agent_out")), (77, 1234), d.get("error"))
        d = a.api("POST", "/api/cli", {"cwd": cwd, "do": "rule-add", "kind": "allow", "rule": "read_file"}, timeout=60)[1]
        self.assertEqual((d.get("agent_timeout"), d.get("agent_out")), (77, 1234), d.get("error"))
        (a.home / ".maxedcode" / "settings.json").write_text("{broken", encoding="utf-8")
        d = a.api("POST", "/api/cli", {"cwd": cwd, "do": "agent-limits", "timeout": "5", "out": ""}, timeout=60)[1]
        self.assertIn("settings.json", d.get("error", ""))


class ForkTests(TempCase):
    def fork(self, turns, archive, msgs):
        from maxedcode import util
        from maxedcode.webapp import server
        src = self.root / "app-src.json"
        src.write_text(json.dumps({"id": "app-src", "title": "t", "cwd": str(self.root), "msgs": msgs, "archive": archive}), encoding="utf-8")
        with patch.object(util, "session_path", lambda sid, cwd=None: self.root / f"{sid}.json"), \
             patch.object(util, "session_file", lambda sid, cwd=None: self.root / f"{sid}.json"), \
             patch.object(util, "index_session"):
            r = server.fork("app-src", str(self.root), turns)
        return json.loads((self.root / f"{r['id']}.json").read_text(encoding="utf-8"))

    def test_the_cut_counts_compacted_turns(self):
        def turn(i):
            return [{"role": "user", "content": f"q{i}"}, {"role": "assistant", "content": f"a{i}"}]
        head = [{"role": "system", "content": "s"}]
        summary = [{"role": "user", "content": '<compact id="x">\nsum\n</compact>'}]
        archive, msgs = turn(1) + turn(2), head + summary + turn(3) + turn(4)
        d = self.fork(3, archive, msgs)
        self.assertEqual((d["archive"], d["msgs"]), (archive, head + summary + turn(3)))
        d = self.fork(1, archive, msgs)          # before the compaction: the real messages, no summary of what came later
        self.assertEqual((d["archive"], d["msgs"]), ([], head + turn(1)))
        d = self.fork(2, archive + summary + turn(3), head + summary + turn(4))
        self.assertEqual(d["msgs"], head + turn(1) + turn(2))
        d = self.fork(2, [], head + turn(1) + turn(2) + turn(3))
        self.assertEqual(d["msgs"], head + turn(1) + turn(2))


# ── the page ──
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "node is not installed")
class PageTests(unittest.TestCase):
    def js(self, code):
        r = subprocess.run([NODE, "-"], input=code.encode("utf-8"), capture_output=True, timeout=20, creationflags=NO_WINDOW)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace")[-1500:])
        return json.loads(r.stdout.decode("utf-8"))

    def test_markdown_never_hangs_and_links_stay_whole(self):
        src = (STATIC / "app.js").read_text(encoding="utf-8")
        start = src.index("  function esc(s)")
        body = src[start:src.index("  document.addEventListener('click'", start)]
        cases = ["- a\rb", "- a\u2028b", "1. x\u2029y", "- a\r\r\n- b", "see https://x.io/a/__init__.py ok",
                 "[**b**](https://x.io/__a__/*c*)", "__bold__ and **more** C:\\a\\__init__.py"]
        out = self.js("const icon=()=>'',t=k=>k,CALLOUT_ICON={},codeBlock=c=>c;\n" + body
                      + f"\nconsole.log(JSON.stringify({json.dumps(cases)}.map(md)))")
        self.assertIn("<li>a", out[0])
        self.assertEqual(out[3].count("<li>"), 2)
        self.assertIn('<a href="https://x.io/a/__init__.py" target="_blank" rel="noreferrer">https://x.io/a/__init__.py</a> ok', out[4])
        self.assertIn('href="https://x.io/__a__/*c*" target="_blank" rel="noreferrer"><strong>b</strong></a>', out[5])
        self.assertIn("<strong>bold</strong> and <strong>more</strong>", out[6])
        self.assertIn('data-path="C:\\a\\__init__.py"', out[6])

    def test_local_commands_are_no_turns(self):
        src = (STATIC / "app.js").read_text(encoding="utf-8")
        cmds = re.search(r"  var LOCAL_CMDS = .*", src)[0]
        body = src[src.index("  function isLocal("):src.index("  function setView(")]
        out = self.js(cmds + "\n" + body + """
            const items = ['hi', '/context', '/compact now', '/contextual', 'and /undo'].map(x => ({role: 'user', text: x, local: isLocal(x)}))
            console.log(JSON.stringify(statsFrom(items).turns))""")
        self.assertEqual(out, 3)


if __name__ == "__main__":
    unittest.main()
