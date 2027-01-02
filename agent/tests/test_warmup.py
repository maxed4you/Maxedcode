"""A model started from here reads the instructions before the first message (models/warmup.py), and what it needs is told
before the start (models/fit.py)."""
import asyncio
import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

_HOME = tempfile.TemporaryDirectory(prefix="maxedcode-warmup-tests-")
os.environ["AGENT_HOME"] = _HOME.name
os.environ["MAXEDCODE_OFFLINE"] = "1"

from maxedcode.models import fit, launch, request_compat, warmup          # noqa: E402
from maxedcode.settings import config                                     # noqa: E402

AGENT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8080/v1"


class FakeModel(BaseHTTPRequestHandler):
    """Keeps every request and answers "ok", streamed when asked so."""
    asked = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.reply(404, b"{}")

    def reply(self, code, body, kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.asked.append(body)
        usage = {"prompt_tokens": 9, "completion_tokens": 1, "total_tokens": 10}
        common = {"id": "1", "created": 1, "model": "m"}
        if body.get("stream"):
            rows = [{**common, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"role": "assistant", "content": "ok"}, "finish_reason": None}]},
                    {**common, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}], "usage": usage}]
            return self.reply(200, ("".join(f"data: {json.dumps(r)}\n\n" for r in rows) + "data: [DONE]\n\n").encode(), "text/event-stream")
        self.reply(200, json.dumps({**common, "object": "chat.completion", "usage": usage, "choices": [
            {"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}]}).encode())


class WarmUpTests(unittest.TestCase):
    def setUp(self):
        warmup.MARK.unlink(missing_ok=True)

    def mark(self, base=BASE, age=0.0):
        warmup.MARK.write_text(json.dumps({"base": base}), encoding="utf-8")
        os.utime(warmup.MARK, (time.time() - age,) * 2)

    def test_it_reads_exactly_what_the_first_message_begins_with(self):
        FakeModel.asked.clear()
        server = ThreadingHTTPServer(("127.0.0.1", 0), FakeModel)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}/v1"
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as folder:
            env = {**os.environ, "AGENT_HOME": home, "AGENT_BASE_URL": base, "AGENT_CTX": "65536", "PYTHONPATH": str(AGENT), "PYTHONIOENCODING": "utf-8"}
            mark = Path(home) / "warmup.json"
            mark.write_text("{}", encoding="utf-8")
            done = subprocess.run([sys.executable, "-m", "maxedcode.models.warmup", base], env=env, cwd=home, capture_output=True, text=True, timeout=60)
            self.assertIn('"read": 9', done.stdout, done.stderr)
            self.assertFalse(mark.exists())
            subprocess.run([sys.executable, str(AGENT / "local_agent.py"), "--print", "Say ok"], env=env, cwd=folder, capture_output=True, timeout=60)
        server.shutdown()
        server.server_close()
        warm, turn = FakeModel.asked[0], FakeModel.asked[1]
        self.assertEqual(warm["max_tokens"], 1)
        self.assertEqual(warm["messages"][0], turn["messages"][0])
        self.assertEqual(warm["tools"], turn["tools"])
        for field in ("model", "reasoning_effort", "chat_template_kwargs", "strata_prefix", "cache_prompt"):
            self.assertEqual(warm.get(field), turn.get(field), field)

    def test_a_message_waits_only_for_its_own_server_and_only_while_it_reads(self):
        sent = []

        async def create(**kw):
            sent.append(time.monotonic())

        async def ask(finish):
            client = request_compat.adapt_client(SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
            start = time.monotonic()
            asyncio.get_running_loop().call_later(finish, lambda: warmup.MARK.unlink(missing_ok=True))
            await client.chat.completions.create(model="m", messages=[])
            return sent[-1] - start
        with patch.object(config, "BASE_URL", BASE):
            self.mark("http://127.0.0.1:8080/v1/")
            self.assertGreaterEqual(asyncio.run(ask(0.5)), 0.4)
            for other in ({"base": "http://127.0.0.1:1234/v1"}, {"age": warmup.DEAD + 1}):
                self.mark(**other)
                self.assertLess(asyncio.run(ask(0.5)), 0.2, other)

    def test_begin_starts_one_process_for_a_server_of_this_pc(self):
        with patch.dict(os.environ, {"MAXEDCODE_OFFLINE": ""}), patch.object(launch, "spawn") as spawn:
            warmup.begin("https://api.openai.com/v1")
            with patch.dict(config.SETTINGS, {"warm_up": False}):
                warmup.begin(BASE)
            spawn.assert_not_called()
            self.assertFalse(warmup.running(BASE))
            warmup.begin(BASE)
            self.assertEqual(spawn.call_args.args[0][1:], ["-m", "maxedcode.models.warmup", BASE])
            self.assertTrue(warmup.running(BASE))
        with patch.object(launch, "spawn") as spawn:       # offline: the tests start nothing
            warmup.begin(BASE)
            spawn.assert_not_called()


def gguf(path, fields, size=0):
    """A model file with these header fields (whole numbers or lists of them)."""
    text = lambda s: struct.pack("<Q", len(s)) + s.encode()
    out = b"GGUF" + struct.pack("<IQQ", 3, 0, len(fields) + 1) + text("general.architecture") + struct.pack("<I", 8) + text("x")
    for key, v in fields.items():
        out += text("x." + key) + (struct.pack("<IIQ", 9, 4, len(v)) + struct.pack(f"<{len(v)}I", *v) if isinstance(v, list) else struct.pack("<II", 4, v))
    Path(path).write_bytes(out.ljust(size, b"\0"))


LLAMA = {"block_count": 32, "embedding_length": 4096, "attention.head_count": 32, "attention.head_count_kv": 8, "context_length": 131072}


class FitTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def need(self, fields, ctx=1000, kv=""):
        gguf(self.folder / "m.gguf", fields)
        return fit.need(self.folder / "m.gguf", ctx, kv)["context"]

    def test_the_context_of_a_known_model(self):
        self.assertEqual(self.need(LLAMA), 131072 * 1000)          # Llama 3.1 8B: 128 KiB a token at 16 bits
        self.assertEqual(self.need(LLAMA, kv="q8_0"), 131072 * 1000 * 34 // 64)
        self.assertEqual(self.need({**LLAMA, "attention.key_length": 64, "attention.value_length": 64}), 65536 * 1000)

    def test_a_hybrid_model_keeps_it_only_in_some_layers(self):
        self.assertEqual(self.need({**LLAMA, "full_attention_interval": 4}), 32768 * 1000)
        self.assertEqual(self.need({**LLAMA, "block_count": 4, "attention.head_count_kv": [0, 8, 0, 8]}), 2 * 8 * 256 * 2 * 1000)

    def test_a_file_that_does_not_say_is_told_without_it(self):
        self.assertIsNone(self.need({"context_length": 4096}))
        (self.folder / "b.gguf").write_bytes(b"GGUF\3")
        self.assertIsNone(fit.need(self.folder / "b.gguf", 1000)["context"])
        self.assertIn("Needs about 0.0 GB;", fit.line(fit.look(self.folder / "b.gguf", 1000) | {"graphics": 1.0}))

    def test_all_parts_of_a_split_model_count(self):
        for n in (1, 2, 3):
            gguf(self.folder / f"big[x]-0000{n}-of-00003.gguf", LLAMA, 5000)
        self.assertEqual(fit.weights(self.folder / "big[x]-00001-of-00003.gguf"), 15000)

    def test_where_it_goes(self):
        gguf(self.folder / "m.gguf", LLAMA)
        big = lambda gb: patch.object(fit, "weights", lambda p: int(gb * fit.GB))
        with patch.object(fit, "graphics", lambda: (8 * 10**9, 12 * 10**9)), patch.object(fit, "memory", lambda: (10 * 10**9, 32 * 10**9)):
            for gb, beside, where in ((5, True, "gpu"), (9, True, "split"), (9, False, "gpu"), (20, True, "disk"), (20, False, "split"), (60, False, "disk")):
                with big(gb):
                    self.assertEqual(fit.look(self.folder / "m.gguf", 8192, beside=beside)["where"], where, (gb, beside))
        with patch.object(fit, "graphics", lambda: None):
            self.assertEqual(fit.look(self.folder / "m.gguf", 8192)["where"], "")
        self.assertIsNone(fit.look("qwen3:8b", 8192))
        self.assertIsNone(fit.look(None, None))
        self.assertEqual(fit.line(None), "")

    def test_the_question_before_a_start_has_it(self):
        gguf(self.folder / "m.gguf", LLAMA)
        cat = {"servers": [], "ours": None}
        met = launch.before_start(cat, "llamacpp", "builtin", str(self.folder / "m.gguf"), 8192, {"kv": "q8_0"})
        self.assertEqual(met["fit"]["context"], 0.6)
        self.assertTrue(met["fit"]["free"])
        self.assertIsNone(launch.before_start(cat, "llamacpp", "own-1", str(self.folder / "m.gguf"), 8192)["fit"])
        self.assertIsNone(launch.before_start(cat, "ollama", "builtin", "qwen3:8b", 8192)["fit"])


if __name__ == "__main__":
    unittest.main()
