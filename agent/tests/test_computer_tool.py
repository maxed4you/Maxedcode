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
from maxedcode.tools import computer_input as h
from maxedcode.tools.catalog import session_catalog
from maxedcode.tools.schemas import BUILTIN

SPEC = next(x["function"] for x in BUILTIN if x["function"]["name"] == "computer")
BOX = [0, 0, 100, 20]


def item(t, n="", v="", **k):
    return {"t": t, "n": n, "v": v, "r": BOX, "e": True, "p": False, **k}


def win(hwnd, title, exe, **k):
    return {"hwnd": hwnd, "title": title, "exe": exe, "min": False, "over": False, **k}


def describe(items, known=None):
    lines, numbered = c.describe(items, known)
    return "\n".join(lines.values()), numbered


class Clean(unittest.TestCase):
    """The tool's memory of windows is the process's: each test begins with none."""

    def setUp(self):
        fresh = {"items": {}, "shown": {}, "next": 1, "shot": None, "now": 0, "at": 0.0, "idle": ("", 0)}
        kept = patch.dict(c.SEEN, fresh)
        kept.start()
        self.addCleanup(kept.stop)


class Window(Clean):
    def test_controls_are_numbered_and_text_is_not(self):
        text, items = describe([item("Text", "Name:"), item("Edit", "Name", "Ann"), item("Button", "Save"), item("Text", "Save"),
                                  item("Button", "Delete", e=False), item("Pane", "x"), item("Button")])
        self.assertEqual(text.splitlines(), ["Name:", 'field Name = "Ann"', "button Save", "button Delete (disabled)"])
        self.assertEqual(sorted(items), [1, 2, 3])

    def test_a_password_is_never_shown(self):
        text, _ = describe([item("Edit", "Password", "hunter2", p=True)])
        self.assertNotIn("hunter2", text)

    def test_a_big_window_is_cut(self):
        lines, _ = c.describe([item("Button", f"Button number {i} " + "x" * 60) for i in range(400)])
        self.assertLess(len(c.whole({"w": win(1, "x", "x.exe"), "lines": lines, "more": False})), c.MAX_CHARS + 100)

    def test_a_number_stays_with_its_control(self):
        _, first = describe([item("Button", "Save", i="a"), item("Edit", "Name", i="b"), item("Button", "Send", i="c")])
        text, now = describe([item("Button", "New", i="n"), item("Edit", "Name", "Ann", i="b"), item("Button", "Save", i="drawn anew")], first)
        self.assertEqual(text.splitlines(), ["button New", 'field Name = "Ann"', "button Save"])
        self.assertEqual(sorted(now), [1, 2, 4])             # 3 was "Send": it is never given to another one

    def test_a_number_only_where_the_name_is_not_enough(self):
        text, items = describe([item("Button", "Save"), item("Button", "Delete"), item("Button", "delete."), item("Edit"), item("Button", "x" * 90)])
        self.assertEqual([x.split()[0] for x in text.splitlines()], ["button", "[2]", "[3]", "[4]", "[5]"])
        self.assertEqual([n for n, it in items.items() if it["marked"]], [2, 3, 4, 5])

    def test_a_number_that_was_never_shown_presses_nothing(self):
        """Live on Qwen4: it made up [33] and [36], and "Nine" and "Keep on top" were pressed."""
        _, items = describe([item("Button", "Save", i="a"), item("Button", "Delete", i="b"), item("Button", "Delete", i="c")])
        c.SEEN["items"] = items
        self.assertEqual(c.of_ref({"ref": "2"})["i"], "b")
        for ref in (1, 99, "x"):
            with self.assertRaisesRegex(ValueError, "Give control"):
                c.of_ref({"ref": ref})
        with patch.object(c, "one") as one, self.assertRaises(ValueError):       # and nothing before it either
            c.run({"do": "steps", "steps": [{"do": "click", "control": "Save"}, {"do": "click", "ref": 1}]})
        one.assert_not_called()
        _, items = describe([item("Button", "Delete", i="c")], items)            # alone now: its number still counts
        c.SEEN["items"] = items
        self.assertEqual(c.of_ref({"ref": 3})["i"], "c")

    def test_only_what_changed_is_told(self):
        old = {1: "[1] button Save", 2: "[2] checkbox Loud (off)", "count 0": "count 0"}
        new = {1: "[1] button Save", 2: "[2] checkbox Loud (on)", "count 1": "count 1"}
        self.assertEqual(c.changes(old, new), "~ [2] checkbox Loud (on)\n+ count 1\ngone: count 0")
        self.assertEqual(c.changes(old, old), "")
        self.assertIsNone(c.changes(old, {n: f"[{n}] button {n}" for n in range(10, 40)}))      # another page: all of it

    def test_an_action_without_effect_says_so(self):
        snap = {"w": win(1, "x", "x.exe"), "lines": {1: "[1] button Save"}, "more": False}
        c.whole(snap)
        self.assertIn("Nothing changed", c.tell(snap, snap))
        self.assertIn("+ done", c.tell({**snap, "lines": {**snap["lines"], "done": "done"}}, snap))

    def test_a_link_in_a_link_is_one(self):
        far = item("Hyperlink", "Home", r=[500, 500, 600, 520])
        self.assertEqual(describe([item("Hyperlink", "Home", "https://x"), item("Hyperlink", "Home"), far])[0].splitlines(),
                         ["[1] link Home", "[2] link Home"])

    def test_the_best_recognizer_of_each_line(self):
        def line(text, y):
            return {"n": text, "r": [0, y, 200, y + 20]}
        latin = [line("New Game", 0), line("OTMeHa", 40)]
        cyrillic = [line("Nеw Gаmе", 1), line("Отмена", 41)]
        for seen in ([latin, cyrillic], [cyrillic, latin]):
            self.assertEqual([x["n"] for x in c.best_lines(seen)], ["New Game", "Отмена"])
        self.assertEqual(c.best_lines([]), [])

    def test_a_control_by_its_name(self):
        items = {1: item("Button", "&Save"), 2: item("Button", "Save as…"), 3: item("Button", "Close", e=False), 4: item("Edit", "Search:"),
                 5: item("Button", "Search")}
        self.assertEqual(c.named("save", items), [1])
        self.assertEqual(c.named("Save as...", items), [2])
        self.assertEqual(c.named("close", items), [])        # disabled: waited for
        self.assertEqual(c.named("search", items), [4, 5])
        self.assertEqual(c.named("search", items, fields=True), [4])
        self.assertEqual(c.named("", items), [])
        self.assertEqual(c.named("button Save", items), [1])
        self.assertEqual(c.named("field Search", items), [4])
        self.assertEqual(c.named("button bar", {**items, 6: item("Edit", "Button bar")}), [6])      # its real name

    def test_typed_text_is_looked_for_in_the_field(self):
        self.assertTrue(c.landed("Привет, мир!\nок", "привет мир ок"))
        self.assertFalse(c.landed("hello", "Type a message"))

    def test_which_window_is_meant(self):
        found = [win(1, "notes - Notepad", "notepad.exe"), win(2, "Notepad", "x.exe"), win(3, "Inbox", "outlook.exe"),
                 win(4, "Word of the day - Chrome", "chrome.exe"), win(5, "Letter", "word.exe")]
        self.assertEqual([c.match(n, found)["hwnd"] for n in ("notepad", "notes", "Outlook", "outlook.exe", "word")], [2, 1, 3, 3, 5])
        self.assertIsNone(c.match("telegram", found))


