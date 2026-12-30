"""Reasoning levels are the model's own, whatever server runs it: how each server says them (Basalt, OpenRouter, Claude,
LM Studio, Ollama, llama.cpp, Strata by its chat template), the name table, a refusal that names them, the closest level."""
import asyncio
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from maxedcode.models import efforts, request_compat  # noqa: E402
from maxedcode.settings import config  # noqa: E402

QWEN4 = """{%- if reasoning_effort is not none and reasoning_effort not in ('xhigh', 'high', 'low', 'off') -%}
{{- raise_exception('Unexpected reasoning effort') -}}{%- endif -%}{%- if enable_thinking is none -%}{%- endif -%}"""
QWEN38 = """{%- set resolved_reasoning_effort = reasoning_effort|default('xhigh') %}
{%- if resolved_reasoning_effort not in ('xhigh', 'medium', 'low') %}{%- endif %}{%- if enable_thinking is defined %}{%- endif %}"""
DEEPSEEK = """{%- if reasoning_effort == "none" -%}{%- endif -%}
{%- set effort_map = {"none": 75, "minimal": 50, "low": 50, "medium": 75, "high": 75, "xhigh": 75, "max": 100} -%}
{%- if reasoning_effort in effort_map -%}{%- endif -%}"""
GLM = "{%- set e = reasoning_effort if reasoning_effort is defined and reasoning_effort in ['low', 'high'] else 'max' -%}"


class Server:
    """A model server that answers the given paths; `seen` holds the POST bodies."""

    def __init__(self, routes):
        seen = self.seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _do(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if body:
                    seen.append(json.loads(body))
                got = routes.get(self.path.split("?")[0])
                data = json.dumps(got if got is not None else {"error": "not found"}).encode()
                self.send_response(200 if got is not None else 404)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            do_GET = do_POST = _do
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.base = f"http://127.0.0.1:{self.srv.server_port}/v1"

    def __enter__(self):
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *a):
        self.srv.shutdown()
        self.srv.server_close()


def models(*entries):
    return {"object": "list", "data": list(entries)}


