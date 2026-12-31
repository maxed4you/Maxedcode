"""Privacy and payload contract for cloud-only code drafting."""
import asyncio
import json
import os
import sys
import tempfile
import types
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from maxedcode.models import cloud


_TEMP = tempfile.TemporaryDirectory()
_HEALTH = patch.object(cloud, "HEALTH_PATH", __import__("pathlib").Path(_TEMP.name) / "cloud_health.json")


def setUpModule():
    _HEALTH.start()         # what answered in an earlier run changes the order of the models


def tearDownModule():
    _HEALTH.stop()
    _TEMP.cleanup()


class CloudPrivacyTests(unittest.TestCase):
    def setUp(self):
        # A run from tests AI sets MAXEDCODE_CLOUD=off; config tests check the file itself, without this switch.
        env = patch.dict(os.environ, {"MAXEDCODE_CLOUD": ""})
        env.start()
        self.addCleanup(env.stop)

    def test_rejects_secrets_local_paths_and_pasted_source(self):
        blocked = [
            "api_key=AIza123456789012345678901234567890",
            "Implement this:\n```python\n" + "print('private')\n" * 40 + "```",
            "<file_attachment path='secret.txt'>private contents</file_attachment>",
            "password=hunter2",
            "api key: abcdef123456 is mine",
        ]
        for task in blocked:
            with self.subTest(task=task), self.assertRaises(ValueError):
                cloud.validate_task(task)

    def test_accepts_short_standalone_specification(self):
        task = "Write a pure Python function that groups a list of integers by parity. Include type hints and two unit tests."
        self.assertEqual(cloud.validate_task(task), task)

    def test_ordinary_tasks_go_and_paths_are_cut_to_their_last_name(self):
        for task, sent in (
            (r"Write code using C:\Users\alex\project\main.py", "Write code using main.py"),
            (r'Open "C:\My Work\big app\a b.txt" once', 'Open "a b.txt" once'),
            (r"It runs in C:\Users\alex, or /home/alex.", "It runs in the home folder, or the home folder."),
            ("Write src/utils/date.ts exporting formatDate", "Write date.ts exporting formatDate"),
            ("Parse /var/log/nginx/access.log by status", "Parse access.log by status"),
        ):
            self.assertEqual(cloud.validate_task(task), sent)
        for task in ("Write debounce(fn, ms). Example:\n```ts\ndebounce(save, 200)\n```",
                     "Write a login form.\nPassword: masked input, min 8 characters.",
                     "def connect(\n    password: str\n) with a retry",
                     "Client for GET /users/{id}/posts and https://api.example.com/v1/items.json and/or CSV",
                     "Fetch \"/api/users/{id}\" with n/2 items per page"):
            self.assertEqual(cloud.validate_task(task), task)

    def test_requires_https_for_non_local_provider(self):
        with self.assertRaises(ValueError):
            cloud._valid_base_url("http://example.com/v1")
        with self.assertRaises(ValueError):
            cloud._valid_base_url("https://example.com/v1?api_key=secret")
        self.assertEqual(cloud._valid_base_url("https://example.com/v1"), "https://example.com/v1/")

    def test_config_never_persists_api_key_in_plaintext(self):
        with tempfile.TemporaryDirectory() as temp:
            config_path = __import__("pathlib").Path(temp) / "cloud_config.json"
            with patch.object(cloud, "CONFIG_PATH", config_path), patch.object(cloud, "_store_key") as store:
                cloud.configure("https://example.com/v1", "test-model", "test-key-secret", False)
            store.assert_called_once_with("test-key-secret")
            raw = config_path.read_text(encoding="utf-8")
            self.assertNotIn("test-key-secret", raw)
            self.assertEqual(json.loads(raw)["model"], "test-model")

    def test_cli_options_change_one_field_and_validate(self):
        with tempfile.TemporaryDirectory() as temp:
            config_path = __import__("pathlib").Path(temp) / "cloud_config.json"
            with patch.object(cloud, "CONFIG_PATH", config_path), patch.object(cloud, "_store_key"):
                cloud.configure("https://example.com/v1", "test-model", "test-key-secret", True)
                cloud.set_option("model", "gemini-3.1-flash-lite")
                cloud.set_option("tokens", "16384")
                cloud.set_option("subagents", "off")
                for name, bad in (("tokens", "12"), ("tokens", "lots"), ("model", "two words"),
                                  ("url", "http://example.com/v1"), ("subagents", "maybe"), ("key", "x")):
                    with self.subTest(name=name, bad=bad), self.assertRaises(ValueError):
                        cloud.set_option(name, bad)
                cfg = cloud.load_config()
            self.assertEqual((cfg["model"], cfg["max_tokens"], cfg["allow_subagents"], cfg["enabled"]),
                             ("gemini-3.1-flash-lite", 16384, False, False))      # a key alone does not turn it on
            self.assertEqual(cfg["base_url"], "https://example.com/v1/")

    def test_autosend_is_off_by_default_and_set_from_cli_and_window(self):
        with tempfile.TemporaryDirectory() as temp:
            config_path = __import__("pathlib").Path(temp) / "cloud_config.json"
            with patch.object(cloud, "CONFIG_PATH", config_path), patch.object(cloud, "_store_key"):
                cloud.configure("https://example.com/v1", "test-model", "test-key-secret", True)
                self.assertFalse(cloud.load_config()["auto_approve"])
                cloud.set_option("autosend", "on")
                self.assertTrue(cloud.load_config()["auto_approve"])
                with self.assertRaises(ValueError):
                    cloud.set_option("autosend", "maybe")
                cloud.apply_change({"do": "options", "auto_approve": False})
                self.assertFalse(cloud.load_config()["auto_approve"])

    def test_broken_token_value_in_file_keeps_cloud_enabled(self):
        with tempfile.TemporaryDirectory() as temp:
            config_path = __import__("pathlib").Path(temp) / "cloud_config.json"
            config_path.write_text(json.dumps({"model": "m", "enabled": True, "max_tokens": "oops"}), encoding="utf-8")
            with patch.object(cloud, "CONFIG_PATH", config_path):
                cfg = cloud.load_config()
            self.assertTrue(cfg["enabled"])
            self.assertEqual(cfg["max_tokens"], cloud.MAX_OUTPUT_TOKENS)


class CloudRequestIsolationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.old_handler = cloud._APPROVAL_HANDLER
        async def approve(task, source):
            self.approved_payload = task
            self.approved_source = source
            return True
        cloud.set_approval_handler(approve)
        self.payloads = []

        class FakeCompletions:
            async def create(inner_self, **kwargs):
                self.payloads.append(kwargs)
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                    content="def group_by_parity(values: list[int]) -> dict[str, list[int]]:\n    return {'even': [x for x in values if x % 2 == 0], 'odd': [x for x in values if x % 2 != 0]}"))])

        class FakeClient:
            def __init__(inner_self, **kwargs):
                inner_self.client_args = kwargs
                inner_self.chat = SimpleNamespace(completions=FakeCompletions())
            async def close(inner_self):
                return None
        self.fake_client_cls = FakeClient
        fake_openai = types.ModuleType("openai")
        fake_openai.AsyncOpenAI = FakeClient
        self.patcher = patch.dict(sys.modules, {"openai": fake_openai})
        self.patcher.start()
        self.config_patcher = patch.object(cloud, "load_config", return_value={
            "enabled": True, "base_url": "https://example.com/v1/", "model": "test-code-model", "allow_subagents": True})
        self.config_patcher.start()
        self.key_patcher = patch.object(cloud, "get_api_key", return_value="unit-test-key")
        self.key_patcher.start()

    async def asyncTearDown(self):
        self.patcher.stop()
        self.config_patcher.stop()
        self.key_patcher.stop()
        cloud.set_approval_handler(self.old_handler)

    async def test_only_explicit_task_is_sent_without_history_or_tools(self):
        task = "Write a pure Python function that groups integers by parity. Include type hints."
        result = await cloud.generate_code(task, source="subagent")
        self.assertIn("Cloud draft", result)
        self.assertEqual(self.approved_payload, task)
        self.assertEqual(self.approved_source, "subagent")
        request = self.payloads[0]
        self.assertEqual(len(request["messages"]), 2)
        self.assertEqual(request["messages"][1], {"role": "user", "content": task})
        self.assertNotIn("tools", request)
        self.assertEqual(set(request), {"model", "messages", "max_tokens", "temperature"})
        self.assertEqual(request["messages"][0]["role"], "system")
        self.assertNotIn("C:\\Users", str(request))

    async def test_setup_connection_probe_sends_only_fixed_non_sensitive_text(self):
        result = await cloud.test_connection("https://example.com/v1", "test-code-model", "unit-test-key")
        self.assertIn("Connection successful", result)
        request = self.payloads[0]
        self.assertEqual(len(request["messages"]), 1)
        self.assertEqual(request["messages"][0], {
            "role": "user",
            "content": "Reply with exactly OK. This is a connection test; no user data is included.",
        })
        self.assertNotIn("tools", request)

    async def test_uses_configured_token_limit_and_flags_truncation(self):
        class CutCompletions:
            async def create(inner_self, **kwargs):
                self.payloads.append(kwargs)
                return SimpleNamespace(choices=[SimpleNamespace(
                    message=SimpleNamespace(content="def half("), finish_reason="length")])
        sys.modules["openai"].AsyncOpenAI = lambda **kw: SimpleNamespace(
            chat=SimpleNamespace(completions=CutCompletions()), close=self.fake_client_cls(**kw).close)
        with patch.object(cloud, "load_config", return_value={
                "enabled": True, "base_url": "https://example.com/v1/", "model": "m",
                "allow_subagents": True, "max_tokens": 4096}):
            result = await cloud.generate_code("Write a small Python utility function.")
        self.assertEqual(self.payloads[0]["max_tokens"], 4096)
        self.assertIn("Truncated", result)
        self.assertIn("/cloud tokens", result)

    async def test_cancel_sends_nothing(self):
        async def reject(task, source):
            return False
        cloud.set_approval_handler(reject)
        result = await cloud.generate_code("Write a small Python utility function.")
        self.assertIn("No data was sent", result)
        self.assertEqual(self.payloads, [])

    async def test_headless_without_explicit_opt_in_fails_closed(self):
        cloud.set_approval_handler(None)
        with patch.dict(os.environ, {"MAXEDCODE_CLOUD_AUTO_APPROVE": "0"}):
            result = await cloud.generate_code("Write a small Python utility function.")
        self.assertIn("No data was sent", result)
        self.assertEqual(self.payloads, [])

    async def test_autosend_skips_the_question_but_not_the_privacy_guard(self):
        async def never(task, source):
            raise AssertionError("autosend must not ask")
        cloud.set_approval_handler(never)
        cfg = {"enabled": True, "base_url": "https://example.com/v1/", "model": "m", "allow_subagents": True,
               "auto_approve": True}
        with patch.object(cloud, "load_config", return_value=cfg):
            result = await cloud.generate_code("Write a small Python utility function.")
            blocked = await cloud.generate_code("Log in with\npassword=hunter2")
        self.assertIn("Cloud draft", result)
        self.assertIn("privacy guard", blocked)
        self.assertEqual(len(self.payloads), 1)

    async def test_child_cloud_calls_can_be_disabled(self):
        with patch.object(cloud, "load_config", return_value={
            "enabled": True, "base_url": "https://example.com/v1/", "model": "test", "allow_subagents": False}):
            result = await cloud.generate_code("Write a small Python utility function.", source="subagent")
        self.assertIn("subagents is disabled", result)
        self.assertEqual(self.payloads, [])


