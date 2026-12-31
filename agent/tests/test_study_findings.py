"""Defects found on 2026-12-30 while maxedcode was compared with other agents, each with the input that showed it."""
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from maxedcode.knowledge import memory, repo_map
from maxedcode.shelltool import NAME as SHELL
from maxedcode.tools import catalog, fs, tool_validation as tv
from maxedcode.tools.schemas import BUILTIN
from maxedcode.turn.loopguard import LoopGuard, VERIFY_BLOCK_AT


class Guard(unittest.TestCase):
    def after_edit(self):
        g = LoopGuard()
        g.after("edit_file", {"path": "a.js", "old_text": "a", "new_text": "b"}, "OK, edited a.js.", True)
        for i in range(VERIFY_BLOCK_AT - 1):
            self.assertIsNone(g.before(SHELL, {"command": f"node check{'x' * i}.js"}))
            g.after(SHELL, {"command": f"node check{'x' * i}.js"}, f"Error: Cannot find module {'y' * i}", False)
        return g

    def test_an_install_is_not_one_check_too_many(self):
        g = self.after_edit()
        self.assertIn("Blocked", g.before(SHELL, {"command": "Get-ChildItem node_modules"}))
        install = {"command": "cd app; npm install --no-audit 2>&1 | Select-Object -Last 5"}
        self.assertIsNone(g.before(SHELL, install))
        g.after(SHELL, install, "added 578 packages", True)
        self.assertIsNone(g.before(SHELL, {"command": "npx jest --ci"}))

    def test_a_failed_edit_is_not_repeated_word_for_word(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "a.py")
            f.write_text("x = 1\n", encoding="utf-8")
            g, a = LoopGuard(), {"path": str(f), "old_text": "y = 1", "new_text": "y = 2"}
            self.assertIsNone(g.before("edit_file", a))
            g.after("edit_file", a, "Error: old_text found 0 times", False)
            self.assertIn("NOT run", g.before("edit_file", a))
            self.assertIsNone(g.before("edit_file", {**a, "old_text": "x = 1"}))
            f.write_text("y = 1\n\n", encoding="utf-8")            # the file changed: the same call may work now
            self.assertIsNone(g.before("edit_file", a))

    def test_the_third_failed_edit_of_a_file_is_said(self):
        g = LoopGuard()
        said = [g.after("patch", {"path": "a.py", "blocks": [{"old_text": str(i), "new_text": ""}]}, "Error: no match", False) for i in range(3)]
        self.assertEqual([("failed in a row" in s) for s in said], [False, False, True])


class Edits(unittest.TestCase):
    def fixed(self, text, old, new):
        got = fs.tolerant_match(text, old, new)
        self.assertIsNotNone(got)
        return text.replace(got[0], got[1], 1)

    def test_tabs_stay_tabs(self):
        text = "func a() {\n\tif x {\n\t\tfoo()\n\t}\n}\n"
        got = self.fixed(text, "    if x {\n        foo()\n    }", "    if x {\n        foo()\n        if y {\n            bar()\n        }\n    }")
        self.assertEqual(got, "func a() {\n\tif x {\n\t\tfoo()\n\t\tif y {\n\t\t\tbar()\n\t\t}\n\t}\n}\n")

    def test_yaml_keys_that_were_right_do_not_move(self):
        text = "services:\n  web: \n    image: a\n    port: 1\n"
        got = self.fixed(text, "web:\n    image: a", "web:\n    image: b\n    restart: always")
        self.assertEqual(got, "services:\n  web:\n    image: b\n    restart: always\n    port: 1\n")

    def test_a_uniform_shift_still_works(self):
        text = "class A:\n    def f(self):\n        return 1\n"
        got = self.fixed(text, "def f(self):\n    return 1", "def f(self):\n    if x:\n        return 2\n    return 1")
        self.assertEqual(got, "class A:\n    def f(self):\n        if x:\n            return 2\n        return 1\n")

    def test_the_hint_names_the_missing_character(self):
        hint = fs._fuzzy_hint("total = sum(int(x) for x in rows", "a = 1\ntotal = sum(int(x) for x in rows)\nb = 2\n")
        self.assertIn("line 2, column 33: the file has ')', your old_text has nothing", hint)

    def test_a_python_file_with_a_bom_is_not_broken(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "a.py")
            f.write_text("def go():\n    return 1\n", encoding="utf-8-sig")
            self.assertNotIn("FAILED", fs._python_check(str(f)))
            self.assertNotIn("SyntaxError", str(repo_map._parse_symbols(f)))