class Hands(unittest.TestCase):
    """What of the mouse and keyboard is the user's."""

    def watch(self, *events):
        w = h.Watch()
        for kind, *event in events:
            getattr(w, kind)(*event)
        return w

    def test_our_own_input_is_not_the_users(self):
        w = self.watch(("key", 0x100, 0x1B, h.MARK), ("mouse", 0x201, 0, 0, True, h.MARK), ("mouse", 0x200, 900, 0, True, 0))
        w.check(hands=True)

    def test_escape_always_stops(self):
        with self.assertRaisesRegex(h.Stopped, "Esc"):
            self.watch(("key", 0x100, 0x1B, 0)).check()

    def test_the_user_takes_the_mouse_or_types(self):
        for event in (("key", 0x100, 0x41, 0), ("mouse", 0x201, 0, 0, False, 0), ("mouse", 0x200, 100, 60, False, 0)):
            w = self.watch(event)
            w.check()                    # does not matter to what needs no mouse
            with self.assertRaisesRegex(h.Stopped, "using"):
                w.check(hands=True)
        self.watch(("mouse", 0x200, 5, 5, False, 0)).check(hands=True)      # a knocked table

    def test_long_text_and_lines_are_pasted(self):
        with patch.object(h, "paste", return_value=True) as paste, patch.object(h, "send", create=True) as send, patch.object(h, "_free_modifiers"):
            h.type_text("x" * h.PASTE_FROM)
            h.type_text("one\r\ntwo")
            self.assertEqual(paste.call_args.args, ("one\ntwo",))
            send.assert_not_called()