class Home(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        saved = (config.BASE_URL, config.MODEL, config.SERVER_KIND, config.SERVER_EFFORTS, config._EFFORTS_FOR, config._ANNOUNCED)

        def back():
            (config.BASE_URL, config.MODEL, config.SERVER_KIND, config.SERVER_EFFORTS, config._EFFORTS_FOR, config._ANNOUNCED) = saved
        self.addCleanup(back)
        for p in (mock.patch.object(config, "HOME", Path(tmp.name)), mock.patch.dict(request_compat._LEARNED, clear=True),
                  mock.patch.dict(os.environ)):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("MAXEDCODE_OFFLINE", None)

    def use(self, base, model, kind=""):
        config.BASE_URL, config.MODEL, config.SERVER_KIND = base, model, kind
        return config.detect_server_efforts()


class ServersSayIt(Home):
    def test_basalt_and_the_request_that_follows(self):
        with Server({"/v1/models": models({"id": "Qwen4-35B-A3B", "reasoning": {"supported_efforts": ["xhigh", "high", "low", "none"]}})}) as s:
            self.assertEqual(self.use(s.base, "Qwen4-35B-A3B", "basalt"), ["off", "low", "high", "xhigh", "ultra"])
        self.assertEqual(config.effort_body("medium"), {"reasoning_effort": "high"})     # its template raises on medium
        self.assertEqual(config.shown_effort("medium"), "high")
        self.assertEqual(config.effort_body("max"), {"reasoning_effort": "xhigh"})
        self.assertEqual(config.wire_effort("ultra"), "xhigh")
        self.assertFalse(config.known_effort("max"))
        self.assertFalse(config.known_effort("medium"))

    def test_lm_studio(self):
        routes = {"/api/v1/models": {"models": [
            {"key": "a", "capabilities": {"reasoning": {"allowed_options": ["low", "medium", "high"], "default": "medium"}}},
            {"key": "b", "loaded_instances": [{"id": "b:2"}], "capabilities": {"reasoning": {"allowed_options": ["off", "on"]}}},
            {"key": "c", "capabilities": {}}]}}
        with Server(routes) as s:
            self.assertEqual(self.use(s.base, "a", "lmstudio"), ["low", "medium", "high", "ultra"])
            self.assertEqual(config.wire_effort("off"), "low")                  # this model always thinks
            self.assertEqual(self.use(s.base, "b:2", "lmstudio"), ["off", "on", "ultra"])
            self.assertEqual(config.effort_body("high"), {})                     # on: no level is sent
            self.assertEqual(config.effort_body("off")["reasoning_effort"], "none")
            self.assertEqual(self.use(s.base, "c", "lmstudio"), list(config.FALLBACK_EFFORTS))   # not another model's

    def test_ollama(self):
        with Server({"/api/show": {"thinking": {"values": [False, "low", "high", "max"], "default": "high"}}}) as s:
            self.assertEqual(self.use(s.base, "ds", "ollama"), ["off", "low", "high", "max", "ultra"])
            self.assertEqual(s.seen[-1], {"model": "ds"})
        with Server({"/api/show": {"thinking": {"values": [False], "default": False}}}) as s:
            self.assertEqual(self.use(s.base, "plain", "ollama"), ["off"])       # no thinking at all
            self.assertEqual(config.wire_effort("high"), "none")

    def test_llama_cpp_and_strata(self):
        caps = {"/v1/models": models({"id": "m"}), "/props": {"chat_template": "{{ enable_thinking }}",
                "chat_template_caps": {"reasoning_effort_levels": ["low", "medium", "xhigh"]}}}
        with Server(caps) as s:
            self.assertEqual(self.use(s.base, "m", "llamacpp"), ["off", "low", "medium", "xhigh", "ultra"])
        with Server({"/v1/models": models({"id": "m"}), "/props": {"chat_template": QWEN38, "chat_template_caps": {}}}) as s:
            self.assertEqual(self.use(s.base, "m", "strata"), ["off", "low", "medium", "xhigh", "ultra"])
        self.assertEqual(config.wire_effort("high"), "xhigh")                    # its template raises on high

    def test_claude_list(self):
        yes, no = {"supported": True}, {"supported": False}
        m = {"id": "c", "capabilities": {"effort": {"supported": True, "low": yes, "medium": yes, "high": yes, "xhigh": None, "max": no},
                                         "thinking": {"supported": True, "types": {"disabled": yes}}}}
        self.assertEqual(efforts.from_entry(m), ["none", "low", "medium", "high"])

    def test_nobody_says(self):
        with Server({"/v1/models": models({"id": "mystery"})}) as s:
            levels = self.use(s.base, "mystery")
            self.assertNotIn("max", levels)
            self.assertNotIn("xhigh", levels)
            self.assertEqual(config.wire_effort("medium"), "medium")
            self.assertTrue(config.known_effort("max"))                          # may be typed, is not offered
            self.assertEqual(self.use(s.base, "Qwen/Qwen4-35B-A3B"), ["off", "low", "high", "xhigh", "ultra"])   # by its name

    def test_another_model_is_asked_again(self):
        with Server({"/v1/models": models({"id": "a", "efforts": ["low", "high"]}, {"id": "b", "efforts": ["none", "max"]})}) as s:
            self.use(s.base, "a")
            config.MODEL = "b"
            self.assertEqual(config.server_efforts(), ["off", "max", "ultra"])


class Templates(unittest.TestCase):
    def test_words_of_real_templates(self):
        for text, want in ((QWEN4, "none low high xhigh"), (QWEN38, "none low medium xhigh"), (DEEPSEEK, "none low high max"),
                           (GLM, "low high max"), ("{% if enable_thinking %}<think>{% endif %}", "none on"),
                           ("{{ messages[0].content }}", "none")):
            self.assertEqual(efforts.from_template(text), want.split())

    def test_unknown_stays_unknown(self):
        self.assertIsNone(efforts.from_template("{{ 'Reasoning: ' + reasoning_effort }}"))     # any word goes in
        self.assertIsNone(efforts.from_template("<think>{{ x }}"))
        self.assertIsNone(efforts.from_template(None))
        self.assertIsNone(efforts.from_template("{# reasoning_effort in ('low', 'high') #}{{ reasoning_effort }}"))

    def test_fit(self):
        for want, have, got in (("medium", "none low high xhigh", "high"), ("high", "none low medium xhigh", "xhigh"),
                                ("max", "none low high", "high"), ("none", "low high", "low"), ("low", "none on", "on"),
                                ("high", "none", "none"), ("own-word", "low high", "own-word"), ("low", "low high", "low")):
            self.assertEqual(efforts.fit(want, have.split()), got, (want, have))


class Refusal(Home):
    def run_client(self, answer, effort, status):
        sent = []

        async def create(**kw):
            sent.append(kw)
            if kw["extra_body"].get("reasoning_effort") == effort:
                raise type("E", (Exception,), {"status_code": status, "body": None})(answer)
            return "ok"
        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        request_compat.adapt_client(client)
        self.assertEqual(asyncio.run(client.chat.completions.create(model=config.MODEL, messages=[], temperature=0.5,
                                                                    extra_body=config.effort_body(effort))), "ok")
        return sent

    def test_a_named_list_is_learned(self):
        config.BASE_URL, config.MODEL, config.SERVER_KIND = "http://127.0.0.1:9/v1", "mystery", ""
        for status in (400, 500):
            request_compat._LEARNED.clear()
            (config.HOME / "request_fields.json").unlink(missing_ok=True)
            config.detect_server_efforts()
            sent = self.run_client("Invalid value: 'medium'. Supported reasoning_effort values are: 'low', 'high' and 'xhigh'.", "medium", status)
            self.assertEqual([k["extra_body"]["reasoning_effort"] for k in sent], ["medium", "high"])
            self.assertEqual(sent[-1]["temperature"], 0.5)                       # nothing else is dropped
            self.assertEqual(config.server_efforts(), ["off", "low", "high", "xhigh", "ultra"])   # the menus follow
            request_compat._LEARNED.clear()                                      # a later run reads the file
            self.assertEqual(efforts.detect(config.BASE_URL, "", "mystery"), ["none", "low", "high", "xhigh"])

    def test_thinking_that_cannot_be_off(self):
        config.BASE_URL, config.MODEL, config.SERVER_KIND = "http://127.0.0.1:9/v1", "mystery", ""
        config.detect_server_efforts()
        sent = []

        async def create(**kw):
            sent.append(kw["extra_body"])
            if kw["extra_body"].get("reasoning_effort") == "none":
                raise type("E", (Exception,), {"status_code": 400})("reasoning_effort: 'none' is not supported, use low, medium or high")
            return "ok"
        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        request_compat.adapt_client(client)
        asyncio.run(client.chat.completions.create(model="mystery", messages=[], extra_body=config.effort_body("off")))
        self.assertEqual(sent[-1], {"reasoning_effort": "low"})

    def test_other_errors_say_nothing_about_levels(self):
        for text in ("max_tokens is too high", "Function tools with reasoning_effort are not supported, set reasoning_effort to 'none'",
                     "unsupported parameter: reasoning_effort"):
            self.assertIsNone(efforts.from_error(text, "high"), text)


if __name__ == "__main__":
    unittest.main()
