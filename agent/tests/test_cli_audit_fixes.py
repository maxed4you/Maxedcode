"""Terminal UI and tools: stuck busy state, turns started twice, /undo of deleted folders and big steps, plan mode,
approvals, path completion, dropped-file chips. A temporary home, no network, a scripted model."""
import asyncio
import json
import os
import sys
import tempfile
import time
import unittest
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import AsyncMock, patch

from textual.pilot import WaitForScreenTimeout

_TMP = tempfile.TemporaryDirectory(prefix="mx-cli-audit-", ignore_cleanup_errors=True)
TMP = Path(_TMP.name)
for _name in ("home", "profile", "proj"):
    (TMP / _name).mkdir()
os.environ.update(AGENT_HOME=str(TMP / "home"), USERPROFILE=str(TMP / "profile"), HOME=str(TMP / "profile"),
                  MAXEDCODE_OFFLINE="1", MAXEDCODE_NO_UPDATE="1", AGENT_BASE_URL="http://127.0.0.1:9/v1",
                  AGENT_CTX="32768", AGENT_MODEL="fake")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import maxedcode.tui.app as appmod  # noqa: E402
from maxedcode import shelltool, tools  # noqa: E402
from maxedcode.knowledge import hooks, memory, skills  # noqa: E402
from maxedcode.models import launch  # noqa: E402
from maxedcode.settings import appsettings, config  # noqa: E402
from maxedcode.tools import permissions  # noqa: E402
from maxedcode.turn import headless  # noqa: E402
from maxedcode.models import servers  # noqa: E402
from maxedcode.tools import readonly, runners, undo  # noqa: E402
from maxedcode.tui.app import AgentApp, S  # noqa: E402
from maxedcode.tui.screens import Pick  # noqa: E402
from maxedcode.tui.widgets import Prompt  # noqa: E402

OLD_CWD = os.getcwd()


def setUpModule():
    os.chdir(TMP / "proj")


def tearDownModule():
    os.chdir(OLD_CWD)
    _TMP.cleanup()


def chunk(text=None, calls=None, fin=None):
    return N(usage=None, choices=[N(finish_reason=fin, delta=N(content=text, model_extra={}, tool_calls=calls))])


class Client:
    """A model whose replies are written by the test: script(n, request) yields the chunks of the n-th reply."""

    def __init__(self):
        self.reqs, self.chat = [], N(completions=N(create=self.create))

    async def script(self, n, kw):
        yield chunk("ok", fin="stop")

    async def create(self, **kw):
        self.reqs.append(kw)
        gen = self.script(len(self.reqs), kw)

        class Stream:
            def __aiter__(self):
                return gen

            async def aclose(self):
                await gen.aclose()
        return Stream()


class AppCase(unittest.TestCase):
    def drive(self, body):
        async def main():
            app = AgentApp()
            app.client = Client()
            async with app.run_test(size=(120, 40)) as pilot:
                await self.until(pilot, lambda: app.is_mounted and not app.busy)
                await pilot.pause(0.3)
                try:
                    await body(app, pilot)
                finally:
                    for w in list(app.workers):
                        w.cancel()
                    with suppress(WaitForScreenTimeout):     # only tidying up: a slow PC is no failure of the test
                        await pilot.pause(0.1)      # messages still on their way must not meet a closed screen
        S.update(mode="act", auto=True, last_mode=None)
        with patch.object(appmod, "to_clip", lambda t: None):
            asyncio.run(main())

    @staticmethod
    async def until(pilot, ready, limit=10.0):
        for _ in range(int(limit / 0.05)):
            with suppress(Exception):
                if ready():
                    return
            await pilot.pause(0.05)
        raise AssertionError("timed out")

    @staticmethod
    async def send(app, pilot, text):
        p = app.query_one(Prompt)
        p.text = text
        p.move_cursor(p.document.end)
        p.post_message(Prompt.Submitted())
        await pilot.pause(0.1)