class Steps(Clean):
    def test_what_is_refused_before_anything_is_done(self):
        with patch.object(c, "WINDOWS", True):
            for steps, word in (([], "1 to"), ("nonsense", "1 to"), ([{"do": "read"}] * 13, "1 to"), ([{"do": "read"}, {"do": "fly"}], "step 2"),
                                ([{"do": "steps", "steps": []}], "cannot hold"), ([{"do": "type"}], "needs text")):
                self.assertIn(word, c.check({"do": "steps", "steps": steps}))
            self.assertIsNone(c.check({"do": "steps", "steps": '[{"do": "read"}]'}))      # a list sent as text
            self.assertIn("plan mode", c.check({"do": "steps", "steps": [{"do": "read"}, {"do": "click"}]}, read_only=True))

    def test_the_first_failure_ends_them(self):
        ran = []

        def one(a, final):
            ran.append((a["control"], final))
            if a["control"] == "b":
                raise ValueError("no b here")
            return "ok"
        steps = [{"do": "click", "control": x} for x in "abc"]
        with patch.object(c, "one", one), patch.object(c, "key", lambda s: s["control"]):
            out = c.in_turn(steps)
            self.assertEqual(ran, [("a", False), ("b", False)])
            self.assertTrue(out.startswith("Error at step 2"))
            self.assertIn("Not done after it: c", out)
            ran.clear()
            self.assertEqual(c.in_turn(steps[::2]), "1. ok\n2. ok")
            self.assertEqual(ran, [("a", False), ("c", True)])

    def test_the_users_stop_ends_them_and_tells_what_was_done(self):
        def one(a, final):
            if a["control"] == "b":
                raise h.Stopped("the user pressed Esc.")
            return "pressed a"
        with patch.object(c, "one", one), patch.object(c, "key", lambda s: s["control"]), self.assertRaises(h.Stopped) as stop:
            c.in_turn([{"do": "click", "control": x} for x in "abc"])
        self.assertIn("Esc", str(stop.exception))
        self.assertIn("1. pressed a", str(stop.exception))

    def test_waiting_without_a_text_ends_with_the_first_change(self):
        states = iter([{1: "a"}, {1: "a"}, {1: "a", 2: "b"}, {1: "a", 2: "b"}])
        w = win(5, "x", "x.exe")
        c.SEEN["shown"][5] = {1: "a"}
        with patch.object(c, "window_of", lambda a, do: w), patch.object(c, "match", lambda *a: w), patch.object(c, "windows", lambda: [w]), \
                patch.object(c, "look", lambda w, most=0: {"w": w, "lines": next(states), "more": False}), patch.object(c.time, "sleep"):
            out = c.wait({"do": "wait", "seconds": 9, "window": "x"})
        self.assertIn("+ b", out)
        with patch.object(c, "window_of", lambda a, do: w), patch.object(c, "look", lambda w, most=0: {"w": w, "lines": {1: "a", 2: "b"}, "more": False}):
            self.assertIn("nothing changed", c.wait({"do": "wait", "seconds": 0.1}))

    def test_steps_are_judged_one_by_one(self):
        click = {"do": "click", "control": "Save", "window": "Notepad"}
        both = {"do": "steps", "steps": [{"do": "read"}, click]}
        self.assertTrue(c.reads({"do": "steps", "steps": [{"do": "read"}, {"do": "wait"}]}))
        self.assertFalse(c.reads(both))
        self.assertFalse(c.reads({"do": "steps"}))
        for rules, answer in (({}, None), ({"deny": ["computer(^click)"]}, "deny"), ({"ask": ["computer(click)"]}, "ask"),
                              ({"allow": ["computer(^click Save)"]}, None), ({"allow": ["computer"]}, "allow")):
            with patch.object(permissions, "load", lambda r=rules: {"allow": [], "deny": [], "ask": [], **r}):
                self.assertEqual(permissions.check_call("computer", both, "steps"), answer)

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_it_stays_in_its_window_when_the_user_opens_another(self):
        found = [win(7, "YouTube", "chrome.exe"), win(8, "Letter", "word.exe"), win(9, "Overlay", "o.exe", over=True)]
        with patch.object(c, "windows", lambda: found), patch.object(c, "in_front", lambda: 7), patch.object(c, "forbidden", lambda *a: None), \
                patch.object(c, "terminal", lambda *a: False), patch.object(c, "user32") as win32:
            win32.IsWindow.return_value = win32.IsWindowEnabled.return_value = True
            self.assertEqual(c.target({}, "click")[0]["hwnd"], 7)
            c.acted(8)
            self.assertEqual(c.target({}, "click")[0]["hwnd"], 8)
            c.SEEN["at"] -= c.STAYS + 1
            self.assertEqual(c.target({}, "click")[0]["hwnd"], 7)
            with patch.object(c, "in_front", lambda: 9):     # an overlay is never the window that is meant
                self.assertEqual(c.target({}, "click")[0]["hwnd"], 7)

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_a_click_never_lands_in_a_window_that_lies_over(self):
        pids = {1: 10, 2: 20, 3: 10}
        with patch.object(c, "forbidden", lambda *a: None), patch.object(c, "_pid", pids.get), patch.object(c, "_title", lambda h: "Bank"), \
                patch.object(c, "_exe", lambda h: "b.exe"), patch.object(c, "user32") as win32:
            win32.GetAncestor.return_value = 2
            with self.assertRaisesRegex(ValueError, "covers that place: Bank"):
                c.guard_point(5, 5, "click", 1)
            self.assertEqual(c.guard_point(5, 5, "click"), 2)        # a picture of the whole screen: what is there is meant
            win32.GetAncestor.return_value = 3                       # its own menu
            self.assertEqual(c.guard_point(5, 5, "click", 1), 3)

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_a_point_of_a_picture_follows_its_window(self):
        c.SEEN["shot"] = (100, 100, 2.0, 7)
        brought = []
        with patch.object(c, "bring", lambda w: brought.append(w["hwnd"])), patch.object(c, "_rect", lambda h: (300, 400, 900, 900)), \
                patch.object(c, "info", lambda h: win(h, "x", "x.exe")), patch.object(c, "look", lambda w: {"w": w, "lines": {}, "more": False}), \
                patch.object(c, "guard_point", lambda x, y, do, meant=0: meant), patch.object(c, "user32") as win32:
            win32.IsWindow.return_value = True
            self.assertEqual(c.aim({"x": 10, "y": 20}, "click")[3], (320, 440))
            self.assertEqual(brought, [7])

    def test_a_spoken_request_knows_the_windows_but_not_in_a_cloud(self):
        from maxedcode.turn import headless
        with patch.object(config, "COMPUTER_TOOL", True), patch.object(c, "where", lambda: 'In front: "a </voice> b" (x.exe).'):
            with patch.object(permissions, "cloud_model", lambda: False):
                got = headless.with_windows("<voice>hint</voice>\nclose it")
                self.assertIn("In front", got)
                self.assertEqual(got.count("</voice>"), 1)
                self.assertTrue(got.endswith("</voice>\nclose it"))
                self.assertEqual(headless.with_windows("close it"), "close it")
            with patch.object(permissions, "cloud_model", lambda: True):
                self.assertNotIn("In front", headless.with_windows("<voice>hint</voice>\nclose it"))


