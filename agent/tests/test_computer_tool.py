"""Desktop control (tools/computer.py): what the model sees of a window, what it may not touch. No real input is sent."""
import asyncio
import os
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maxedcode.settings import config
from maxedcode.tools import commits, permissions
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
        fresh = {"items": {}, "shown": {}, "next": 1, "shot": None, "now": 0, "at": 0.0, "idle": ("", 0), "mouse": None}
        kept = patch.dict(c.SEEN, fresh)
        kept.start()
        self.addCleanup(kept.stop)


class Window(Clean):
    def test_controls_are_numbered_and_text_is_not(self):
        text, items = describe([item("Text", "Name:"), item("Edit", "Name", "Ann"), item("Button", "Save"), item("Text", "Save"),
                                  item("Button", "Delete", e=False), item("Pane", "x"), item("Button")])
        self.assertEqual(text.splitlines(), ["Name:", 'field Name = "Ann"', "button Save", "button Delete (disabled)", "[4] button (no name)"])
        self.assertEqual(sorted(items), [1, 2, 3, 4])

    def test_a_button_is_called_by_the_text_in_it(self):
        """Live in Radmin VPN (2027-01-01): "Create" was told as a text, and 35 calls went into pressing it."""
        box, text, far = [0, 0, 80, 20], [20, 4, 60, 16], [0, 100, 80, 120]
        out, items = describe([item("Button", r=box, e=False), item("Text", "Create", r=text), item("Text", "Ready", r=far),
                               item("Button", r=far, h="CloseButton"), item("Button", r=far, h="VerticalSmallDecrease"), item("Other", r=far)])
        self.assertEqual(out.splitlines(), ["button Create (disabled)", "Ready", "button CloseButton"])
        self.assertEqual(c.named("create", items), [])
        self.assertEqual(c.named("create", {**items, 9: item("Button", "Create a copy")}), [])       # not the one beside it

    def test_a_field_is_called_by_its_label(self):
        out, items = describe([item("Text", "Name:", r=[0, 0, 80, 16]), item("Edit", v="AI", r=[0, 18, 200, 38]),
                               item("Text", "Password:", r=[0, 50, 80, 66]), item("Edit", r=[90, 48, 200, 68], p=True),
                               item("Text", "Far away", r=[0, 300, 80, 316]), item("Edit", r=[0, 400, 200, 420])])
        self.assertEqual(out.splitlines(), ['field Name: = "AI"', "field Password: = ***", "Far away", "[3] field"])
        self.assertEqual(c.named("name", items, fields=True), [1])

    def test_a_row_is_one_line(self):
        row, cell = [0, 0, 400, 20], [100, 2, 150, 18]
        out, _ = describe([item("ListItem", "a.txt", r=row), item("Edit", "Name", "a.txt", r=cell, ro=True), item("Edit", "Size", "3\u200e KB", r=cell, ro=True), item("Edit", "Tags", r=cell, ro=True),
                           item("Button", "Delete", r=cell), item("ListItem", "Chat, Bob, at 3:20", r=[0, 30, 400, 50]), item("DataItem", "Bob", r=[0, 30, 90, 50])])
        self.assertEqual(out.splitlines(), ["item a.txt | 3 KB", "button Delete", "item Chat, Bob, at 3:20"])

    def test_a_long_list_does_not_push_the_controls_out(self):
        """Live in Telegram (2026-12-31): the messages came first, and the search field behind them was not told."""
        lines, numbered = c.describe([item("ListItem", "message", i=f"m{i}", r=[0, i * 30, 400, i * 30 + 20]) for i in range(600)]
                                     + [item("Edit", "Search", i="s", r=[500, 0, 600, 20])])
        c.SEEN["items"] = numbered
        text = c.whole({"w": win(1, "x", "x.exe"), "lines": lines, "more": False})
        self.assertLess(len(text), c.MAX_CHARS + 100)
        self.assertIn("field Search", text)
        self.assertRegex(text, r"\.\.\. \d+ more here")
        self.assertEqual(c.of_ref({"ref": 1})["i"], "m0")
        with self.assertRaisesRegex(ValueError, "Give control"):     # its number was not told
            c.of_ref({"ref": 400})

    def test_a_text_can_be_clicked_when_it_is_what_is_meant(self):
        texts = [item("Text", "Turn on"), item("Text", "Turn on the light when it is dark outside")]
        self.assertEqual(c.worded("turn on", texts), texts[:1])
        self.assertEqual(c.worded("light", texts), [])

    def test_a_document_is_searched_inside(self):
        found = c.around("document Notes = " + "x " * 900 + "the NEEDLE here" + " y" * 900, "needle")
        self.assertIn("the NEEDLE here", found)
        self.assertLess(len(found), 600)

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


