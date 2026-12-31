"""The other coding agents open on this computer (tools/peers.py): who is open, a message with its answer, waiting."""
import asyncio
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

_HOME = tempfile.TemporaryDirectory()
os.environ.setdefault("AGENT_HOME", _HOME.name)

from maxedcode.settings import config, sections  # noqa: E402
from maxedcode.tools import peers, permissions  # noqa: E402
from maxedcode.tui import app  # noqa: E402
from maxedcode.turn import headless, subagent  # noqa: E402


class Fake:
    """A program with one conversation. `states`: one per look, the last one stays."""
    key, label = "claude", "Claude Code"

    def __init__(self, *states, talk=(), reply=None):
        self.states, self.said, self.reply, self.sent = list(states), list(talk), reply, []

    def list(self):
        state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        return [{"id": "11112222abcdef", "name": "Fix the parser", "cwd": "C:\\work", "state": state}] if state else []

    def talk(self, c):
        return list(self.said)

    def send(self, c, text):
        self.sent.append(text)
        self.said.append(("user", f"<cross-session-message>{text}</cross-session-message>"))
        self.said += [("agent", x) for x in self.reply or []]


def act(fake, **a):
    async def soon(_):
        return None
    with patch.dict(peers.PROGRAMS, {"claude": fake}, clear=True), patch.object(peers.asyncio, "sleep", soon):
        return asyncio.run(peers.act(a))


class Conversation(unittest.TestCase):
    def test_list_says_who_is_busy(self):
        self.assertIn("claude:abcdef | busy | Fix the parser | C:\\work", act(Fake(peers.BUSY), do="list"))
        self.assertIn("No other coding agent", act(Fake(None), do="list"))

    def test_wait_returns_when_it_is_done_with_its_last_words(self):
        fake = Fake(peers.BUSY, peers.BUSY, peers.BUSY, peers.IDLE, talk=[("agent", "working"), ("agent", "All done")])
        out = act(fake, do="wait", agent="claude:abcdef")
        self.assertIn("is free", out)
        self.assertIn("All done", out)
        self.assertNotIn("working", out)

    def test_a_moment_between_two_turns_is_not_the_end(self):
        fake = Fake(peers.BUSY, peers.IDLE, peers.BUSY, peers.BUSY, peers.IDLE)
        act(fake, do="wait", agent="parser")
        self.assertEqual(len(fake.states), 1)

    def test_wait_tells_a_question_and_a_closed_window_from_the_end(self):
        self.assertIn("not finished", act(Fake(peers.ASKS), do="wait", agent="claude"))
        self.assertIn("was closed", act(Fake(peers.BUSY, None), do="wait", agent="claude"))
        self.assertIn("still works", act(Fake(peers.BUSY), do="wait", agent="claude", wait=0))

    def test_send_returns_all_that_was_said_after_the_message(self):
        fake = Fake(peers.IDLE, talk=[("agent", "old words")], reply=["68", "DONE"])
        out = act(fake, do="send", agent="Fix the parser", message="17*4?")
        self.assertIn("68\n\nDONE", out)
        self.assertNotIn("old words", out)
        self.assertIn("17*4?", fake.sent[0])
        self.assertRegex(fake.sent[0], r"^\[maxedcode [0-9a-f]{6}\] A message from maxedcode, another coding agent")

    def test_send_does_not_claim_an_answer_that_is_not_there(self):
        self.assertIn("read the message and is busy", act(Fake(peers.BUSY), do="send", agent="claude", message="x", wait=0))
        fake = Fake(peers.BUSY)
        fake.send = lambda c, text: None
        self.assertIn("not read yet", act(fake, do="send", agent="claude", message="x", wait=0))
        fake.send = lambda c, text: "no such session"
        self.assertIn("did not reach claude:abcdef: no such session", act(fake, do="send", agent="claude", message="x"))

    def test_the_computer_goes_off_only_when_the_agent_is_done(self):
        for state, off in ((peers.IDLE, True), (None, True), (peers.ASKS, False), (peers.BUSY, False)):
            states = [peers.BUSY, state]
            with patch.object(peers, "run", return_value=(0, "", "")) as run:
                out = act(Fake(*states), do="wait", agent="claude", then="shutdown", **({"wait": 0} if state == peers.BUSY else {}))
            self.assertEqual(run.called, off, out)
            self.assertIn("turns off in 60" if off else "NOT turned off", out)

    def test_what_cannot_be_sent(self):
        self.assertIn("needs a message", act(Fake(peers.IDLE), do="send", agent="claude"))
        self.assertIn("Write it to a file", act(Fake(peers.IDLE), do="send", agent="claude", message="x" * 9000))
        self.assertIn("Open now:\nclaude:abcdef", act(Fake(peers.IDLE), do="send", agent="nobody", message="x"))
        with patch.dict(config.SETTINGS, {"other_agents": False}):
            self.assertIn("switched off", act(Fake(peers.IDLE), do="list"))