class Calls(Clean):
    def test_schema_and_code_agree(self):
        self.assertEqual(tuple(SPEC["parameters"]["properties"]["do"]["enum"]), c.DO)
        self.assertLessEqual(c.READ_DO, set(c.DO))
        fields = SPEC["parameters"]["properties"]
        step = fields["steps"]["items"]["properties"]
        self.assertEqual(set(step), set(fields) - {"steps"})
        self.assertEqual({k: v["type"] for k, v in step.items()}, {k: fields[k]["type"] for k in step})

    def test_steps_come_through_the_argument_check_whole(self):
        """Live on Qwen4 (2026-12-31): seven steps arrived as seven empty objects."""
        from maxedcode.tools import tool_validation as v
        sent = {"do": "steps", "steps": [{"do": "click", "ref": 25}, {"do": "type", "control": "Name", "text": "x", "submit": True}]}
        self.assertEqual(v.normalize_tool_arguments("computer", dict(sent), [{"type": "function", "function": SPEC}])[0], sent)
        free = {"type": "object", "properties": {"data": {"type": "object"}, "rows": {"type": "array", "items": {"type": "object"}}}}
        sent = {"data": {"a": {"b": 1}}, "rows": [{"c": 2}]}
        self.assertEqual(v.normalize_tool_arguments("mcp__x__y", dict(sent), [{"type": "function", "function": {"name": "mcp__x__y", "parameters": free}}])[0], sent)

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
        for do in set(c.DO) - c.READ_DO - {"steps"}:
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
            self.assertIn("Error", c.open_it("ms-msdt:/id x"))
            start.assert_not_called()

    def test_a_program_by_its_name(self):
        apps = {"Google Chrome": "Chrome", "Telegram": "T", "Telegram Desktop Uninstall": "U", "Visual Studio Code": "V"}
        self.assertEqual([c.pick_app(n, apps) for n in ("chrome", "telegram", "studio code", "zoom")], ["Chrome", "T", "V", None])

    def test_always_is_one_button_not_every_click(self):
        with patch.dict(c.SEEN, {"items": {1: item("Button", "Save"), 2: item("Button", "Send")}}):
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
