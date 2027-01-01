"""CLAUDE.md / AGENTS.md: what of them reaches the model, where notes go, path rules, /init."""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("AGENT_HOME", tempfile.mkdtemp(prefix="maxedcode-instructions-"))

from maxedcode.knowledge import memory   # noqa: E402
from maxedcode.settings import config   # noqa: E402
from maxedcode.turn import headless, state   # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="maxedcode-instr-test-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "p"
        self.root.mkdir()
        for name, value in (("MEM_DIR", Path(tmp.name) / "mem"), ("HOME", Path(tmp.name) / "home"), ("MEMORY_CHARS", 0)):
            p = patch.object(memory, name, value)
            p.start()
            self.addCleanup(p.stop)

    def put(self, name, text, encoding="utf-8"):
        f = self.root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding=encoding)
        return f


class LoadTests(Base):
    LONG = "".join(f"## Part {i}\n" + f"rule {i}\n" * 300 for i in range(20)) + "## The end\nlast rule\n"

    def test_a_long_file_is_whole_in_a_big_window(self):
        self.put("CLAUDE.md", self.LONG)
        self.assertGreater(len(self.LONG), 30_000)
        with patch.object(config, "CTX_WINDOW", 131072):
            self.assertIn("last rule", memory.text(self.root))

    def test_what_a_small_window_has_no_room_for_is_named_once(self):
        f = self.put("CLAUDE.md", self.LONG)
        self.put("CLAUDE.local.md", "mine")
        with patch.object(config, "CTX_WINDOW", 32768):
            text = memory.text(self.root)
        self.assertLess(len(text), 32_000)
        note = next(x for x in text.splitlines() if x.startswith("…["))
        self.assertIn("Part 19; The end", note)
        self.assertIn(f"of {len(self.LONG.strip())} characters", note)
        self.assertIn(f"read_file {f}", note)
        self.assertEqual(text.count("…["), 1)
        self.assertIn("mine", text)              # the personal file keeps its place

    def test_the_personal_file_comes_after_the_shared_one(self):
        self.put("CLAUDE.md", "SHARED")
        self.put("CLAUDE.local.md", "LOCAL")
        text = memory.text(self.root)
        self.assertLess(text.index("SHARED"), text.index("LOCAL"))
        self.assertEqual(text.count("LOCAL"), 1)

    def test_encodings_of_windows_programs(self):
        self.put("docs/r.md", "IMPORTED")
        self.put("CLAUDE.md", "@docs/r.md\n", "utf-8-sig")
        self.assertIn("IMPORTED", memory.text(self.root))
        self.put("CLAUDE.md", "правило один", "utf-16")
        self.assertIn("правило один", memory.text(self.root))
        self.put("MEMORY.md", "first", "utf-16")
        memory.note("second", cwd=self.root)
        self.assertIn("second", (self.root / "MEMORY.md").read_text(encoding="utf-16"))

    def test_imports_inside_a_line_and_not_in_code(self):
        self.put("docs/r.md", "IMPORTED")
        self.put("CLAUDE.md", "See @docs/r.md, please. Mail a@docs/r.md\n```ts\n@Component({\n```\n@dataclass\n`@docs/x.md`\n@docs/none.md")
        text = memory.text(self.root)
        self.assertEqual(text.count("IMPORTED"), 1)
        self.assertEqual(re.findall(r"(\S+)  \[import skipped: (.+?)\]", text), [("@docs/none.md", "no file")])

    def test_an_import_never_opens_secrets(self):
        self.put(".env", "KEY=secret-value")
        self.put("CLAUDE.md", "@.env")
        self.assertNotIn("secret-value", memory.text(self.root))

    def test_dot_claude_file_speaks_for_the_project(self):
        self.put(".claude/CLAUDE.md", "DOT")
        text = memory.text(self.root)
        self.assertIn("DOT", text)
        self.assertIn(f"applies to work under {self.root})", text)

    def test_notes_are_read_after_an_instruction_file_appears(self):
        memory.note("the door is blue", cwd=self.root)
        self.assertIn("the door is blue", memory.text(self.root))
        self.put("CLAUDE.md", "rules")
        self.assertIn("the door is blue", memory.text(self.root))
        self.assertIn("rules", memory.text(self.root))

    def test_a_note_never_goes_into_the_project_s_instructions(self):
        self.put(".git/HEAD", "")
        self.put("CLAUDE.md", "rules")
        self.put("src/a.py", "")
        before = sorted(self.root.rglob("*"))
        memory.note("prefers tabs", cwd=self.root)
        self.assertEqual((self.root / "CLAUDE.md").read_text(encoding="utf-8"), "rules")
        self.assertEqual(sorted(self.root.rglob("*")), before)
        self.assertIn("prefers tabs", memory.text(self.root))
        self.assertIn("prefers tabs", memory.text(self.root / "src"))     # started in a subfolder of the repository
        self.assertNotIn("prefers tabs", memory.text(self.root.parent))

    def test_a_project_s_own_memory_index_is_used(self):
        f = self.put(".maxedcode/memory.md", "index")
        memory.note("prefers tabs", cwd=self.root)
        self.assertIn("prefers tabs", f.read_text(encoding="utf-8"))

    def test_another_project_gives_its_rules_when_touched(self):
        (self.root / "chat").mkdir()
        self.put("other/.git/HEAD", "")
        self.put("other/AGENTS.md", "OTHER")
        self.put("other/vendor/x/AGENTS.md", "VENDOR")
        self.put("other/src/a.py", "")
        self.put("other/vendor/x/b.c", "")
        docs = lambda p: [b for _f, b in memory.docs_for(self.root / p, self.root / "chat")]   # noqa: E731
        self.assertEqual(docs("other/src/a.py"), ["OTHER"])
        self.assertEqual(docs("other"), ["OTHER"])
        self.assertEqual(docs("other/vendor/x/b.c"), [])
        self.assertEqual(docs("none/src/a.py"), [])