class CloudAccountsTests(unittest.IsolatedAsyncioTestCase):
    """Many keys and providers: the agent picks the model, a limited key hands over to the next one."""

    CFG = {"enabled": True, "allow_subagents": True, "max_tokens": 1024, "notes": {"fast-1": "quick drafts"},
           "accounts": [{"id": "default", "label": "gemini", "base_url": "https://a.example/v1/", "model": "fast-1",
                         "models": ["fast-1"]},
                        {"id": "k2", "label": "groq", "base_url": "https://b.example/v1/", "model": "big-2",
                         "models": ["big-2", "fast-1"]}]}

    async def test_route_list_note_and_fallover(self):
        cfg = json.loads(json.dumps(self.CFG))
        self.assertEqual([a["id"] for a in cloud.route("fast-1", cfg)], ["default", "k2"])
        self.assertEqual([a["id"] for a in cloud.route("big-2", cfg)], ["k2"])
        self.assertEqual(cloud.route(None, cfg)[0]["use"], "fast-1")
        listing = cloud.catalog(cfg)
        self.assertIn("fast-1  [default]  via gemini, groq: quick drafts", listing)
        self.assertIn("big-2", listing)
        self.assertIn("web_search", listing)          # a model without a note asks the agent to look it up
        self.assertNotIn("example", listing.split("\n")[0] + "key")
        calls = []

        async def fake_ask(account, key, task, limit):
            calls.append(account["id"])
            return ("RateLimitError: 429 quota exceeded", True) if account["id"] == "default" else ("draft from k2", False)

        with patch.object(cloud, "load_config", return_value=cfg), patch.object(cloud, "get_api_key", return_value="k"),\
             patch.object(cloud, "_ask", fake_ask), patch.dict(os.environ, {"MAXEDCODE_CLOUD_AUTO_APPROVE": "1"}),\
             patch.object(cloud, "_APPROVAL_HANDLER", None):
            out = await cloud.run_tool({"task": "Write a function that adds two integers.", "model": "fast-1"})
        self.assertEqual(calls, ["default", "k2"])
        self.assertTrue(out.startswith("draft from k2"))
        self.assertEqual(cloud.provider_for_key("AIza" + "x" * 30), "gemini")
        self.assertEqual(cloud.provider_for_key("sk-ant-abc"), "anthropic")


