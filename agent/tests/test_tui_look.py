"""The terminal's look: one palette (tui/look.py), /help in columns, tool cards without raw JSON, the "/" list on one line."""
import asyncio
import os
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

_HOME = tempfile.TemporaryDirectory(prefix="maxedcode-look-tests-")
os.environ["AGENT_HOME"] = _HOME.name

from rich.console import Console                                      # noqa: E402
from maxedcode.tui import app as app_module, look                     # noqa: E402
from maxedcode.tui.widgets import Card, told                          # noqa: E402

TUI = Path(app_module.__file__).parent


def drawn(what, width=90):
    console = Console(width=width, record=True, file=open(os.devnull, "w", encoding="utf-8"))
    console.print(what)
    return console.export_text()


class PaletteTests(unittest.TestCase):
    def test_every_grey_is_neutral(self):
        """A bluish grey beside the black is what made the terminal look put together from parts."""
        for file in ("app.py", "aside.py", "screens.py", "widgets.py", "links.py", "look.py"):
            for colour in set(re.findall(r"#[0-9a-fA-F]{6}\b", (TUI / file).read_text(encoding="utf-8"))):
                r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
                self.assertFalse(3 < b - r < 24 and 0 <= g - r < 16, f"{file}: {colour} is a bluish grey")

    def test_code_and_tables_have_our_colours(self):
        console = Console(width=80, force_terminal=True, color_system="truecolor", record=True, file=open(os.devnull, "w", encoding="utf-8"))
        console.push_theme(look.MARKDOWN)
        console.print(look.markdown("`x`\n\n```python\nif a:\n    pass\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"))
        page = console.export_html(inline_styles=True)
        self.assertIn("#e08c6f", page)                   # a keyword
        self.assertNotIn("#272822", page)                # monokai's background
        self.assertNotIn("#008080", page)                # rich's cyan


class HelpTests(unittest.TestCase):
    def test_a_long_line_wraps_inside_its_column(self):
        lines = drawn(app_module.help_view(), 80).splitlines()
        at = next(line for line in lines if "/help" in line).index("Help")
        for line in lines:
            if line.startswith("    "):                  # the rest of a wrapped line
                self.assertGreaterEqual(len(line) - len(line.lstrip()), at, line)

    def test_what_is_copied_has_every_command_and_key(self):
        text = app_module.help_text().plain
        for name in [*app_module.CMDS, "Shift+Tab", "Esc"]:
            self.assertIn(name, text)


class CardTests(unittest.TestCase):
    def test_arguments_read_as_people_say_them(self):
        here = os.getcwd()
        self.assertEqual(told({"path": os.path.join(here, "src", "a.py")}), os.path.join("src", "a.py"))
        self.assertEqual(told({"pattern": "add_item", "path": here}), "add_item")
        self.assertEqual(told({"pattern": "add_item", "path": os.path.join(here, "src")}), "add_item  in  src")
        self.assertEqual(told({"name": "commit", "limit": 5, "empty": ""}), "name: commit · limit: 5")
        self.assertEqual(told({}), "")

    def test_no_raw_json_on_a_card(self):
        self.assertNotIn("{", Card("read_file", {"path": "src/a.py", "start": 1})._sel_text)
        self.assertIn("no arguments", Card("bg_output", {})._sel_text)
        Card("patch", {"path": 5, "blocks": [{"old_text": 1}]})      # malformed arguments: no crash


class SideAnswerTests(unittest.IsolatedAsyncioTestCase):
    """/btw: a panel between the chat and the input, neither of them covered."""

    async def test_the_answer_grows_in_its_panel_and_esc_closes_only_it(self):
        app, go = app_module.AgentApp(), asyncio.Event()

        class Stream:
            closed = False

            async def __aiter__(self):
                yield piece(model_extra={"reasoning_content": "they ask why"}, content=None)
                await go.wait()
                yield piece(model_extra={}, content="Because.")

            async def aclose(self):
                Stream.closed = True

        def piece(**delta):
            return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(**delta))])

        async def create(**kw):
            return Stream()

        async with app.run_test(size=(100, 32)) as pilot:
            app.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
            app.show_home(False)
            app.busy, app._btw_ready = "Thinking…", False           # a step of the turn runs
            app._last_kw = {"model": "m", "messages": [], "tools": [], "extra_body": {}}
            await app.btw("why?")
            await pilot.pause()
            panel = app.side_answers()[-1]
            self.assertIn("Waiting", panel.status)
            self.assertEqual(len(app.screen_stack), 1)                # no window over the chat
            app._btw_ready = True
            app.btw_kick()
            await pilot.pause(0.1)
            self.assertTrue(panel._reasoning.display and not panel._reasoning.collapsed)
            await pilot.press("h", "i")                               # the input is free meanwhile
            self.assertEqual(app.query_one("#inp").text, "hi")
            self.assertLessEqual(panel.region.bottom, app.query_one("#inp").region.y)
            self.assertLessEqual(app.chat.region.bottom, panel.region.y)
            go.set()
            await pilot.pause(0.1)
            self.assertEqual((panel.think, panel.text, panel.done), ("they ask why", "Because.", True))
            self.assertTrue(panel._reasoning.collapsed)
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual((app.side_answers(), app.query_one("#aside").display), ([], False))
            self.assertEqual((app.busy, app.query_one("#inp").text), ("Thinking…", "hi"))      # the turn goes on

            go.clear()                                                # closed before the end: stopped on the server too
            Stream.closed = False
            await app.btw("again?")
            await pilot.pause(0.1)
            await pilot.press("escape")
            await pilot.pause(0.1)
            self.assertTrue(Stream.closed)
            app.busy = None


class SlashListTests(unittest.IsolatedAsyncioTestCase):
    async def test_each_command_is_one_line(self):
        app = app_module.AgentApp()
        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.press("/", "m")
            await pilot.pause(0.2)
            commands = app.query_one("#slash")
            self.assertGreater(commands.option_count, 2)
            self.assertEqual(commands.virtual_size.height, commands.option_count)
            self.assertEqual(app.theme, look.THEME.name)

    async def test_enter_on_a_suggestion_writes_it_and_the_next_one_sends(self):
        app, sent = app_module.AgentApp(), []

        async def command(text):
            sent.append(text)
        app.command = command
        async with app.run_test(size=(80, 30)) as pilot:
            prompt = app.query_one(app_module.Prompt)
            await pilot.press("/", "e", "f")
            await pilot.pause(0.2)
            await pilot.press("enter")
            await pilot.pause(0.2)
            self.assertEqual((prompt.text, sent), ("/effort ", []))
            self.assertFalse(app.slash_open())
            await pilot.press("l", "o", "w", "enter")
            await pilot.pause(0.2)
            self.assertEqual((prompt.text, sent), ("", ["/effort low"]))
            await pilot.press(*"/undo")                 # typed in full: nothing to complete
            await pilot.pause(0.2)
            await pilot.press("enter")
            await pilot.pause(0.2)
            self.assertEqual((prompt.text, sent[1:]), ("", ["/undo"]))


if __name__ == "__main__":
    unittest.main()