class Arguments(unittest.TestCase):
    def patch_args(self, blocks):
        return tv.normalize_tool_arguments("patch", {"path": "a.py", "blocks": blocks}, BUILTIN)[0]

    def test_a_list_sent_as_slightly_broken_text_is_read(self):
        good = '[{"old_text": "a", "new_text": "b"}]'
        for text in (good + "</parameter>", good[:-1], good[:-1] + ",]"):
            self.assertEqual(self.patch_args(text)["blocks"], [{"old_text": "a", "new_text": "b"}], text)

    def test_a_text_that_cannot_be_read_says_where_it_breaks(self):
        args = self.patch_args('[{"old_text": "a", "new_text": "b')
        self.assertIsInstance(args["blocks"], str)               # cut inside a text: never applied as half an edit
        self.assertIn("breaks at character", tv.validate_tool_arguments("patch", args, BUILTIN))

    @unittest.skipIf(os.name != "nt", "Windows variables")
    def test_temp_in_a_path_is_the_temp_folder(self):
        for p in ("%TEMP%\\check.py", "$env:TEMP\\check.py", "${env:TEMP}/check.py"):
            self.assertEqual(tv._normalize_path(p).lower(), os.path.join(os.environ["TEMP"], "check.py").lower(), p)

    def test_descriptions_are_not_cut_at_eg(self):
        for spec in catalog.builtin_catalog():
            for name, prop in spec["function"]["parameters"].get("properties", {}).items():
                self.assertFalse(str(prop.get("description") or "").endswith(("e.g", "i.e")), (spec["function"]["name"], name))


class PyRun(unittest.IsolatedAsyncioTestCase):
    async def test_a_snippet_can_import_a_module_of_the_project(self):
        from maxedcode.tools import runners
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as d:
            Path(d, "mxshop.py").write_text("PRICE = 41 + 1\n", encoding="utf-8")
            os.chdir(d)
            try:
                self.assertIn("42", await runners._run_py("import mxshop\nprint(mxshop.PRICE)"))
            finally:
                os.chdir(old)


class Memory(unittest.TestCase):
    def test_a_global_note_goes_to_the_global_memory(self):
        with tempfile.TemporaryDirectory() as d, patch.object(memory, "MEM_DIR", Path(d, "memory")):
            work = Path(d, "work")
            work.mkdir()
            memory.note("likes short answers", "user", scope="global", cwd=str(work))
            self.assertIn("likes short answers", Path(d, "memory", "MEMORY.md").read_text(encoding="utf-8"))
            memory.note("tests run with make", "project", cwd=str(work))
            self.assertNotIn("make", Path(d, "memory", "MEMORY.md").read_text(encoding="utf-8"))


class WindowServer(unittest.TestCase):
    def setUp(self):
        from maxedcode.webapp import server
        self.mod = server
        self.srv = server.Server(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.base = f"http://127.0.0.1:{self.srv.server_port}"

    def status(self, path, data=None, **headers):
        req = urllib.request.Request(self.base + path, data=data, headers={"Cookie": f"{self.mod.COOKIE}={self.mod.TOKEN}", **headers})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_another_page_on_this_pc_is_refused(self):
        self.assertEqual(self.status("/api/ping"), 200)
        self.assertEqual(self.status("/api/ping", Origin=self.base), 200)
        self.assertEqual(self.status("/api/ping", **{"Sec-Fetch-Site": "same-origin"}), 200)
        self.assertEqual(self.status("/api/ping", **{"Sec-Fetch-Site": "same-site"}), 403)
        self.assertEqual(self.status("/api/turn", data=b'{"prompt": "x"}', Origin="http://127.0.0.1:5173"), 403)

    def test_a_rename_keeps_a_history_with_a_lone_surrogate(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "s.json")
            f.write_text(json.dumps({"id": "s", "msgs": [{"role": "user", "content": "\ud83d"}]}), encoding="utf-8")
            with patch.object(self.mod.util, "session_path", lambda *a: f):
                self.mod.rename("s", d, "New name")
            self.assertEqual(json.loads(f.read_text(encoding="utf-8"))["title"], "New name")


if __name__ == "__main__":
    unittest.main()