class BusyTests(AppCase):
    def test_model_switch_clears_busy_and_is_refused_during_a_turn(self):
        async def body(app, pilot):
            app.msgs += [{"role": "user", "content": "x"}, {"role": "assistant", "content": "y"}] * 4

            async def compact(keep=None, auto=False, fallback=False):
                app.set_busy("Compacting context…")
            with patch.object(app, "compact", compact):
                await app.command("/model other")
            self.assertIsNone(app.busy)
            self.assertEqual(S["model"], "other")
            app.set_busy("Thinking…")
            await app.command("/model third")
            self.assertEqual(S["model"], "other")
            app.set_busy(None)
        old = S["model"]
        try:
            self.drive(body)
        finally:
            S["model"] = old

    def test_esc_right_after_enter_returns_the_message(self):
        async def body(app, pilot):
            async def slow():
                await asyncio.sleep(30)
            with patch.object(app, "follow_loaded_model", slow):
                await self.send(app, pilot, "hello there")
                await self.until(pilot, lambda: app.busy)
                app.action_cancel()
                await self.until(pilot, lambda: not app.busy)
            self.assertEqual(app.query_one(Prompt).text, "hello there")
        self.drive(body)

    def test_commands_that_start_a_turn_wait_for_the_running_one(self):
        async def body(app, pilot):
            app.set_busy("Thinking…")
            with patch.object(app, "turn", AsyncMock()) as turn, \
                    patch.object(app, "open_session_safely", AsyncMock()) as opened, \
                    patch.object(skills, "skill", return_value=({"name": "s"}, "body")), \
                    patch.object(skills, "command_text", return_value=({"model": "zzz"}, "body")):
                for text in ("/skill s", "/mycmd now", "/resume 20260101-000000"):
                    await app.command(text)
                turn.assert_not_called()
                opened.assert_not_called()
                self.assertNotEqual(S["model"], "zzz")
                self.assertIn("/mycmd now", app.query_one(Prompt).text)
                app.set_busy(None)
                await app.command("/skill s")
                turn.assert_awaited_once()
        self.drive(body)

    def test_message_typed_while_the_stop_hook_runs_is_answered(self):
        async def body(app, pilot):
            gate, real = asyncio.Event(), hooks.run

            async def run(event, payload):
                if event == "Stop" and not gate.is_set():
                    await gate.wait()
                return await real(event, payload)
            with patch.object(hooks, "run", run):
                await self.send(app, pilot, "first")
                await self.until(pilot, lambda: len(app.client.reqs) == 1 and app.msgs[-1]["role"] == "assistant")
                await self.send(app, pilot, "second")
                self.assertTrue(app.busy)
                gate.set()
                await self.until(pilot, lambda: len(app.client.reqs) == 2 and not app.busy)
            self.assertIn("second", str(app.client.reqs[1]["messages"][-1]["content"]))
            self.assertFalse(app.steer_queue or app.queue)
        self.drive(body)

    def test_esc_in_a_list_does_not_stop_the_agent(self):
        async def body(app, pilot):
            for interrupts, stopped in ((False, 0), (True, 1)):
                app.set_busy("Thinking…")
                with patch.object(app, "action_cancel") as cancel:
                    app.push_screen(Pick("Open tabs", ["a"], False, interrupts=interrupts))
                    await self.until(pilot, lambda: isinstance(app.screen, Pick) and app.screen.query_one("#plist").has_focus)
                    app.screen.action_cancel()
                    await self.until(pilot, lambda: not isinstance(app.screen, Pick))
                    self.assertEqual(cancel.call_count, stopped)
                app.set_busy(None)
        self.drive(body)