class CloudHealthTests(unittest.IsolatedAsyncioTestCase):
    """The helper finds a model that answers by itself, and is out of the agent's tools while it is off."""

    CFG = {"enabled": True, "allow_subagents": True, "auto_approve": True, "max_tokens": 1024, "notes": {},
           "accounts": [{"id": "default", "label": "gemini", "base_url": "https://a.example/v1/", "model": "flash-3",
                         "models": ["flash-3", "pro-9", "flash-3-lite", "banana-image"]},
                        {"id": "k2", "label": "other", "base_url": "https://b.example/v1/", "model": "seek", "models": ["seek"]}]}

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cfg = json.loads(json.dumps(self.CFG))
        for p in (patch.object(cloud, "HEALTH_PATH", __import__("pathlib").Path(temp.name) / "health.json"),
                  patch.object(cloud, "load_config", side_effect=lambda: self.cfg),
                  patch.object(cloud, "get_api_key", return_value="k"),
                  patch.dict(os.environ, {"MAXEDCODE_CLOUD": ""})):
            p.start()
            self.addCleanup(p.stop)

    async def ask(self, answers, model=None):
        calls = []

        async def fake_ask(account, key, task, limit):
            calls.append(account["use"])
            why = answers.get(account["use"], "")
            return (why, True) if why else ("answer of " + account["use"], False)
        with patch.object(cloud, "_ask", fake_ask):
            out = await cloud.run_tool({"task": "Write a function that adds two integers.", "model": model})
        return calls, out

    async def test_a_model_that_does_not_answer_is_replaced_and_not_asked_again(self):
        busy = {"flash-3": "InternalServerError: 503 high demand"}
        calls, out = await self.ask(busy)
        self.assertEqual(calls, ["flash-3", "flash-3-lite"])        # the likest name of those never asked
        self.assertIn("answer of flash-3-lite", out)
        self.assertIn("503", out)
        calls, _ = await self.ask(busy)
        self.assertEqual(calls, ["flash-3-lite"])                   # no minute lost on the busy one
        with patch.object(cloud.time, "time", return_value=__import__("time").time() + cloud.PASSING + 5):
            self.assertEqual((await self.ask({}))[0], ["flash-3"])   # an overload passes

    async def test_a_refused_key_ends_its_models_and_all_dead_says_so(self):
        calls, out = await self.ask({m: "AuthenticationError: Error code: 401 - bad key" for m in ("flash-3", "pro-9", "flash-3-lite", "seek")})
        self.assertEqual(calls, ["flash-3", "seek"])
        self.assertTrue(out.startswith("Cloud API error"))
        self.assertIn("go on without it", out)

    async def test_check_tells_who_answers_and_the_list_shows_it(self):
        async def probe(url, model, key, timeout):
            return "Connection successful" if model == "flash-3-lite" else "Connection failed: E: 429 limit: 0"
        account = self.cfg["accounts"][0]
        with patch.object(cloud, "test_connection", probe):
            found = await cloud.check_account(account, "k")
        self.assertNotIn("banana-image", found)
        self.assertIn("1 of 3 models answer: flash-3-lite", cloud.check_report(account, found))
        listing = cloud.catalog()
        self.assertIn("flash-3-lite  [answers]", listing)
        self.assertIn("pro-9  [does not answer now]", listing)
        self.assertEqual(cloud.snapshot()["accounts"][0]["health"]["flash-3-lite"], "")
        self.assertIn("limit: 0", cloud.snapshot()["accounts"][0]["health"]["pro-9"])

    def test_off_takes_the_tool_and_its_hint_away(self):
        from maxedcode.tools.catalog import session_catalog
        from maxedcode.turn import loopguard
        names = lambda: [t["function"]["name"] for t in session_catalog()]
        self.assertIn("cloud_code", names())
        self.assertIn("cloud_code", loopguard.second_opinion())
        self.cfg["enabled"] = False
        self.assertNotIn("cloud_code", names())
        self.assertEqual(loopguard.second_opinion(), "")