class Programs(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def db(self, name, *sql):
        with closing(sqlite3.connect(self.dir / name)) as c:
            for s in sql:
                c.execute(*s) if isinstance(s, tuple) else c.execute(s)
            c.commit()

    @unittest.skipUnless(os.name == "nt", "npm's .cmd launchers")
    def test_npm_launchers_are_not_run_through_cmd(self):
        (self.dir / "bin").mkdir()
        (self.dir / "bin" / "tool.exe").write_bytes(b"")
        (self.dir / "tool.cmd").write_text('@"%dp0%\\bin\\tool.exe"   %*', encoding="utf-8")
        with patch.object(peers.shutil, "which", return_value=str(self.dir / "tool.cmd")):
            self.assertEqual(peers.program("tool"), [str(self.dir / "bin" / "tool.exe")])

    def test_claude(self):
        found = [{"pid": 1, "sessionId": "s1", "name": "A", "cwd": "C", "status": "idle"},
                 {"pid": 2, "sessionId": "s2", "name": "B", "cwd": "C", "status": "waiting"},
                 {"sessionId": "s3", "name": "a job of last week", "cwd": "C", "state": "blocked"}]
        with patch.object(peers, "program", return_value=["claude"]), \
             patch.object(peers, "run", return_value=(0, json.dumps(found), "")):
            self.assertEqual([(x["id"], x["state"]) for x in peers.Claude().list()], [("s1", peers.IDLE), ("s2", peers.ASKS)])
        log = self.dir / "projects" / "p" / "s1.jsonl"
        log.parent.mkdir(parents=True)
        log.write_text("\n".join(json.dumps(x) for x in (
            {"type": "queue-operation", "content": "[maxedcode aaaaaa] hi"},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "its own work"}]}},
            {"type": "user", "message": {"content": "[maxedcode aaaaaa] hi"}},
            {"type": "assistant", "isSidechain": True, "message": {"content": [{"type": "text", "text": "a helper"}]}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "hello"}]}})), encoding="utf-8")
        with patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.dir)}):
            self.assertEqual(peers.answer(peers.Claude().talk({"id": "s1"}), "[maxedcode aaaaaa]"), "hello")

    def test_codex(self):
        file = self.dir / "r.jsonl"
        file.write_text("", encoding="utf-8")
        self.db("state_5.sqlite", "create table threads (id, title, cwd, rollout_path, archived, source, updated_at)",
                ("insert into threads values ('t1', 'Task', 'C:\\w', ?, 0, 'vscode', 2)", (str(file),)),
                ("insert into threads values ('t2', 'Closed', 'C:\\w', ?, 0, 'vscode', 1)", (str(self.dir / "none.jsonl"),)))
        self.db("thread_history_1.sqlite", "create table thread_turns (thread_id, status, rollout_ordinal)",
                "insert into thread_turns values ('t1', 'completed', 1), ('t1', 'inProgress', 2)",
                "create table thread_items (thread_id, item_type, item_json, rollout_ordinal)",
                ("insert into thread_items values ('t1', 'userMessage', ?, 1)",
                 (json.dumps({"content": [{"type": "text", "text": "[maxedcode bbbbbb] hi"}]}),)),
                "insert into thread_items values ('t1', 'agentMessage', '{\"text\": \"hello\"}', 2)")
        self.db("queue_1.sqlite", "create table queued_items (thread_id)")
        with patch.dict(os.environ, {"CODEX_HOME": str(self.dir)}), patch.object(peers, "holders", return_value=[7]):
            found = peers.Codex().list()
            self.assertEqual([(x["id"], x["state"]) for x in found], [("t1", peers.BUSY)])
            self.assertEqual(peers.answer(peers.Codex().talk(found[0]), "[maxedcode bbbbbb]"), "hello")

    def test_antigravity_on_its_own_takes_no_messages(self):
        self.db("conversation_summaries.db", "create table conversation_summaries (conversation_id, title, status, "
                "not_fully_idle, workspace_uris, last_modified_time)",
                "insert into conversation_summaries values ('a1', 'T', 'CASCADE_RUN_STATUS_IDLE', 1, '[\"file:///C:/w\"]', 1)")
        for shared, closed in ((7, False), (8, True)):
            with patch.object(peers.Antigravity, "home", return_value=self.dir), patch.object(peers, "holders", return_value=[7]), \
                 patch.object(peers.Antigravity, "server", return_value=shared):
                found = peers.Antigravity().list()
            self.assertEqual((found[0]["state"], found[0]["cwd"], bool(found[0]["closed"])), (peers.BUSY, "C:/w", closed))

    def test_a_program_that_changed_its_files_does_not_break_the_list(self):
        self.db("state_9.sqlite", "create table other (x)")
        with patch.dict(os.environ, {"CODEX_HOME": str(self.dir)}):
            self.assertEqual(peers.conversations("codex"), [])