class InputTests(AppCase):
    def test_tab_keeps_the_folder(self):
        src = TMP / "proj" / "src"
        src.mkdir(exist_ok=True)
        (src / "main.py").write_text("x")

        async def body(app, pilot):
            p = app.query_one(Prompt)
            for typed, want in (("look at src/ma", "look at src/main.py"), ('look at "src/ma', 'look at "src/main.py'),
                                ("sr", "src" + os.sep)):
                p.text = typed
                p.move_cursor(p.document.end)
                self.assertTrue(p.complete_path())
                self.assertEqual(p.text, want)
                self.assertEqual(p.cursor_location, (0, len(want)))
                self.assertTrue(p.complete_path() or want.endswith(os.sep))    # a second Tab stays in the input
        self.drive(body)

    def test_dropped_file_short_name_and_full_path(self):
        shot = TMP / "proj" / "my shot.png"
        shot.write_bytes(b"x")

        async def body(app, pilot):
            p = app.query_one(Prompt)
            p.insert_dropped([shot])
            self.assertEqual(p.text.strip(), f'"{shot}"')       # the full path unless asked otherwise
            p.text = ""
            await app.command("/paths on")
            p.insert_dropped([shot])
            self.assertEqual(p.text.strip(), "📎1 my shot.png")
            app.save_session(index=False)
            self.assertIn(str(shot), json.loads(app.sess_path.read_text(encoding="utf-8"))["draft"]
                          if app.sess_path else app.resolve_drops(p.text))
            p.text = ""
            await app.command("/paths off")
            self.assertIs(json.loads(appsettings.USER_SETTINGS.read_text(encoding="utf-8"))["short_paths"], False)
            p.insert_dropped([shot])
            self.assertEqual(p.text.strip(), f'"{shot}"')
            await app.command("/paths on")
            self.assertTrue(app.short_paths())
            await app.command("/paths sideways")
            self.assertTrue(app.short_paths())
        self.assertTrue(str(appsettings.USER_SETTINGS).startswith(str(TMP)), appsettings.USER_SETTINGS)
        try:
            self.drive(body)
        finally:
            appmod.SETTINGS.pop("short_paths", None)

    def test_saved_session_has_paths_not_chips(self):
        async def body(app, pilot):
            with patch.dict(appmod.SETTINGS, {"short_paths": True}):
                chip = app.register_drop(str(TMP / "proj" / "a.png"))
            self.assertIn("📎", chip)
            app._session_queue = [(app.sid, "see " + chip)]
            app.query_one(Prompt).text = "draft " + chip
            app.save_session(index=False)
            saved = json.loads((app.sess_path or appmod.session_path(app.sid)).read_text(encoding="utf-8"))
            for text in (saved["draft"], *saved["queued"]):
                self.assertIn("a.png\"", text)
                self.assertNotIn("📎", text)
            app._session_queue = []
        self.drive(body)

    def test_second_message_queued_for_a_tab_is_not_also_returned(self):
        async def body(app, pilot):
            sid = app.sid
            app.msgs.append({"role": "user", "content": "x"})
            app._session_queue = [(sid, "second")]
            app.save_session(index=False)
            await app.load(sid)
            self.assertNotIn("second", app.query_one(Prompt).text)
            app._session_queue = []
            # as another process left it: on a slow PC this one has saved the chat again meanwhile, with nothing queued
            path = appmod.session_path(sid)
            data = json.loads(path.read_text(encoding="utf-8"))
            path.write_text(json.dumps({**data, "queued": ["second"]}), encoding="utf-8")
            await app.load(sid)               # nothing waits any more: the file's copy comes back to the input
            self.assertIn("second", app.query_one(Prompt).text)
        self.drive(body)

    def test_history_keeps_the_reference_not_the_file(self):
        (TMP / "proj" / "note.txt").write_text("SECRET-BODY", encoding="utf-8")

        async def body(app, pilot):
            await self.send(app, pilot, "read @note.txt")
            await self.until(pilot, lambda: len(app.client.reqs) == 1 and not app.busy)
            self.assertIn("SECRET-BODY", str(app.client.reqs[0]["messages"]))
            self.assertEqual(app.hist[-1], "read @note.txt")
        self.drive(body)