class Acting(Clean):
    """What an action decides; windows and hands are not real."""

    def setUp(self):
        super().setUp()
        self.w, self.asked, self.pressed = win(5, "x", "x.exe"), [], []
        for name, fake in (("bring", lambda w: None), ("there", lambda: [5]), ("guard_point", lambda *a: 5), ("window_of", lambda a, do: self.w),
                           ("done", lambda what, *a: what), ("press", lambda keys, *a: self.pressed.append(keys)), ("_rect", lambda h: (0, 0, 100, 100)),
                           ("at_work", lambda w: 0)):
            p = patch.object(c, name, fake)
            p.start()
            self.addCleanup(p.stop)
        for target, name in ((h, "take_hands"), (c.time, "sleep"), (h, "wheel"), (h, "click_at")):
            p = patch.object(target, name, create=True)
            setattr(self, name, p.start())
            self.addCleanup(p.stop)

    def helper(self, **answers):
        def ask(request, *_):
            self.asked.append(request["do"])
            return answers.get(request["do"], {})
        return patch.object(c.HELPER, "ask", ask)

    def looks(self, *states):
        states = [({"w": self.w, "lines": {n: it["n"] for n, it in s.items()}, "more": False, "texts": []}, s) for s in states]

        def look(w, every=False, text=0):
            snap, items = states.pop(0) if len(states) > 1 else states[0]
            c.SEEN["items"] = {n: {**it, "root": 5} for n, it in items.items()}
            return snap
        return patch.object(c, "look", look)

    def test_a_password_is_not_typed_key_by_key(self):
        """Live on 2027-01-01: type was refused, so the model sent 1, 2, 3, 4 as keys."""
        for keys, writes in (("1", True), ("shift+a", True), ("ctrl+v", True), ("Tab", False), ("ctrl+a", False), ("Enter", False), ("alt+F4", False)):
            self.assertEqual(h.writes(keys), writes, keys)
        with self.helper(value={"p": True}), self.looks({}):
            self.assertIn("password", c.press_in({"keys": "1"}, True))
            self.assertEqual(self.pressed, [])
            c.press_in({"keys": "Tab"}, True)
            self.assertEqual(self.pressed, ["Tab"])

    def test_a_disabled_control_says_so(self):
        with self.looks({1: item("Button", "Create", e=False)}), patch.object(c, "LOCKED", 0), self.assertRaisesRegex(ValueError, "there but disabled"):
            c.find_control({"control": "Create"}, "click")
        c.SEEN["items"] = {1: {**item("Button", "Create", e=False), "root": 5}}
        self.assertIn("DISABLED", c.under(self.w, 5, 5))
        self.assertEqual(c.under(self.w, 500, 5), "")

    def test_a_control_further_down_is_scrolled_to(self):
        away, here = item("Button", "Option 39", i="a", o=True), item("Button", "Option 39", i="a")
        clock = iter(x / 2 for x in range(50))
        with self.looks({}, {1: away}, {1: here}), self.helper(reveal={"done": True}), patch.object(c.time, "monotonic", lambda: next(clock)):
            self.assertEqual(c.find_control({"control": "option 39"}, "click")[2]["i"], "a")
        self.assertEqual(self.asked, ["reveal"])

    def test_scrolling_until_a_text(self):
        pages = [{i: item("Text", f"line {i}")} for i in range(9)]
        with self.looks(*pages), self.helper(scroll={"done": True}):       # without the mouse, where the program can
            self.assertIn("scrolled to", c.scroll({"text": "LINE 3"}, True))
        self.assertEqual(self.asked, ["scroll"] * 3)
        self.wheel.assert_not_called()
        with self.looks(*pages), self.helper():
            self.assertIn("scrolled to", c.scroll({"text": "LINE 3"}, True))
        self.assertEqual(self.wheel.call_count, 3)
        with self.looks(*pages), self.helper(scroll={"done": True, "end": True}):
            self.assertIn("the end", c.scroll({"text": "nowhere"}, True))
        self.assertEqual(self.wheel.call_count, 3)

    def test_a_slider_takes_a_number(self):
        with self.looks({1: item("Slider", "Level", i="v")}), self.helper(set={"done": True}):
            self.assertIn("set slider Level", c.type_in({"control": "Level", "text": "40%"}, True))
            self.assertIn("takes a number", c.type_in({"control": "Level", "text": "loud"}, True))


    def test_text_goes_in_without_the_keyboard_while_the_user_works_elsewhere(self):
        """Live on 2027-01-01: Windows brought the window of every pressed control to the front, in the middle of the user's typing."""
        sent = []

        def ask(request, *_):
            sent.append(request)
            return {"done": True, "v": "Ann"} if request["do"] in ("fill", "press") else {"known": True, "v": "Ann", "t": "Edit"}
        typed = {"control": "Name", "text": "Ann"}
        with self.looks({1: item("Edit", "Name", i="n"), 2: item("Button", "Save", i="s")}), patch.object(c.HELPER, "ask", ask), \
                patch.object(h, "type_text", create=True) as keyboard:
            with patch.object(c, "at_work", lambda w: 77):
                self.assertEqual(c.type_in(typed, True), "typed")
                c.click({"control": "Save"}, True)
                self.take_hands.assert_not_called()
                keyboard.assert_not_called()
                self.assertEqual([(x["do"], x["back"]) for x in sent], [("fill", 77), ("press", 77)])
                for more in ({"submit": True}, {"append": True}, {"text": "a\nb"}):        # these need the real keyboard
                    sent.clear()
                    c.type_in({**typed, **more}, True)
                    self.assertNotIn("fill", [x["do"] for x in sent])
            with patch.object(c, "at_work", lambda w: 0):
                keyboard.reset_mock()
                c.type_in(typed, True)
                keyboard.assert_called_once()

    def test_what_is_under_the_mouse(self):
        small, big, text = [10, 10, 50, 30], [0, 0, 100, 100], [60, 60, 90, 80]
        items = {1: {**item("Button", "Save", i="s"), "r": small}, 2: {**item("ListItem", "Row", i="r"), "r": big}, 3: {**item("Document", "All", i="d"), "r": big}}
        with self.looks(items), patch.object(c, "forbidden", lambda *a: None), patch.object(c, "window_at", lambda x, y: self.w), \
                self.helper(at={"on": [{"t": "Button", "n": "Save", "h": "Keeps it"}, {"t": "ToolBar", "n": "Main", "h": ""}]}):
            c.SEEN["mouse"] = (20, 20, time.monotonic())       # where it was while the user spoke
            out = c.pointer({})
            self.assertEqual(out.splitlines()[1:], ["Under the mouse: [1] Save", "  hint: Keeps it", "  in toolbar Main"])
            self.assertIsNone(c.SEEN["mouse"])                 # once: the next question is about the mouse as it is then
            self.assertEqual(c.of_ref({"ref": 1})["i"], "s")   # its number was told
            self.assertEqual(c.SEEN["now"], 5)                 # "press it" means this window
        with patch.object(c, "forbidden", lambda *a: "Error: no"), patch.object(c, "window_at", lambda x, y: self.w):
            c.SEEN["mouse"] = (20, 20, time.monotonic())
            self.assertEqual(c.pointer({}), "Error: no")

    def test_the_mouse_is_waited_for_until_it_rests_on_something(self):
        """Somebody who types has the mouse over the chat."""
        clock, places = iter(x / 10 for x in range(1000)), iter([(1, 1)] * 20 + [(50, 50), (90, 90)] + [(92, 89), (90, 90)] * 20)
        with patch.object(c.time, "monotonic", lambda: next(clock)), patch.object(h, "cursor", lambda: next(places), create=True), \
                patch.object(c, "window_at", lambda x, y: None if x == 1 else self.w), patch.object(c, "pointed", lambda w, x, y: (x, y)):
            self.assertIn(c.pointer({"seconds": 60}), ((90, 90), (92, 89)))        # a hand is never quite still
        clock = iter(x / 10 for x in range(1000))
        with patch.object(c.time, "monotonic", lambda: next(clock)), patch.object(h, "cursor", lambda: (1, 1), create=True), \
                patch.object(c, "window_at", lambda x, y: None), self.assertRaisesRegex(ValueError, "Ask the user"):
            c.pointer({"seconds": 2})


