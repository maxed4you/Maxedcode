"""maxedcode opened before its model server, or while the model still loads: the window and the model are read by
themselves when the server tells them, in the terminal, in a headless turn and for the app window. A real HTTP server
on a free port stands for the model server."""
import asyncio
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

_TMP = tempfile.TemporaryDirectory(prefix="mx-late-server-", ignore_cleanup_errors=True)
TMP = Path(_TMP.name)
for _name in ("home", "profile", "proj"):
    (TMP / _name).mkdir()
os.environ.update(AGENT_HOME=str(TMP / "home"), USERPROFILE=str(TMP / "profile"), HOME=str(TMP / "profile"),
                  MAXEDCODE_OFFLINE="1", MAXEDCODE_NO_UPDATE="1", AGENT_BASE_URL="http://127.0.0.1:9/v1")
for _name in ("AGENT_CTX", "AGENT_MODEL"):
    os.environ.pop(_name, None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import maxedcode.tui.app as appmod  # noqa: E402
from maxedcode.models import launch, servers  # noqa: E402
from maxedcode.settings import config  # noqa: E402
from maxedcode.tui.app import AgentApp, S  # noqa: E402
from maxedcode.tui.screens import Pick  # noqa: E402
from maxedcode.turn import headless  # noqa: E402
from maxedcode.webapp import server as window  # noqa: E402

OLD_CWD = os.getcwd()


def setUpModule():
    os.chdir(TMP / "proj")


def tearDownModule():
    os.chdir(OLD_CWD)
    _TMP.cleanup()


class ModelServer:
    """A Basalt-like server: off, loading (it answers, but names no window) or loaded."""

    def __init__(self):
        self.ctx, self.httpd = None, None
        self.models = [{"id": "qwen-late"}]       # None: the list does not answer yet
        probe = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        self.port = probe.server_address[1]
        probe.server_close()
        self.base = f"http://127.0.0.1:{self.port}/v1"

    def start(self, ctx=None):
        self.ctx, me = ctx, self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                body = me.answer(self.path)
                data = json.dumps(body or {}).encode()
                self.send_response(200 if body else 404)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                stream = json.loads(self.rfile.read(n) or b"{}").get("stream")
                me.ctx = me.ctx or 131072           # it answers a request once its model is loaded
                data = json.dumps({"id": "1", "object": "chat.completion", "created": 1, "model": "qwen-late", "choices": [
                    {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
                    "usage": {"prompt_tokens": 9, "completion_tokens": 1, "total_tokens": 10}}).encode()
                if stream:
                    piece = {"id": "1", "object": "chat.completion.chunk", "created": 1, "model": "qwen-late", "choices": [
                        {"index": 0, "finish_reason": "stop", "delta": {"role": "assistant", "content": "ok"}}]}
                    data = b"data: " + json.dumps(piece).encode() + b"\n\ndata: [DONE]\n\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream" if stream else "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass
        self.httpd = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        self.httpd.handle_error = lambda *args: None        # a look at the port only connects and leaves
        threading.Thread(target=self.httpd.serve_forever, args=(0.05,), daemon=True).start()

    def answer(self, path):
        if path == "/health":
            return {"status": "ok", "service": "basalt", "loading": not self.ctx, "max_context": self.ctx}
        if path == "/props" and self.ctx:
            return {"chat_template_caps": {"supports_preserve_reasoning": True}}
        if path == "/v1/models" and self.ctx and self.models:
            return {"data": self.models}
        return None

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None


class LateCase(unittest.TestCase):
    def setUp(self):
        self.server = ModelServer()
        self.addCleanup(self.server.stop)
        old = dict(S)
        self.addCleanup(lambda: (S.clear(), S.update(old)))
        S["model"] = "local"
        for target, name, value in (
                (config, "BASE_URL", self.server.base), (config, "SERVER_KIND", ""), (config, "MODEL", "local"),
                (config, "MODEL_SET", False), (config, "CHOSEN", ""), (config, "CTX_WINDOW", 65536),
                (config, "CTX_SRC", "default"), (config, "CTX_KNOWN", False), (config, "KEEP_REASONING", False),
                (config, "MODEL_KNOWN", False),
                (appmod, "CTX_WINDOW", 65536), (appmod, "CTX_SRC", "default"), (appmod, "SERVER_LOOK", 0.1),
                (servers, "offline", lambda: False), (launch, "follow_target", lambda base: None),
                (launch, "restart_offer", lambda base, kind: {"label": "Basalt", "base": base, "program": None, "again": None}),
                (launch, "load_state", lambda: {"searched": True})):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)


class TerminalTests(LateCase):
    def drive(self, body):
        async def main():
            app = AgentApp()
            async with app.run_test(size=(120, 40)) as pilot:
                try:
                    await body(app, pilot)
                finally:
                    for w in list(app.workers):
                        w.cancel()
                    await pilot.pause(0.1)
        with patch.object(appmod, "to_clip", lambda t: None):
            asyncio.run(main())

    async def until(self, pilot, ready, what):
        for _ in range(200):
            with suppress(Exception):
                if ready():
                    return
            await pilot.pause(0.05)
        raise AssertionError("timed out: " + what)

    def test_opened_first_then_the_server_loads_and_tells_its_context(self):
        async def body(app, pilot):
            await self.until(pilot, lambda: isinstance(app.screen, Pick), "the question that it is off")
            self.assertEqual(appmod.CTX_WINDOW, 65536)
            self.server.start()                         # it listens, the model still loads
            await self.until(pilot, lambda: not isinstance(app.screen, Pick), "the question closes")
            self.assertFalse(config.CTX_KNOWN)
            self.server.ctx = 131072
            await self.until(pilot, lambda: config.CTX_KNOWN, "the context is read")
            await self.until(pilot, lambda: S["model"] == "qwen-late", "the model")
            self.assertEqual((appmod.CTX_WINDOW, config.CTX_WINDOW), (131072, 131072))
        self.drive(body)

    def test_the_context_is_told_before_the_name_of_the_model(self):
        self.server.models = None

        async def body(app, pilot):
            await self.until(pilot, lambda: isinstance(app.screen, Pick), "the question that it is off")
            self.server.start(262144)
            await self.until(pilot, lambda: appmod.CTX_WINDOW == 262144, "the context")
            self.assertEqual(S["model"], "local")
            self.server.models = [{"id": "qwen-late"}]
            await self.until(pilot, lambda: S["model"] == "qwen-late", "the model")
        self.drive(body)

    def test_another_model_started_in_its_place_is_named_too(self):
        self.server.start(131072)

        async def body(app, pilot):
            await self.until(pilot, lambda: S["model"] == "qwen-late", "the first model")
            await asyncio.to_thread(self.server.stop)
            await self.until(pilot, lambda: not config.CTX_KNOWN, "it is off")
            self.server.models = None
            self.server.start(262144)
            await self.until(pilot, lambda: appmod.CTX_WINDOW == 262144, "the new context")
            self.server.models = [{"id": "glimmer"}]
            await self.until(pilot, lambda: S["model"] == "glimmer", "the new model")
        self.drive(body)

    def test_the_loaded_one_of_several_models_is_named(self):
        self.server.models = [{"id": "a", "status": {"value": "unloaded"}}, {"id": "b", "status": {"value": "loading"}}]

        async def body(app, pilot):
            self.server.start(131072)
            await self.until(pilot, lambda: appmod.CTX_WINDOW == 131072, "the context")
            self.server.models = [{"id": "a", "status": {"value": "unloaded"}}, {"id": "b", "status": {"value": "loaded"}}]
            await self.until(pilot, lambda: S["model"] == "b", "the loaded model")
        self.drive(body)

    def test_started_again_with_another_context(self):
        self.server.start(131072)

        async def body(app, pilot):
            await self.until(pilot, lambda: appmod.CTX_WINDOW == 131072, "the first context")
            await asyncio.to_thread(self.server.stop)
            await self.until(pilot, lambda: not config.CTX_KNOWN, "it is off")
            self.server.start(262144)
            await self.until(pilot, lambda: appmod.CTX_WINDOW == 262144, "the new context")
        self.drive(body)

    def test_the_model_came_up_at_another_address(self):
        other = ModelServer()
        self.addCleanup(other.stop)

        def follow(base):
            up = base == self.server.base and not servers.port_down(other.base)
            return {"kind": "basalt", "base": other.base, "model": None, "label": "Basalt"} if up else None

        async def body(app, pilot):
            await self.until(pilot, lambda: isinstance(app.screen, Pick), "the question that it is off")
            other.start(131072)
            await self.until(pilot, lambda: not isinstance(app.screen, Pick), "the question closes")
            self.assertEqual((config.BASE_URL, appmod.CTX_WINDOW, S["model"]), (other.base, 131072, "qwen-late"))
        with patch.object(launch, "follow_target", follow), patch.object(config, "GIVEN_URL", False), \
                patch.object(appmod.AgentApp, "update_notes", lambda self: None):
            self.drive(body)

    def test_a_server_that_is_only_started_again_keeps_its_address(self):
        self.server.start(131072)
        looked = []

        async def body(app, pilot):
            await self.until(pilot, lambda: appmod.CTX_WINDOW == 131072 and config.CTX_KNOWN, "the first context")
            await pilot.pause(0.3)
            await asyncio.to_thread(self.server.stop)
            await self.until(pilot, lambda: not config.CTX_KNOWN, "it is off")
            await pilot.pause(1.5)
            self.assertEqual((looked, config.BASE_URL), ([], self.server.base))
        with patch.object(launch, "follow_target", lambda base: looked.append(base)), patch.object(config, "GIVEN_URL", False):
            self.drive(body)

    def test_the_levels_and_the_warning_of_a_late_server_are_read_too(self):
        async def body(app, pilot):
            await self.until(pilot, lambda: isinstance(app.screen, Pick), "the question that it is off")
            self.server.start(131072)
            await self.until(pilot, lambda: config.CTX_KNOWN and S["model"] == "qwen-late", "the server is read")
            self.assertEqual(config._EFFORTS_FOR, (self.server.base, "qwen-late"))
            self.assertTrue(config.KEEP_REASONING)
            await self.until(pilot, lambda: app._model_note == "too small", "the warning")
        real = servers.describe
        with patch.object(servers, "describe", lambda *a, **k: {**real(*a, **k), "note": "too small"}):
            self.drive(body)

    def test_a_turn_before_the_next_look_reads_it_itself(self):
        async def body(app, pilot):
            await self.until(pilot, lambda: isinstance(app.screen, Pick), "the question that it is off")
            self.server.start(131072)
            await app.follow_loaded_model()
            self.assertEqual((appmod.CTX_WINDOW, S["model"]), (131072, "qwen-late"))
        with patch.object(appmod, "SERVER_LOOK", 60):
            self.drive(body)

    def test_a_context_and_a_model_the_user_chose_stay(self):
        self.server.start(131072)

        async def body(app, pilot):
            S["model"] = "mine"
            config.CTX_SRC, config.CTX_KNOWN = "settings.json", False
            config.CTX_WINDOW = 40000
            await app.read_server(config.BASE_URL)
            self.assertEqual((appmod.CTX_WINDOW, S["model"]), (40000, "mine"))
        self.drive(body)


class HeadlessTests(LateCase):
    def test_a_turn_sent_while_the_model_loads_gets_its_context_after_the_first_reply(self):
        self.server.start()
        with patch.object(headless, "BASE_URL", self.server.base), patch.object(sys, "argv", ["local_agent.py", "--print", "hi"]):
            asyncio.run(headless._run_impl("hi"))
        self.assertEqual((config.CTX_WINDOW, config.CTX_KNOWN), (131072, True))


class WindowTests(LateCase):
    def state(self, ready):
        end = time.monotonic() + 10
        while time.monotonic() < end:
            got = window.model_state()
            if ready(got):
                return got
            time.sleep(0.05)
        raise AssertionError(f"timed out: {got}")

    def test_the_page_learns_the_context_when_the_model_is_loaded(self):
        with patch.object(launch, "server_settings", lambda: (self.server.base, "", "", None)), \
                patch.dict(window.WINDOW, base=None, ctx=0, asks=0, asking=False):
            self.assertEqual((window.model_state()["up"], window.model_state()["ctx"]), (False, 0))
            self.server.start()
            self.state(lambda s: s["up"] and window.WINDOW["asks"])
            self.assertEqual(window.model_state()["ctx"], 0)
            self.server.ctx = 131072
            self.assertEqual(self.state(lambda s: s["ctx"])["ctx"], 131072)
            self.server.stop()
            self.assertEqual(self.state(lambda s: not s["up"])["ctx"], 0)
            self.state(lambda s: not window.WINDOW["asking"])

    def test_the_page_learns_the_model_told_after_the_context(self):
        self.server.models = None
        with patch.object(launch, "server_settings", lambda: (self.server.base, "", "", None)), \
                patch.dict(window.WINDOW, base=None, ctx=0, model="", asks=0, asking=False):
            self.server.start(131072)
            self.assertEqual(self.state(lambda s: s["ctx"])["model"], "")
            self.server.models = [{"id": "qwen-late"}]
            self.assertEqual(self.state(lambda s: s["model"])["model"], "qwen-late")
            self.state(lambda s: not window.WINDOW["asking"])


if __name__ == "__main__":
    unittest.main()