class CardTests(unittest.TestCase):
    def test_failed_results(self):
        for text in ("Error: exit code 3", "Tool error: x", "[Arguments normalized: path added]\nError: no file",
                     "The user rejected the action.", "Interrupted by the user."):
            self.assertTrue(appmod.failed(text), text)
        for text in ("ok", "", None, "[Arguments normalized: path added]\ndone", "No errors: Error count 0"):
            self.assertFalse(appmod.failed(text), text)

    def test_reopened_session_shows_the_failure(self):
        cards = []

        class FakeCard:
            def __init__(self, name, args):
                cards.append(self)

            def finish(self, ok, out):
                self.ok = ok
        call = {"id": "c1", "function": {"name": "powershell", "arguments": '{"command": "x"}'}}
        shown = [{"role": "assistant", "content": "", "tool_calls": [call]},
                 {"role": "tool", "tool_call_id": "c1", "content": "Error: exit code 3"}]
        with patch.object(appmod, "Card", FakeCard):
            AgentApp._transcript(N(), shown)
        self.assertEqual([c.ok for c in cards], [False])


class ApprovalTests(AppCase):
    def ask(self, name, args, hook=None, pick="Yes, always (this exact call)", mode="act", auto=False):
        """Run one tool call; -> how many approval dialogs it opened."""
        asked, self.results = [], []

        async def body(app, pilot):
            S.update(mode=mode, auto=auto)

            async def answer(screen, *a, **kw):
                asked.append(list(screen.opts))
                return pick
            hooked = {"event": "", "decision": hook, "input": None, "context": "", "message": "", "stop": False}
            with patch.object(app, "push_screen", answer), patch.object(app, "exec_tool", AsyncMock(return_value="done")), \
                    patch.object(hooks, "run", AsyncMock(return_value=hooked)):
                for i, a in enumerate(args):
                    self.results.append(await app.run_call({"id": f"c{i}", "name": name, "args": json.dumps(a)}))
        with suppress(OSError):
            permissions.PERMS_FILE.unlink()
        self.assertTrue(str(permissions.PERMS_FILE).startswith(str(TMP)))
        self.drive(body)
        return asked

    def test_always_covers_only_the_same_arguments(self):
        a, b = {"to": "ann", "text": "hi"}, {"to": "bob", "text": "bye"}
        self.assertEqual(len(self.ask("mcp__mail__send", [a, a, b])), 2)
        clicks = [{"action": "click", "ref": n, "irreversible": False} for n in (1, 1, 2)]
        from maxedcode import chrome
        with patch.object(config, "BROWSER_TOOL", True), patch.object(chrome, "DIR", TMP / "no-browser"):       # never the user's own
            self.assertEqual(len(self.ask("browser", clicks)), 2, self.results)
            pay = self.ask("browser", [{"action": "click", "ref": 1, "irreversible": True}] * 2)
            self.assertEqual(pay, [["Yes", "No"]] * 2, self.results)          # pays: asked every time, and no "always" is offered

    def test_old_empty_mcp_rule_allows_nothing(self):
        self.assertFalse(permissions.match("mcp__mail__send(^$)", "mcp__mail__send", ""))
        self.assertTrue(permissions.match("mcp__mail__send", "mcp__mail__send", ""))

    def test_hook_ask_is_asked_in_auto_mode(self):
        asked = self.ask("read_file", [{"path": "a"}], hook="ask", pick="No", auto=True)
        self.assertEqual(asked, [["Yes", "No"]])
        self.assertEqual(self.ask("read_file", [{"path": "a"}], auto=True), [])

    def test_plan_mode_asks_only_for_what_is_not_clearly_reading(self):
        shell = shelltool.NAME
        self.assertEqual(self.ask(shell, [{"command": "git status"}, {"command": "git log | head -5"}], mode="plan"), [])
        self.assertEqual(len(self.ask(shell, [{"command": "python build.py"}], mode="plan", pick="No")), 1)
        self.assertEqual(len(self.ask("py_run", [{"code": "import subprocess"}], mode="plan", pick="No")), 1)
        self.assertEqual(self.ask("py_run", [{"code": "print(1 + 1)"}], mode="plan"), [])

    def test_manual_mode_does_not_ask_for_glob(self):
        self.assertEqual(self.ask("glob", [{"pattern": "*.py"}]), [])