class Clocks(unittest.TestCase):
    def test_a_running_time_is_no_change(self):
        for a, b, same in (("0:59", "1:01", True), ("button Pause 12:59:59", "button Pause 13:00:00", True), ("left 0:54 of 3:20", "left 0:53 of 3:20", True),
                           ("0:10", "0:40", False), ("Meeting 11:00", "Meeting 12:30", False), ("field Alarm = \"7:30\"", "field Alarm = \"7:31\"", False),
                           ("[3] slider 0:10", "[3] slider 0:11", False), ("0:10 a", "0:11 b", False), ("v 1.2:30", "v 1.2:31", False), ("x", "0:10", False)):
            self.assertEqual(c.alike({1: a}, {1: b}), same, (a, b))
        self.assertFalse(c.alike({1: "0:10"}, {1: "0:10", 2: "new"}))
        self.assertTrue(c.alike({1: "0:10"}, {1: "4:40"}, None))        # however long ago it was seen

    def test_a_press_without_effect_says_so_beside_a_clock(self):
        w = win(7, "player", "p.exe")
        before, now = ({"w": w, "lines": {1: "button Like", t: t}, "more": False} for t in ("0:10", "0:11"))
        with patch.dict(c.SEEN, {"shown": {7: {1: "button Like", "0:02": "0:02"}}, "items": {}}):
            self.assertIn("Nothing changed", c.tell(now, before))
            changed = {**now, "lines": {1: "button Liked", "0:11": "0:11"}}
            self.assertIn("button Liked", c.tell(changed, before))