class Rights(unittest.TestCase):
    SEND, WAIT = {"do": "send", "agent": "claude", "message": "x"}, {"do": "wait", "agent": "claude"}

    def test_looking_never_asks_and_sending_does(self):
        with patch.object(headless, "APPROVE_MODE", "manual"):
            self.assertIsNone(headless.approval_reason("agent_chat", self.WAIT, None))
            self.assertIn("another agent", headless.approval_reason("agent_chat", self.SEND, None))
        self.assertIsNone(headless.plan_reason("agent_chat", self.WAIT, None))
        self.assertTrue(headless.plan_reason("agent_chat", self.SEND, None))
        screen = SimpleNamespace(plan_refuse=lambda name, a: None)
        for mode, auto, asks in (("plan", False, True), ("act", False, True), ("act", True, False)):
            with patch.dict(app.S, {"mode": mode, "auto": auto}):
                self.assertEqual(app.AgentApp.needs_approval(screen, "agent_chat", self.SEND), asks, (mode, auto))
                self.assertFalse(app.AgentApp.needs_approval(screen, "agent_chat", self.WAIT))

    def test_turning_off_is_asked_before_the_waiting_in_every_mode(self):
        off = {**self.WAIT, "then": "shutdown"}
        screen = SimpleNamespace(plan_refuse=lambda name, a: None)
        with patch.dict(app.S, {"mode": "act", "auto": True}):
            self.assertTrue(app.AgentApp.needs_approval(screen, "agent_chat", off, permission="allow"))
        asked, waited = [], []

        async def ask(name, a, why):
            asked.append(why)
            return False

        async def chat(a, parent_sid=None):
            waited.append(a)
        with patch.object(headless, "ask_window", ask), patch.object(headless.subagent, "agent_chat", chat):
            self.assertIn("NOT run", asyncio.run(headless.exec_tool("agent_chat", off)))
            with patch.object(headless, "WINDOW_MODE", "act"), patch.object(headless, "APPROVAL_DIR", "x"):
                self.assertIn("rejected", asyncio.run(headless.exec_tool("agent_chat", off)))
        self.assertEqual((asked, waited), ([peers.OFF_WHY], []))

    def test_always_means_this_message(self):
        self.assertIn('"message": "x"', permissions.exact_key("agent_chat", self.SEND, "send"))

    def test_an_own_agent_definition_still_answers_here(self):
        async def run(**k):
            return "a review"
        with patch.object(subagent.skills, "agents", return_value={"reviewer": {}}), patch.object(subagent, "run", run):
            self.assertEqual(asyncio.run(subagent.agent_chat({"do": "send", "agent": "reviewer", "message": "x"})), "a review")
            self.assertFalse(peers.sends({"do": "send", "agent": "reviewer", "message": "x"}))

    def test_the_old_options_leave_the_file(self):
        data = {"agents": {"claude": {}}, "agent_chat_timeout": 5, "agent_chat_out": None}
        sections.STEPS[2]("tools", data)
        self.assertEqual(data, {})


if __name__ == "__main__":
    unittest.main()