class HookTests(unittest.TestCase):
    def test_strictest_hook_wins(self):
        def cmd(decision):
            f = TMP / f"{decision}.py"
            f.write_text(f"print('{{\"permissionDecision\": \"{decision}\"}}')")
            return {"type": "command", "command": f'"{sys.executable}" "{f}"'}
        for order, want in ((("ask", "allow"), "ask"), (("allow", "ask"), "ask"), (("allow",), "allow")):
            with patch.dict(hooks.SETTINGS, {"hooks": {"PreToolUse": [{"hooks": [cmd(x) for x in order]}]}}):
                r = asyncio.run(hooks.run("PreToolUse", {"tool_name": "grep"}))
            self.assertEqual(r["decision"], want)

    def test_headless_does_not_run_what_a_hook_wants_asked(self):
        asked = {"event": "", "decision": "ask", "input": None, "context": "", "message": "", "stop": False}
        (TMP / "proj" / "h.txt").write_text("body")
        with patch.object(hooks, "run", AsyncMock(return_value=asked)), patch.object(headless, "YES", False), \
                patch.object(headless, "APPROVE_MODE", ""):
            out = asyncio.run(headless.exec_tool("read_file", {"path": str(TMP / "proj" / "h.txt")}))
        self.assertTrue(out.startswith("Error: NOT run"), out)


class WindowApprovalTests(unittest.TestCase):
    """The window's side of Plan mode and of "Always (this exact call)" (headless.exec_tool)."""

    def asked(self, name, args, mode="plan"):
        """The calls the window was asked about; the answer is no, so nothing runs."""
        from maxedcode.turn import headless
        got = []

        async def ask(tool, a, why):
            got.append(tool)
            return False
        with patch.object(headless, "WINDOW_MODE", "plan" if mode == "plan" else "act"), \
                patch.object(headless, "APPROVE_MODE", "" if mode == "plan" else mode), \
                patch.object(headless, "APPROVAL_DIR", str(TMP)), patch.object(headless, "ask_window", ask), \
                patch.object(headless, "validate_tool_arguments", return_value=""):
            out = asyncio.run(headless.exec_tool(name, args))
        return got, str(out)

    def test_plan_mode_asks_about_a_command_it_cannot_read(self):
        got, out = self.asked(shelltool.NAME, {"command": "python build.py"})
        self.assertEqual(got, [shelltool.NAME])
        self.assertIn("rejected", out)
        self.assertEqual(self.asked("py_run", {"code": "exec(open('build.py').read())"})[0], ["py_run"])
        self.assertEqual(self.asked("mcp__db__run", {"sql": "x"})[0], ["mcp__db__run"])

    def test_plan_mode_does_not_ask_for_reading_and_refuses_writing(self):
        got, out = self.asked("py_run", {"code": "print(1 + 1)"})
        self.assertEqual(got, [])
        self.assertIn("2", out)
        got, out = self.asked("write_file", {"path": str(TMP / "no.txt"), "content": "x"})
        self.assertEqual(got, [])
        self.assertIn("read-only", out)

    def test_always_for_a_click_allows_only_that_click(self):
        from maxedcode.tools import permissions
        from maxedcode.turn import headless
        from maxedcode import chrome
        click = {"action": "click", "ref": 5}
        rules = []
        with patch.object(permissions, "add", side_effect=lambda kind, rule: rules.append(rule)), \
                patch.object(headless, "APPROVAL_DIR", str(TMP)), patch.object(headless, "out", lambda x: self.answer(headless, x)), \
                patch.object(chrome, "DIR", TMP / "no-browser"):
            self.assertTrue(asyncio.run(headless.ask_window("browser", click, "clicks")))
        self.assertEqual(len(rules), 1)
        self.assertIn("ref", rules[0])

    @staticmethod
    def answer(headless, event):
        if event["type"] == "approval":
            (Path(headless.APPROVAL_DIR) / (event["id"] + ".json")).write_text('{"decision": "always"}', encoding="utf-8")


