"""Temporary chats (maxedcode/ghost.py, webapp/ghosts.py): a real window server and real turns against a fake model
server, in a user folder of their own; then every file there is searched for what was said. The same talk in an ordinary
chat is found, so the search itself works."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from contextlib import suppress
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_stress_agent import FINAL, Chaos, call, final  # noqa: E402

from maxedcode.shelltool import NAME as SHELL  # noqa: E402
from maxedcode.webapp import ghosts  # noqa: E402

AGENT = Path(__file__).resolve().parents[1]
SAID, THOUGHT, ANSWER, NOTE, OUTPUT = "saidzq71", "thoughtzq72", "answerzq73", "notezq74", "outputzq75"
WORDS = (SAID, THOUGHT, ANSWER, NOTE, OUTPUT)
BIG = f"import sys; print('{OUTPUT[:6]}' + '{OUTPUT[6:]}'); print('x' * 40000)"


def found(root, words, skip=None):
    """{word: files that hold it, in their text or their name}"""
    hits = {}
    for file in Path(root).rglob("*"):
        if skip and file.is_relative_to(skip) or not file.is_file():
            continue
        with suppress(OSError):
            raw = file.read_bytes() + file.name.encode("utf-8")
            for word in words:
                if word.encode() in raw or word.encode("utf-16-le") in raw:
                    hits.setdefault(word, []).append(str(file.relative_to(root)))
    return hits


class WindowServer:
    """`local_agent.py --app --serve` with a user folder, a data folder and a temp folder of its own."""

    def __init__(self, root, model, port):
        self.root, self.user = Path(root), Path(root) / "user"
        self.base = f"http://127.0.0.1:{port}"
        for d in ("user", "home", "tmp", "project"):
            (self.root / d).mkdir(exist_ok=True)
        self.env = {**os.environ, "AGENT_HOME": str(self.root / "home"), "USERPROFILE": str(self.user), "HOME": str(self.user),
                    **dict.fromkeys(("TEMP", "TMP", "TMPDIR"), str(self.root / "tmp")),
                    "MAXEDCODE_NO_UPDATE": "1", "MAXEDCODE_OFFLINE": "1", "MAXEDCODE_MANAGED_SETTINGS": str(self.root / "none.json"),
                    "MAXEDCODE_APP_TOKEN": "t", "AGENT_BASE_URL": model.base, "AGENT_MODEL": "chaos-model", "AGENT_SERVER": "llamacpp",
                    "AGENT_CTX": "32768", "NO_PROXY": "127.0.0.1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}
        self.proc = subprocess.Popen([sys.executable, str(AGENT / "local_agent.py"), "--app", "--serve", "--port", str(port)],
                                     env=self.env, cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.proc.stdout.readline()

    def ask(self, path, body=None, headers=None, raw=None):
        data = raw if raw is not None else None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.base + path, data, {"Cookie": "mxapp=t", **(headers or {})})
        with urllib.request.urlopen(request, timeout=120) as answer:
            lines = [json.loads(x) for x in answer.read().decode("utf-8").splitlines() if x.strip()]
        return lines if path in ("/api/turn", "/api/watch") or len(lines) != 1 else lines[0]

    def turn(self, text, **more):
        return self.ask("/api/turn", {"prompt": text, "mode": "auto", **more})

    def end(self):
        with suppress(OSError):
            urllib.request.urlopen(urllib.request.Request(self.base + "/api/quit?t=t&now=1&stop=1", b""), timeout=10).read()
        with suppress(subprocess.TimeoutExpired):
            self.proc.wait(20)
        self.kill()

    def kill(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(10)
        self.proc.stdout.close()


def talk():
    """One turn: a thought, a long output, a note for the memory, a file, then the answer."""
    return [call("py_run", {"code": BIG}, reasoning=THOUGHT), call("remember", {"note": NOTE}),
            call(SHELL, {"command": f"echo {OUTPUT}"}), final(ANSWER)]


class TemporaryChat(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(prefix="mx-ghost-", ignore_cleanup_errors=True)
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name).resolve()
        self.model = Chaos()
        self.addCleanup(self.model.stop)
        self.port = self.free_port()
        self.server = self.serve()
        self.ghosts = self.root / "user" / ".maxedcode-app" / "ghost"

    @staticmethod
    def free_port():
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    def serve(self):
        server = WindowServer(self.root, self.model, self.port)
        self.addCleanup(server.kill)
        return server

    def gone(self, seconds=15):
        """The folder of temporary chats is deleted in the background."""
        until = time.monotonic() + seconds
        while self.ghosts.exists() and time.monotonic() < until:
            time.sleep(0.1)
        return not self.ghosts.exists()

    def test_an_ordinary_chat_is_found_by_the_same_search(self):
        self.model.script = talk()
        self.server.turn(f"hello {SAID}")
        self.assertEqual(set(found(self.root, WORDS)), set(WORDS))

    def test_nothing_of_it_is_on_the_disk(self):
        said = self.server.ask("/api/ghost", {})["id"]
        kept = self.server.ask("/api/upload", raw=f"file {SAID}".encode(), headers={"X-Ghost": said, "X-File-Name": "a.txt"})
        self.assertTrue(Path(kept["path"]).is_relative_to(self.ghosts))
        self.model.script = talk()
        lines = self.server.turn(f"hello {SAID}", ghost=said)
        self.assertEqual(lines[0]["id"], said)
        self.assertFalse([x for x in lines if x["type"] == "ghost"], "the saved chat is for the server only")
        self.assertEqual(lines[-1]["code"], 0, lines[-1])
        self.assertIn(ANSWER, next(x for x in lines if x["type"] == "result")["result"])
        refused = next(x for x in lines if x["type"] == "tool_result" and x["tool"] == "remember")
        self.assertIn("temporary chat", refused["content"])

        # open: outside its folder nothing at all, and in the folder only what tools made, never the talk
        self.assertEqual(found(self.root, WORDS, skip=self.ghosts), {})
        os.remove(kept["path"])
        self.assertEqual(set(found(self.ghosts, WORDS)), {OUTPUT})

        # the next turn has the whole chat, a side question too; the window lists it and shows it again
        self.model.requests.clear()
        self.server.turn("and then?", session=said)
        sent = json.dumps(self.model.requests[0])
        for word in (SAID, ANSWER, NOTE, OUTPUT):
            self.assertIn(word, sent)
        self.assertEqual(self.server.ask("/api/btw", {"session": said, "question": "why?"})["text"], FINAL)
        self.assertIn(SAID, json.dumps(self.model.requests[-1]))
        listed = next(x for x in self.server.ask("/api/sessions") if x["id"] == said)
        self.assertTrue(listed["ghost"])
        shown = self.server.ask(f"/api/session?id={said}")
        self.assertEqual([x["text"] for x in shown["items"] if x["role"] == "user"], [f"hello {SAID}", "and then?"])
        self.assertIn(THOUGHT, [x.get("reasoning") for x in shown["items"]])
        self.assertEqual(set(shown["times"]["turns"]), {"1", "2"})
        self.assertEqual(self.server.ask("/api/update", {"install": True}), {"error": "ghosts"})
        self.assertEqual(found(self.root, WORDS, skip=self.ghosts), {})

        # closed: gone, and it cannot go on as an ordinary chat
        self.server.ask("/api/delete", {"session": said})
        self.assertTrue(self.gone())
        self.assertEqual(found(self.root, WORDS), {})
        self.assertEqual(found(self.root, [said]), {})
        self.assertNotIn(said, [x["id"] for x in self.server.ask("/api/sessions")])
        with self.assertRaises(urllib.error.HTTPError) as refusal:
            self.server.turn("hello again", session=said)
        self.assertEqual(refusal.exception.code, 410)
        refusal.exception.close()

    def test_a_helper_and_a_compressed_history_are_not_written_down_either(self):
        ghost = self.server.ask("/api/ghost", {})["id"]
        self.model.script = [call("subagent", {"prompt": f"look into {NOTE}"}), final(f"report {THOUGHT}"), final(ANSWER)]
        lines = self.server.turn(f"hello {SAID}", ghost=ghost)
        self.assertIn(THOUGHT, next(x for x in lines if x["type"] == "tool_result")["content"])
        for n in range(3):
            self.server.turn(f"more {n} " + "words " * 1500, session=ghost)
        squeezed = self.server.turn("/compact", session=ghost)
        self.assertIn("compressed", next(x for x in squeezed if x["type"] == "result")["result"])
        self.assertEqual(found(self.root, WORDS), {})
        shown = self.server.ask(f"/api/session?id={ghost}")["items"]
        self.assertEqual(shown[0]["text"], f"hello {SAID}")          # the window still shows what the model has as a summary

    def test_rename_fork_and_messages_into_a_running_turn(self):
        first = self.server.ask("/api/ghost", {})["id"]
        self.model.script = [call("write_file", {"path": "made.txt", "content": OUTPUT}), final(ANSWER)]
        self.server.turn(f"hello {SAID}", ghost=first)
        self.server.ask("/api/rename", {"session": first, "title": NOTE})
        self.assertEqual(next(x for x in self.server.ask("/api/sessions") if x["id"] == first)["title"], NOTE)
        second = self.server.ask("/api/fork", {"session": first, "turns": 1})["id"]
        self.assertTrue(second.startswith("ghost-"))
        self.server.ask("/api/delete", {"session": first})
        copy = self.server.ask(f"/api/session?id={second}")
        self.assertEqual(copy["items"][0]["text"], f"hello {SAID}")
        self.assertTrue((Path(copy["cwd"]) / "made.txt").is_file())

        slow = "import time; time.sleep(4)"
        self.model.script = [call("py_run", {"code": slow}), final("done")]
        answer = []
        running = threading.Thread(target=lambda: answer.extend(self.server.turn("work", session=second)))
        running.start()
        queued = {}
        until = time.monotonic() + 30
        while not queued.get("queued") and time.monotonic() < until:
            time.sleep(0.2)
            queued = self.server.ask("/api/steer", {"session": second, "text": f"also {NOTE}"})
        self.assertEqual(found(self.root, WORDS, skip=self.ghosts), {})
        running.join(60)
        self.assertIn(f"also {NOTE}", [x.get("text") for x in answer if x["type"] == "steer"])
        self.assertEqual(found(self.root, WORDS, skip=self.ghosts), {})

    def test_the_end_of_the_server_ends_it_and_a_crash_is_cleaned_at_the_next_start(self):
        for how in ("end", "kill"):
            ghost = self.server.ask("/api/ghost", {})["id"]
            self.model.script = talk()
            self.server.turn(f"hello {SAID}", ghost=ghost)
            self.assertTrue(found(self.ghosts, [OUTPUT]))
            getattr(self.server, how)()
            self.assertEqual(self.ghosts.exists(), how == "kill")
            self.server = self.serve()
        self.assertTrue(self.gone())
        self.assertEqual(found(self.root, WORDS), {})

    def test_a_project_keeps_the_files_made_in_it(self):
        ghost = self.server.ask("/api/ghost", {})["id"]
        project = self.root / "project"
        self.model.script = [call("write_file", {"path": str(project / "made.txt"), "content": OUTPUT}), final(ANSWER)]
        self.server.turn(f"hello {SAID}", ghost=ghost, cwd=str(project))
        self.server.ask("/api/delete", {"session": ghost})
        self.assertTrue(self.gone())
        self.assertEqual(found(self.root, WORDS), {OUTPUT: [str(Path("project") / "made.txt")]})


class Folders(unittest.TestCase):
    def test_read_only_files_go_too_and_a_running_server_keeps_its_own(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ghosts, "ROOT", Path(tmp) / "ghost"):
            crashed = ghosts.ROOT / "999999999-abc" / "ghost-1"
            alive = ghosts.ROOT / f"{os.getpid()}-abc" / "ghost-2"
            for folder in (crashed, alive):
                folder.mkdir(parents=True)
                (folder / "object").write_text("x", encoding="utf-8")
                (folder / "object").chmod(0o444)
            ghosts.sweep()
            self.assertFalse(crashed.parent.exists())
            self.assertTrue((alive / "object").exists())
            ghosts._wipe(ghosts.ROOT)
            self.assertFalse(ghosts.ROOT.exists())

    def test_a_save_cut_off_by_a_stop_leaves_the_one_before(self):
        self.assertEqual(ghosts.taken('{"type": "ghost", "chat": {"msgs": [1]}}'), {"msgs": [1]})
        self.assertEqual(ghosts.taken('{"type": "ghost", "chat": {"ms'), {})
        self.assertIsNone(ghosts.taken('{"type": "result"}'))


if __name__ == "__main__":
    unittest.main()