@unittest.skipUnless(os.name == "nt", "Windows")
class Alone(unittest.TestCase):
    """Two chats are two processes: one of them at a time at the mouse and keyboard."""
    OTHER = ("import sys, time; sys.path.insert(0, sys.argv[1])\nfrom maxedcode.tools.computer_input import Turn\n"
             "with Turn(sys.argv[2]):\n    print('has it', flush=True)\n    time.sleep(float(sys.argv[3]))")

    def other(self, name, seconds):
        p = subprocess.Popen([sys.executable, "-c", self.OTHER, str(Path(__file__).resolve().parents[1]), name, str(seconds)], stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.assertEqual(p.stdout.readline().strip(), "has it")
        return p

    def test_the_other_one_is_waited_for_then_told_about(self):
        name = f"Local\\maxedcode-test-{os.getpid()}"
        h.WATCH.esc = False
        other, mine = self.other(name, 60), h.Turn(name)
        with patch.object(h.Turn, "LONGEST", 0.2), self.assertRaisesRegex(h.Stopped, "another maxedcode chat"):
            mine.__enter__()
        other.kill()                     # a killed chat does not hold it for ever
        with mine:
            pass
        self.other(name, 0.3)
        with mine:
            pass

    def test_looking_needs_no_turn_and_acting_does(self):
        for a, needs in (({"do": "wait"}, False), ({"do": "click", "control": "x"}, True), ({"do": "steps", "steps": [{"do": "read"}, {"do": "click"}]}, True)):
            with patch.object(c, "TURN") as turn, patch.object(c, "WATCH"), patch.object(c, "one", lambda a, final=True: "ok"), \
                    patch.object(c, "in_turn", lambda s: "ok"), patch.object(h, "cursor", lambda: (0, 0)):
                c.run(a)
                self.assertEqual(turn.__enter__.called, needs, a)

    def test_who_used_the_keyboard_last(self):
        now = time.monotonic()
        with patch.object(h, "_quiet", lambda: 1.0):
            for sent, users, answer in ((now - 1.0, 0.0, False), (now - 50, 0.0, True), (now - 1.0, now - 2, True)):
                with patch.object(h.WATCH, "sent", sent), patch.object(h.WATCH, "users", users):
                    self.assertEqual(h.at_work(), answer)
        with patch.object(h, "_quiet", lambda: 30.0), patch.object(h.WATCH, "sent", 0.0), patch.object(h.WATCH, "users", 0.0):
            self.assertFalse(h.at_work())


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

    def test_a_click_into_a_field_goes_with_the_typing(self):
        ran = []
        steps = [{"do": "click", "control": "To", "window": "Mail"}, {"do": "type", "text": "Bob", "window": "Mail"}, {"do": "click", "control": "Edit"}, {"do": "type", "text": "x"},
                 {"do": "click", "control": "To"}]
        with patch.dict(c.SEEN, {"items": {1: item("Edit", "To"), 2: item("Button", "Edit")}}), patch.object(c, "one", lambda a, final: ran.append(a) or "ok"):
            out = c.in_turn(steps)
        self.assertEqual([(x["do"], x.get("control"), x.get("text")) for x in ran], [("type", "To", "Bob"), ("click", "Edit", None), ("type", None, "x"), ("click", "To", None)])
        self.assertEqual(out.splitlines()[:2], ["1. goes with step 2", "2. ok"])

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

    def test_a_request_knows_the_windows_but_not_in_a_cloud(self):
        from maxedcode import util
        from maxedcode.turn import headless
        with patch.object(config, "COMPUTER_TOOL", True), patch.object(c, "where", lambda spoken=True: 'In front: "a </voice> b" (x.exe).'):
            with patch.object(permissions, "cloud_model", lambda: False):
                got = c.with_windows("<voice>hint</voice>\nclose it")
                self.assertIn("In front", got)
                self.assertEqual(got.count("</voice>"), 1)
                self.assertTrue(got.endswith("</voice>\nclose it"))
                typed = c.with_windows("close it")
                self.assertTrue(typed.startswith("<windows>On the user's screen") and typed.endswith("</windows>\nclose it"))
                with patch.object(headless, "WINDOW_MODE", "plan"):
                    for shown in (typed, headless.wrap_prompt(typed, [])):
                        self.assertEqual(util.visible_user_text(shown), "close it")          # the chat and its title
                self.assertEqual(c.with_windows("and now", [{"role": "user", "content": typed}, {"role": "assistant", "content": "ok"}]), "and now")
            with patch.object(permissions, "cloud_model", lambda: True):
                self.assertNotIn("In front", c.with_windows("<voice>hint</voice>\nclose it"))
                self.assertEqual(c.with_windows("close it"), "close it")
        with patch.object(config, "COMPUTER_TOOL", False):
            self.assertEqual(c.with_windows("close it"), "close it")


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
    def test_password_managers_are_never_looked_into(self):
        for exe, title, hidden in (("keepassxc.exe", "x", True), ("KeePass.exe", "x", True), ("Proton Pass.exe", "", True), ("1Password.exe", "", True),
                                   ("chrome.exe", "Bitwarden", True), ("chrome.exe", "Bitwarden review - Chrome", False), ("notepad.exe", "passwords", False)):
            self.assertEqual(c.private(exe, title), hidden, exe)
        with patch.multiple(c, _exe=lambda h: "keepass.exe", _title=lambda h: "bank.kdbx", _class=lambda h: ""):
            for do in ("read", "screenshot", "pointer", "click", "type", "key", "scroll"):
                self.assertIn("keeps passwords", c.forbidden(1, do))
            self.assertIsNone(c.forbidden(1, "focus"))
        found = [win(1, "bank.kdbx", "keepass.exe"), win(2, "Letter", "word.exe")]
        self.assertNotIn("bank", c.listing(found))
        self.assertFalse(c.usable(found[0]))

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_a_picture_of_the_screen_hides_them_and_not_what_lies_over(self):
        from PIL import Image
        places = {1: (0, 0, 60, 60), 2: (100, 0, 160, 60), 3: (20, 20, 180, 180)}        # front to back; 2 may be transparent
        names = {1: "word.exe", 2: "dock.exe", 3: "keepass.exe"}
        im = Image.new("RGB", (200, 200), (255, 255, 255))
        with patch.multiple(c, _each_window=lambda: [1, 2, 3], _rect=places.get, _exe=names.get, _title=lambda h: ""), patch.object(c, "user32") as win32:
            win32.IsIconic.return_value = False
            win32.GetWindowLongW.side_effect = lambda h, _: 0x80000 if h == 2 else 0
            c.cover(im, 0, 0)
        self.assertEqual([im.getpixel(at)[0] for at in ((10, 190), (100, 100), (40, 40), (130, 40))], [255, 0, 255, 0])

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_nothing_is_pressed_in_the_start_menu(self):
        with patch.multiple(c, _exe=lambda h: c.START_MENU, _title=lambda h: "Start", _class=lambda h: ""):
            self.assertIn("shell tool", c.forbidden(1, "click"))
            self.assertIsNone(c.forbidden(1, "type"))        # the name of a program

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

    def test_what_cannot_be_taken_back_is_asked_in_every_mode(self):
        from maxedcode.turn import headless
        send = {"do": "click", "ref": 2, "irreversible": True}
        for a, marked in ((send, 1), ({"do": "click", "ref": 2}, 0), ({"do": "read", "irreversible": True}, 0), ({"do": "type", "text": "x", "irreversible": True}, 0),
                          ({"do": "type", "text": "x", "submit": True, "irreversible": "true"}, 1), ({"do": "steps", "steps": [{"do": "read"}, send]}, 1)):
            self.assertEqual(len(c.commits(a)), marked, a)
        ran, questions = [], []

        async def act(a, read_only=False):
            ran.append(a)
            return "done"

        async def ask(name, a, why):
            questions.append(why)
            return answer
        rules = {"allow": [], "deny": [], "ask": []}
        both = {"do": "steps", "steps": [{"do": "type", "control": "Message", "text": "hi", "window": "x"}, send]}
        with patch.dict(c.SEEN, {"items": {2: item("Button", "Отправить")}}), patch.object(permissions, "load", lambda: rules), patch.object(c, "act", act), patch.object(c, "WINDOWS", True), \
                patch.multiple(headless, APPROVE_MODE="", WINDOW_MODE="auto", APPROVAL_DIR="x", YES=False, ask_window=ask, plan_mode=lambda: False, out=lambda *a: None):
            def call(a):
                return asyncio.run(headless.exec_tool("computer", dict(a), "s"))
            answer = True
            self.assertEqual((call(both), questions), ("done", [commits.WHY]))
            answer = False
            self.assertIn("rejected", call(both))
            self.assertEqual((call({"do": "click", "ref": 2, "irreversible": False}), len(ran), len(questions)), ("done", 2, 2))
            with patch.object(headless, "APPROVAL_DIR", ""):         # nobody to ask
                self.assertIn("NOT run", call(send))
                with patch.object(headless, "YES", True):
                    self.assertEqual(call(send), "done")
            rules["allow"].append(f"computer(^{re.escape(permissions.exact_key('computer', send, 'click'))}$)")
            self.assertEqual((call(send), len(questions)), ("done", 2))      # "always" for this very button
            shown = c.asked(both)
        self.assertEqual((shown["mark"], shown["told"].splitlines()), ("Отправить", ["   type Message x hi", "→ click button Отправить"]))

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_every_press_says_whether_it_can_be_taken_back(self):
        """Live on Muse (2027-01-02): asked to mark such a step, it never did, and a letter was sent and another deleted without a question."""
        items = {1: item("Button", "Löschen"), 2: item("ListItem", "Bob"), 3: item("Edit", "Message")}
        with patch.dict(c.SEEN, {"items": items}):
            for a, wanted in (({"do": "click", "control": "Löschen"}, True), ({"do": "click", "ref": 1}, True), ({"do": "click", "x": 5, "y": 5}, True),
                              ({"do": "click", "control": "not read yet"}, True), ({"do": "key", "keys": "ctrl+Enter"}, True), ({"do": "key", "keys": "Delete"}, True),
                              ({"do": "type", "text": "x", "submit": True}, True), ({"do": "click", "control": "Bob"}, False), ({"do": "click", "ref": 3}, False),
                              ({"do": "click", "control": "Löschen", "button": "right"}, False), ({"do": "key", "keys": "ctrl+s Tab"}, False), ({"do": "type", "text": "x"}, False)):
                self.assertEqual("does not say irreversible" in (c.check(a) or ""), wanted, a)
                self.assertEqual("step 2" in (c.check({"do": "steps", "steps": [{"do": "read"}, a]}) or ""), wanted, a)
                for said in (True, False, "false"):
                    self.assertIsNone(c.check({**a, "irreversible": said}), a)

    def test_the_window_of_the_call_is_every_steps(self):
        """Live on Muse: it stood beside the steps and was dropped, so a field was looked for in somebody else's window."""
        steps = [{"do": "click", "control": "a"}, {"do": "click", "ref": 1}, {"do": "read", "window": "B"}, {"do": "click", "control": "b"}, {"do": "open", "name": "C"}, {"do": "click", "control": "c"}]
        got = [x.get("window") for x in c.steps_of({"do": "steps", "window": "A", "steps": steps})]
        self.assertEqual(got, ["A", None, "B", "B", None, None])
        self.assertNotIn("window", steps[0])             # the call itself stays as it was sent

    def test_looking_never_asks_and_acting_does(self):
        from maxedcode.turn import headless
        with patch.object(headless, "APPROVE_MODE", "manual"):
            self.assertIsNone(headless.approval_reason("computer", {"do": "read"}, None))
            self.assertTrue(headless.approval_reason("computer", {"do": "click", "ref": 1}, None))


if __name__ == "__main__":
    unittest.main()