class ReadOnlyTests(unittest.TestCase):
    READS = ["Get-ChildItem | Select-Object Name", "ls src; cat a.txt", "(Get-Content a.py).Count", "git status; git diff --stat",
             "ls -r *.py | Where-Object { $_.Length -gt 1kb } | Select-Object Name, @{N='KB';E={$_.Length/1kb}}",
             "$x = Get-Content a.py; $x[1..5]", "git -C repo log --oneline -5", "git branch -a", "python --version",
             "foreach ($f in Get-ChildItem) { \"$($f.Name): $((Get-Content $f).Count)\" }", "cd src && ls",
             "rg -n \"def foo\" src | head -5", "if (Test-Path x) { 'yes' } else { 'no' }", "[IO.File]::ReadAllText('x')"]
    WRITES = ["mkdir a", "Rename-Item a b", "mv a b", "cp a b", "move a b", "copy a b", "ni x", "sc x y", "git add .",
              "git restore .", "git switch x", "git rebase m", "git -C . commit -m x", "npm ci", "iwr http://x -OutFile y",
              "ls | Tee-Object f", "[IO.File]::WriteAllText('a','b')", "Expand-Archive a", "Stop-Process -Id 1",
              "git log --output=f"]
    UNCLEAR = ["test-deploy.bat prod", "python x.py", "ls | % Delete", "& 'x.exe'", ".\\x.ps1", "git branch new", "git tag v1",
               "(Get-Item x).Delete()", "$f.IsReadOnly = $true", "\"$(calc)\"", "catalog.exe --reset", "Get-Content a | foo"]

    def test_powershell(self):
        for cmd in self.READS:
            self.assertTrue(readonly.ps_reads(cmd), cmd)
            self.assertFalse(tools.WRITE_PS_WIN.search(cmd), cmd)
        for cmd in self.WRITES:
            self.assertTrue(tools.WRITE_PS_WIN.search(cmd), cmd)
        for cmd in self.WRITES + self.UNCLEAR:
            self.assertFalse(readonly.ps_reads(cmd), cmd)
        for cmd in ("git log --grep merge", "ls C:\\sc\\mv", "git stash list", "python copy.py", "git show HEAD:add.py"):
            self.assertFalse(tools.WRITE_PS_WIN.search(cmd), cmd)

    def test_long_option_lists_are_checked_at_once(self):
        for cmd in ("git " + "--a " * 300 + "x", "git " + "-c --a " * 300 + "x", '"$(' + "(" * 3000, "a" * 50000):
            started = time.perf_counter()
            readonly.ps_reads(cmd)
            tools.WRITE_PS_WIN.search(cmd)
            permissions.dangerous(shelltool.NAME, cmd)
            self.assertLess(time.perf_counter() - started, 2, cmd[:20])

    def test_bash(self):
        for cmd in ("ls -la | head -5", "grep -rn x . 2>/dev/null | wc -l", "sed -n '1,20p' f", "cd a && git log --oneline",
                    "find . -name '*.py' | xargs grep -l foo", "python3 --version", "cat a; echo \"$HOME\""):
            self.assertTrue(readonly.sh_reads(cmd), cmd)
        for cmd in ("python x.py", "ls > f", "sort -o f f", "echo $(x)", "FOO=1 x", "uniq a b", "sed -n '1w f' a",
                    "find . | xargs rm", "./x.sh", "git branch new", "cat a & x", "git log --output=f"):
            self.assertFalse(readonly.sh_reads(cmd), cmd)

    @unittest.skipIf(shelltool.POSIX, "PowerShell list")
    def test_program_names_that_start_like_a_reader(self):
        for cmd in ("test-deploy.bat prod", "testall.cmd", "catalog.exe --reset", "git log --output=file"):
            self.assertFalse(tools.ps_readonly(cmd), cmd)
        for cmd in ("cat a.txt", "git log", "ls", "git remote -v"):
            self.assertTrue(tools.ps_readonly(cmd), cmd)