class ChangeTests(Base):
    def test_a_changed_long_file_is_not_replaced_by_its_beginning(self):
        block = memory.updated_block(self.put("CLAUDE.md", "rule\n" * 5000))
        self.assertNotIn("instead of", block)
        self.assertLess(len(block), 500)

    def test_a_change_is_told_once_per_conversation(self):
        env = {"role": "user", "content": "<env>\nday\n</env>"}
        mem = lambda t: [{"role": "system", "content": f"# Memory\nN\n\n## Memory (project: p)\n{t}"}, env]   # noqa: E731
        history = [{"role": "user", "content": "x" * 5000}]
        prefix, note = memory.resume_prefix(mem("old"), mem("new"), history)
        self.assertIn("new", note)
        history.append({"role": "user", "content": note + "go on"})
        self.assertEqual(memory.resume_prefix(mem("old"), mem("new"), history), (mem("old"), ""))
        self.assertIn("newer", memory.resume_prefix(mem("old"), mem("newer"), history)[1])


class RuleTests(Base):
    def test_globs(self):
        for pattern, path, hit in (
                ("src/**/*.ts", "src/a.ts", True), ("src/**/*.ts", "src/x/y/a.ts", True), ("**/*.{ts,tsx}", "a/b.tsx", True),
                ("{src,lib}/**", "lib/a.py", True), ("*.ts", "src/a.ts", True), ("*.ts", "src/a.tsx", False),
                ("*.py", "a.pyc", False), ("src/*.ts", "src/x/a.ts", False), ("src/api", "src/api/a.py", True),
                ("src/api/", "src/api/a.py", True), ("config.py", "my_config.py", False), ("app/[id]/page.tsx", "app/[id]/page.tsx", True),
                ("tests/*.py", "python tests/a.py -v", True), ("a.b", "axb", False)):
            with self.subTest(pattern=pattern, path=path):
                self.assertEqual(bool(memory.glob_re(pattern).search(path)), hit)

    def test_ways_to_write_paths_and_both_folders(self):
        for i, paths in enumerate(("'*.ts', \"*.{js,jsx}\"", '["*.ts", "*.jsx"]', "\n  - '*.ts'\n  - \"*.jsx\"")):
            self.put(f".{'claude' if i else 'maxedcode'}/rules/r{i}.md", f"---\npaths: {paths}\n---\nB{i}")
        for name, want in (("a.ts", ["B0", "B1", "B2"]), ("a.jsx", ["B0", "B1", "B2"]), ("a.css", [])):
            self.assertEqual(sorted(b for _f, b in memory.rules_for(str(self.root / name), self.root)), want)


class InitTests(unittest.TestCase):
    def test_one_prompt_everywhere(self):
        self.assertEqual(headless.expand_command("/init"), state.INIT_PROMPT)
        ts = Path(__file__).resolve().parents[2] / "ui/src/app/chat/commands/constants/command-prompts.ts"
        if ts.is_file():
            body = ts.read_text(encoding="utf-8").split("INIT_PROMPT =", 1)[1]
            self.assertEqual("".join(re.findall(r"'([^']*)'", body)), state.INIT_PROMPT)


class TerminalInitTests(unittest.IsolatedAsyncioTestCase):
    async def test_init_is_a_turn_and_keeps_the_conversation(self):
        from maxedcode.tui.app import AgentApp
        app, seen = AgentApp(), []

        async def turn(text, shown=None, retract=None):
            seen.append((text, shown))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            app.msgs.append({"role": "user", "content": "EARLIER"})
            with patch.object(app, "turn", turn):
                await app.run_worker(app.command("/init")).wait()
            self.assertEqual(seen, [(state.INIT_PROMPT, "/init")])
            self.assertEqual(app.msgs[-1]["content"], "EARLIER")


if __name__ == "__main__":
    unittest.main()
