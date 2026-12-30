"""Desktop control (tools/computer.py): what the model sees of a window, what it may not touch. No real input is sent."""
import asyncio
import os
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maxedcode.settings import config
from maxedcode.tools import permissions
from maxedcode.tools import computer as c
from maxedcode.tools.catalog import session_catalog
from maxedcode.tools.schemas import BUILTIN

SPEC = next(x["function"] for x in BUILTIN if x["function"]["name"] == "computer")
BOX = [0, 0, 100, 20]


def item(t, n="", v="", **k):
    return {"t": t, "n": n, "v": v, "r": BOX, "e": True, "p": False, **k}


class Window(unittest.TestCase):
    def test_controls_are_numbered_and_text_is_not(self):
        text, items = c.describe([item("Text", "Name:"), item("Edit", "Name", "Ann"), item("Button", "Save"), item("Text", "Save"),
                                  item("Button", "Delete", e=False), item("Pane", "x"), item("Button")])
        self.assertEqual(text.splitlines(), ["Name:", '[1] field Name = "Ann"', "[2] button Save", "[3] button Delete (disabled)"])
        self.assertEqual(sorted(items), [1, 2, 3])

    def test_a_password_is_never_shown(self):
        text, _ = c.describe([item("Edit", "Password", "hunter2", p=True)])
        self.assertNotIn("hunter2", text)

    def test_a_big_window_is_cut(self):
        text, _ = c.describe([item("Button", f"Button number {i} " + "x" * 60) for i in range(400)])
        self.assertLess(len(text), c.MAX_CHARS + 100)

    def test_which_window_is_meant(self):
        found = [{"hwnd": 1, "title": "notes - Notepad", "exe": "notepad.exe"}, {"hwnd": 2, "title": "Notepad", "exe": "x.exe"},
                 {"hwnd": 3, "title": "Inbox", "exe": "outlook.exe"}]
        self.assertEqual([c.match(n, found)["hwnd"] for n in ("notepad", "notes", "Outlook", "outlook.exe")], [2, 1, 3, 3])
        self.assertIsNone(c.match("telegram", found))


class Calls(unittest.TestCase):
    def test_schema_and_code_agree(self):
        self.assertEqual(tuple(SPEC["parameters"]["properties"]["do"]["enum"]), c.DO)
        self.assertLessEqual(c.READ_DO, set(c.DO))

    def test_in_the_catalog_only_when_turned_on(self):
        for on in (True, False):
            with patch.object(config, "COMPUTER_TOOL", on):
                self.assertEqual("computer" in [x["function"]["name"] for x in session_catalog()], on)

    def test_keys(self):
        self.assertEqual(c.parse_keys("ctrl+shift+s"), [[0x11, 0x10, ord("S")]])
        self.assertEqual(c.parse_keys("alt+F4 Enter"), [[0x12, 0x73], [0x0D]])
        for bad in ("win+r", "Win+X", "meta+r", "ctrl+ы", "hello"):
            with self.assertRaises(ValueError):
                c.parse_keys(bad)

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_refusals(self):
        for a, word in (({"do": "fly"}, "do must be"), ({"do": "type"}, "needs text"), ({"do": "open"}, "needs name")):
            self.assertIn(word, asyncio.run(c.act(a)))
        for do in set(c.DO) - c.READ_DO:
            self.assertIn("plan mode", asyncio.run(c.act({"do": do, "text": "x", "keys": "a", "name": "x", "window": "x", "level": 1}, read_only=True)))

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_own_window_and_terminals_are_off_limits(self):
        def window(exe, title="", cls=""):
            return patch.multiple(c, _exe=lambda h: exe, _title=lambda h: title, _class=lambda h: cls)
        with window("maxedcode.exe"):
            self.assertIn("own window", c.forbidden(1, "read"))
        with window("python.exe", "maxedcode"):              # the orb, the page in a browser window
            self.assertIn("own window", c.forbidden(1, "click"))
        for exe, cls in (("windowsterminal.exe", ""), ("cmd.exe", c.CONSOLE), ("python.exe", c.CONSOLE)):
            with window(exe, "x", cls):
                for do in ("click", "type", "key"):
                    self.assertIn("terminal", c.forbidden(1, do))
        with window("notepad.exe", "x"):
            self.assertIsNone(c.forbidden(1, "type"))

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_scripts_and_odd_addresses_are_not_opened(self):
        with patch.object(c.os, "startfile") as start:
            self.assertIn("shell tool", c.open_it(str(Path(__file__))))
            self.assertIn("Error", c.open_it("ms-settings:privacy"))
            start.assert_not_called()

    def test_a_program_by_its_name(self):
        apps = {"Google Chrome": "Chrome", "Telegram": "T", "Telegram Desktop Uninstall": "U", "Visual Studio Code": "V"}
        self.assertEqual([c.pick_app(n, apps) for n in ("chrome", "telegram", "studio code", "zoom")], ["Chrome", "T", "V", None])

    def test_always_is_one_button_not_every_click(self):
        with patch.dict(c.SEEN, {"hwnd": 0, "items": {1: item("Button", "Save"), 2: item("Button", "Send")}}):
            save, send = (permissions.exact_key("computer", {"do": "click", "ref": n}, "click") for n in (1, 2))
            self.assertIn("Save", save)
            self.assertNotEqual(save, send)
            rules = {"allow": [f"computer(^{re.escape(save)}$)"], "deny": [], "ask": []}
            with patch.object(permissions, "load", lambda: rules):
                self.assertEqual(permissions.check_call("computer", {"do": "click", "ref": 1}, "click"), "allow")
                self.assertIsNone(permissions.check_call("computer", {"do": "click", "ref": 2}, "click"))

    def test_looking_never_asks_and_acting_does(self):
        from maxedcode.turn import headless
        with patch.object(headless, "APPROVE_MODE", "manual"):
            self.assertIsNone(headless.approval_reason("computer", {"do": "read"}, None))
            self.assertTrue(headless.approval_reason("computer", {"do": "click", "ref": 1}, None))


if __name__ == "__main__":
    unittest.main()