class UndoTests(unittest.TestCase):
    def setUp(self):
        undo.set_sid(f"s-{self.id()}")
        undo.set_turn("t1")
        self.addCleanup(undo.set_turn, None)
        self.addCleanup(undo.set_sid, None)
        self.dir = Path(tempfile.mkdtemp(dir=TMP))

    def test_deleted_folder_comes_back(self):
        f = self.dir / "sub" / "a.txt"
        f.parent.mkdir()
        f.write_text("old")
        undo.snap(str(f), b"old")
        f.unlink()
        f.parent.rmdir()
        self.assertEqual(undo.undo_step(), [str(f)])
        self.assertEqual(f.read_text(), "old")

    def test_big_step_is_restored_whole(self):
        undo.set_turn("t0")
        for i in range(10):
            undo.snap(str(self.dir / f"z{i}"), b"z")
        undo.set_turn("t1")
        for i in range(undo.MAX + 20):
            undo.snap(str(self.dir / f"f{i}"), str(i).encode())
        self.assertEqual(len(undo.undo_step()), undo.MAX + 20)
        self.assertEqual((self.dir / "f0").read_text(), "0")
        undo.set_turn("t2")
        undo.snap(str(self.dir / "one"), b"1")
        self.assertLessEqual(len(undo._records()), undo.MAX)

    def test_locked_file_can_be_undone_again(self):
        f = self.dir / "a.txt"
        undo.snap(str(f), b"old")
        with patch.object(undo, "_restore", side_effect=PermissionError):
            self.assertEqual(undo.undo_step(), [])
        self.assertEqual(undo.undo_step(), [str(f)])
        self.assertEqual(undo.undo_step(), [])
        undo.snap(str(f), b"old")
        with patch.object(undo, "_restore", side_effect=PermissionError):
            undo.undo_step()
            undo.undo_step()
        self.assertEqual(undo._records(), [])      # gives up: older steps must stay reachable