class CloudWindowTests(unittest.TestCase):
    """Settings -> Cloud in the window and /cloud in the CLI change the same file through the same functions."""

    def test_a_refusal_says_the_providers_own_reason_and_goes_to_the_next_key(self):
        class Refused(Exception):
            def __init__(self, text, body):
                super().__init__(text)
                self.response = SimpleNamespace(json=lambda: body)
        gemini = Refused("Error code: 404", [{"error": {"code": 404, "message": "This model is no longer available, key k-1"}}])
        said = cloud._reason(gemini, "k-1")
        self.assertIn("no longer available, key [REDACTED]", said)
        self.assertEqual(cloud._reason(ValueError("bad"), "k-1"), "ValueError: bad")

    def test_a_long_model_list_is_kept_and_the_agent_sees_a_short_one(self):
        models = [f"vendor/model-{i:03}" for i in range(300)]
        cfg = {"enabled": True, "notes": {"vendor/model-299": "strong coder"},
               "accounts": [{"id": "a", "label": "openrouter", "base_url": "https://openrouter.ai/api/v1",
                             "model": "vendor/model-150", "models": models}]}
        text = cloud.catalog(cfg)
        self.assertIn("vendor/model-150  [default]", text)
        self.assertIn("vendor/model-299", text)
        self.assertIn(f"and {300 - cloud.MAX_LISTED} more", text)
        self.assertEqual(text.count("  via "), cloud.MAX_LISTED)

    def test_add_default_note_remove_and_no_key_in_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            base = __import__("pathlib").Path(temp)
            keys = {}
            # A run from tests AI sets MAXEDCODE_CLOUD=off, which empties the catalog checked here.
            with patch.dict(os.environ, {"MAXEDCODE_CLOUD": ""}), \
                    patch.object(cloud, "CONFIG_PATH", base / "cloud_config.json"), \
                    patch.object(cloud, "_store_key", side_effect=lambda k, aid=None: keys.__setitem__(aid or "default", k)), \
                    patch.object(cloud, "get_api_key", side_effect=lambda aid=None: keys.get(aid or "default", "")), \
                    patch.object(cloud, "fetch_models", return_value=["m-fast", "m-big", "text-embedding-1"]):
                cloud.apply_change({"do": "add", "key": "AIza" + "k" * 35})
                snap = cloud.apply_change({"do": "add", "provider": "groq", "key": "gsk_secret_value", "model": "m-big"})
                self.assertEqual([a["label"] for a in snap["accounts"]], ["gemini", "groq"])
                self.assertNotIn("gsk_secret_value", json.dumps(snap))
                self.assertNotIn("gsk_secret_value", (base / "cloud_config.json").read_text(encoding="utf-8"))
                second = snap["accounts"][1]["id"]
                snap = cloud.apply_change({"do": "default", "id": second})
                self.assertEqual((snap["accounts"][0]["label"], cloud.load_config()["model"]), ("groq", "m-big"))
                self.assertFalse(snap["enabled"] or cloud.offered())      # keys added, a default chosen: still off
                self.assertTrue(cloud.switch(True) and cloud.offered())
                cloud.apply_change({"do": "note", "model": "m-big", "note": "strong coder"})
                self.assertIn("m-big  [default]  via groq, gemini: strong coder", cloud.catalog())
                # another model of the second key: the default key stays the default one
                first = snap["accounts"][0]["id"]
                snap = cloud.apply_change({"do": "model", "id": snap["accounts"][1]["id"], "model": "m-fast"})
                self.assertEqual([(a["id"] == first, a["model"]) for a in snap["accounts"]], [(True, "m-big"), (False, "m-fast")])
                self.assertEqual(cloud.load_config()["model"], "m-big")
                snap = cloud.apply_change({"do": "remove", "id": second})
                self.assertEqual([a["label"] for a in snap["accounts"]], ["gemini"])


if __name__ == "__main__":
    unittest.main()