class SmallTests(unittest.TestCase):
    def test_note_after_a_file_without_a_final_newline(self):
        d = Path(tempfile.mkdtemp(dir=TMP))
        (d / "MEMORY.md").write_text("last rule", encoding="utf-8")
        f, line = memory.note("use tabs", cwd=d)
        self.assertEqual((d / "MEMORY.md").read_text(encoding="utf-8").splitlines(), ["last rule", line])

    def test_py_run_prints_unicode(self):
        out = asyncio.run(runners.run_py("print('Привет ✓')"))
        self.assertIn("Привет ✓", out)

    def test_a_server_that_is_off_is_said_at_start_with_a_way_to_start_it(self):
        basalt = {"kind": "auto:basalt", "label": "Basalt", "base": "http://127.0.0.1:8080/v1", "installed": True,
                  "running": False, "ways": [{"id": "builtin", "type": "builtin"}], "models": []}
        llama = {**basalt, "kind": "llamacpp", "label": "llama.cpp", "installed": False, "ways": []}
        catalog = {"servers": [llama, basalt],
                   "recent": [{"kind": "auto:basalt", "label": "Basalt", "way": "builtin", "model": "mistral-nano",
                               "ctx": 32768, "name": ""}]}

        async def body(app, pilot):
            await AppCase.until(pilot, lambda: isinstance(app.screen, Pick))
            pick = app.screen
            self.assertEqual(pick.title_, "Basalt is not running")
            self.assertEqual(pick.opts[0], "Start Basalt again: mistral-nano · context 32K")
            self.assertTrue(any("connection.json" in o for o in pick.opts))
            pick.dismiss(pick.opts[0])
            await AppCase.until(pilot, lambda: start.await_count == 1)
            self.assertEqual(start.await_args.args, (basalt, "builtin", "mistral-nano", 32768, "mistral-nano"))
        start = AsyncMock(return_value=True)
        with patch.object(appmod, "is_local", lambda url: True), \
                patch.object(servers, "offline", lambda: False), \
                patch.object(config, "resolve_server", lambda: {"online": False}), \
                patch.object(config, "BASE_URL", "http://127.0.0.1:8080/v1"), patch.object(config, "SERVER_KIND", "koboldcpp"), \
                patch.object(launch, "follow_target", lambda base: None), \
                patch.object(launch, "load_state", lambda: {"searched": True}), \
                patch.object(launch, "catalog", lambda: catalog), patch.object(AgentApp, "local_start", start):
            AppCase().drive(body)

    def test_local_asks_before_it_closes_a_model_that_runs(self):
        base = "http://127.0.0.1:8080/v1"
        basalt = {"kind": "auto:basalt", "label": "Basalt", "base": base, "installed": True, "running": True, "engine": {"command": "{port}"},
                  "loaded": {"model": "glimmer", "ctx": 262144}, "ways": [{"id": "builtin", "type": "builtin"}], "models": []}
        answers = []

        async def body(app, pilot):
            for wanted in (0, 1, 2):
                task = asyncio.ensure_future(asyncio.to_thread(
                    lambda: asyncio.run_coroutine_threadsafe(self.asked(app, basalt), loop).result()))
                await AppCase.until(pilot, lambda: isinstance(app.screen, Pick))
                self.assertIn("Basalt · glimmer · 256K · started by hand", app.screen.body)
                app.screen.dismiss(app.screen.opts[wanted])
                await AppCase.until(pilot, task.done)
                answers.append(task.result())
        loop = None

        async def with_loop(app, pilot):
            nonlocal loop
            loop = asyncio.get_running_loop()
            await body(app, pilot)
        with patch.object(launch, "catalog", lambda: {"servers": [basalt], "ours": None}):
            AppCase().drive(with_loop)
        self.assertEqual(answers, [[{"kind": "auto:basalt", "base": base}], [], None])

    @staticmethod
    async def asked(app, program):
        return await app.run_worker(app.local_close(program, "builtin", "qwen")).wait()

    def test_a_message_sent_while_the_server_is_off_stays_in_the_input(self):
        async def body(app, pilot):
            await AppCase.send(app, pilot, "fix the test")
            await AppCase.until(pilot, lambda: down.await_count == 1)
            self.assertEqual(app.query_one(Prompt).text, "fix the test")
            self.assertEqual(down.await_args.kwargs, {"sending": True})
            self.assertFalse(any("fix the test" in str(m.get("content")) for m in app.msgs))   # nothing was sent
        down = AsyncMock()
        with patch.object(appmod, "local_server_down", lambda: True), patch.object(AgentApp, "server_down", down):
            AppCase().drive(body)

    def test_the_program_of_the_settings_is_found_by_its_kind_first(self):
        basalt = {"kind": "auto:basalt", "base": "http://127.0.0.1:8080/v1", "installed": True, "ways": [1]}
        llama = {"kind": "llamacpp", "base": "http://127.0.0.1:8080/v1", "installed": False, "ways": []}
        self.assertIs(appmod.server_program([llama, basalt], "http://127.0.0.1:8080/v1", "basalt"), basalt)
        self.assertIs(appmod.server_program([llama, basalt], "http://localhost:8080/v1", ""), basalt)
        self.assertIsNone(appmod.server_program([llama], "http://127.0.0.1:8080/v1", ""))

    def test_another_server_is_not_followed_offline(self):
        with patch.object(launch, "follow_target") as follow:
            AppCase().drive(AsyncMock())
        follow.assert_not_called()


if __name__ == "__main__":
    unittest.main()
