"""Tool calls a server left in the text: every model's own format is read, an example is never run, a file's text is
never cut at a tag it contains; and the argument repairs that belong to it."""
import json
import os
import sys
import time
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from maxedcode.models import streaming  # noqa: E402
from maxedcode.tools import tool_validation as v  # noqa: E402
from maxedcode.turn import compact  # noqa: E402
from maxedcode.shelltool import NAME as SHELL  # noqa: E402
from maxedcode.tools import BUILTIN  # noqa: E402
from maxedcode.util import repair_json, split_think  # noqa: E402

Q = '<|"|>'
ARGS = {"path": "C:/a.py", "content": "x = 1\n"}


def qwen(name, **args):
    return "<tool_call>\n<function=" + name + ">\n" + "".join(f"<parameter={k}>\n{x}\n</parameter>\n" for k, x in args.items()) + "</function>\n</tool_call>"


def read(text, specs=BUILTIN):
    calls, rest = v.text_tool_calls(text, "t", specs)
    return [(c["function"]["name"], json.loads(c["function"]["arguments"])) for c in calls], rest


class Formats(unittest.TestCase):
    def test_every_format_gives_the_same_call(self):
        j = json.dumps(ARGS)
        ns = '<{0}function_calls>\n<{0}invoke name="write_file">\n<{0}parameter name="path">C:/a.py</{0}parameter>\n' \
             '<{0}parameter name="content">x = 1\n</{0}parameter>\n</{0}invoke>\n</{0}function_calls>'
        texts = {
            "qwen": "<tool_call>\n<function=write_file>\n<parameter=path>\nC:/a.py\n</parameter>\n<parameter=content>\nx = 1\n\n</parameter>\n</function>\n</tool_call>",
            "qwen without the opening tag": "<function=write_file>\n<parameter=path>\nC:/a.py\n</parameter>\n<parameter=content>\nx = 1\n\n</parameter>\n</function>\n</tool_call>",
            "hermes": f'<tool_call>\n{{"name": "write_file", "arguments": {j}}}\n</tool_call>',
            "glm": "<tool_call>write_file<arg_key>path</arg_key><arg_value>C:/a.py</arg_value><arg_key>content</arg_key><arg_value>x = 1\n</arg_value></tool_call>",
            "invoke": ns.format(""),
            "invoke, prefixed": ns.format("atem:"),
            "deepseek dsml": '<｜DSML｜ calls>\n<｜DSML｜ invoke name="write_file">\n<｜DSML｜ parameter name="path" string="true">C:/a.py</｜DSML｜ parameter>\n'
                             '<｜DSML｜ parameter name="content" string="true">x = 1\n</｜DSML｜ parameter>\n</｜DSML｜ invoke>\n</｜DSML｜ calls>',
            "deepseek v3": f"<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>function<｜tool▁sep｜>write_file\n```json\n{j}\n```<｜tool▁call▁end｜><｜tool▁calls▁end｜>",
            "deepseek v3.1": f"<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>write_file<｜tool▁sep｜>{j}<｜tool▁call▁end｜><｜tool▁calls▁end｜>",
            "mistral": f"[TOOL_CALLS]write_file{j}",
            "mistral args": f"[TOOL_CALLS]write_file[ARGS]{j}",
            "mistral id": f"[TOOL_CALLS]write_file[CALL_ID]abc123def[ARGS]{j}",
            "mistral list": f'[TOOL_CALLS][{{"name": "write_file", "arguments": {j}}}]',
            "kimi": f"<|tool_calls_section_begin|><|tool_call_begin|>functions.write_file:0<|tool_call_argument_begin|>{j}<|tool_call_end|><|tool_calls_section_end|>",
            "gemma": f"<|tool_call>call:write_file{{content:{Q}x = 1\n{Q},path:{Q}C:/a.py{Q}}}<tool_call|>",
            "gpt-oss": f"<|channel|>commentary to=functions.write_file <|constrain|>json<|message|>{j}<|call|>",
        }
        for name, text in texts.items():
            with self.subTest(name):
                self.assertEqual(read(text), ([("write_file", ARGS)], ""))
                self.assertEqual(read("I will write it.\n" + text)[0], [("write_file", ARGS)])
                self.assertTrue(v.broken_text_call(text))

    def test_several_calls_keep_their_order(self):
        text = "First.\n" + qwen("read_file", path="a") + "\n" + qwen("grep", pattern="x", path="b") + "\nthen"
        got, rest = read(text)
        self.assertEqual([n for n, _ in got], ["read_file", "grep"])
        self.assertEqual(rest.split(), ["First.", "then"])

    def test_near_names_and_other_agents_arguments(self):
        got, _ = read('<invoke name="Read"><parameter name="path">a</parameter></invoke>')
        self.assertEqual(got[0][1], {"path": "a"})
        self.assertEqual(v.canonical_tool_name(got[0][0], BUILTIN), "read_file")

    def test_a_tool_nobody_offered_is_not_taken_from_untagged_text(self):
        for text in ('<invoke name="deploy"><parameter name="a">b</parameter></invoke>', '[TOOL_CALLS]deploy{"a": 1}'):
            self.assertEqual(read(text)[0], [])


class Examples(unittest.TestCase):
    def test_shown_calls_do_not_run(self):
        call = qwen(SHELL, command="rm x")
        for text in (f"The format is:\n```\n{call}\n```\nThis is only an example.", f"The format is:\n~~~xml\n{call}\n~~~\nDone.",
                     "Write `<tool_call><function=" + SHELL + "></function></tool_call>` to call a tool.",
                     f"An open block:\n```\n{call}"):
            self.assertEqual(read(text), ([], text))
            self.assertFalse(v.broken_text_call(text), text)

    def test_a_reply_that_is_only_the_block_is_the_call(self):
        self.assertEqual(read("```xml\n" + qwen("read_file", path="a") + "\n```")[0], [("read_file", {"path": "a"})])

    def test_code_blocks_inside_a_written_file_change_nothing(self):
        body = "# Title\n```bash\nnpm i\n```\ntext `code`\n```\nopen"
        self.assertEqual(read(qwen("write_file", path="r.md", content=body))[0], [("write_file", {"path": "r.md", "content": body})])
        got, _ = read(qwen("write_file", path="r.md", content=body) + "\n" + qwen("read_file", path="b"))
        self.assertEqual([n for n, _ in got], ["write_file", "read_file"])

    def test_a_call_only_thought_about(self):
        call = qwen("read_file", path="a")
        self.assertEqual(read(f"<think>maybe {call}</think>The answer is 4.")[0], [])
        self.assertEqual(read(f"<think>I need it. {call}")[0], [("read_file", {"path": "a"})])


class WholeText(unittest.TestCase):
    def test_a_file_that_contains_the_tags(self):
        for body in ("one </parameter> two", "a\n</parameter>\nb", "<parameter=path>\nq\n</parameter>\nend",
                     qwen("read_file", path="inner"), "text\n" + qwen("grep", pattern="p", path="q") + "\nmore",
                     "stray <parameter=foo> opening", "</function> alone", "```\n" + qwen("read_file", path="z") + "\n```"):
            with self.subTest(body):
                self.assertEqual(read(qwen("write_file", path="a.md", content=body))[0], [("write_file", {"path": "a.md", "content": body})])

    def test_never_a_shorter_file(self):
        # the text quotes the very end of a call: where it ends cannot be known, so nothing is written
        text = qwen("write_file", path="a.md", content="x\n</parameter>\n</function>\nthe rest")
        self.assertEqual(read(text)[0], [])
        self.assertTrue(v.broken_text_call(text))

    def test_cut_or_unclosed(self):
        whole = qwen("write_file", path="a.md", content="some text here")
        for cut in (whole[:-40], whole[:len(whole) - 25], whole.replace("some text here\n</parameter>", "some text here")):
            self.assertEqual(read(cut)[0], [], cut)
        self.assertEqual(read('<tool_call>\n{"name": "write_file", "arguments": {"path": "a", "content": "half}')[0], [])

    def test_types_come_from_the_schema(self):
        for body in ('{"a": 1}', "[1, 2]", "true", "null", "12"):
            self.assertEqual(read(qwen("write_file", path="p.json", content=body))[0][0][1]["content"], body)
        got = read(qwen("patch", path="a", blocks='[{"old_text": "a\nb", "new_text": "c"}]'))[0][0][1]
        self.assertEqual(got["blocks"], [{"old_text": "a\nb", "new_text": "c"}])

    def test_speed(self):
        big = "line of text with < and > and ` marks\n" * 20000
        for text in (big, qwen("write_file", path="a", content=big), "<parameter=x>" * 3000, "<tool_call>" * 3000, "`" * 20000,
                     "<|tool_call>call:x{" + "a:{" * 5000, qwen("write_file", path="a", content="</parameter>\n" * 5000)):
            t = time.perf_counter()
            read(text)
            v.broken_text_call(text)
            self.assertLess(time.perf_counter() - t, 2, text[:40])


class Arguments(unittest.TestCase):
    def norm(self, tool, raw, finish=None):
        return v.normalize_tool_arguments(tool, raw if isinstance(raw, str) else json.dumps(raw), BUILTIN, finish)

    def test_edit_names_of_other_agents(self):
        for a, b in (("old_string", "new_string"), ("old_str", "new_str"), ("oldText", "newText")):
            got, _, err = self.norm("edit_file", {"file_path": "a.py", a: "x", b: "y"})
            self.assertIsNone(err)
            self.assertEqual((got["old_text"], got["new_text"]), ("x", "y"))
            got, _, err = self.norm("patch", {"path": "a.py", "blocks": [{a: "x", b: "y"}]})
            self.assertIsNone(err)
            self.assertEqual(got["blocks"], [{"old_text": "x", "new_text": "y"}])
        self.assertEqual(v.canonical_tool_name("str_replace", BUILTIN), "edit_file")
        self.assertEqual(v.canonical_tool_name("Write", BUILTIN), "write_file")

    def test_a_list_sent_as_text_with_real_line_breaks(self):
        got, _, err = self.norm("patch", {"path": "a.py", "blocks": '[{"old_text": "a\nb", "new_text": "c\n\td"}]'})
        self.assertIsNone(err)
        self.assertEqual(got["blocks"], [{"old_text": "a\nb", "new_text": "c\n\td"}])

    def test_backslashes_that_are_no_escapes(self):
        self.assertEqual(repair_json(r'{"path": "C:\Users\new\test.py"}'), {"path": r"C:\Users\new\test.py"})
        self.assertEqual(repair_json(r'{"path": "D:\x\y", "all": true}'), {"path": r"D:\x\y", "all": True})
        self.assertEqual(repair_json(r'{"pattern": "\d+\.py", "on": true}'), {"pattern": r"\d+\.py", "on": True})
        self.assertEqual(repair_json(r'{"a": "x\ny \u0041 \\d"}'), {"a": "x\ny A \\d"})       # valid JSON is left alone

    def test_only_the_last_call_of_a_cut_reply_is_refused(self):
        self.assertEqual([v.last_only("length", i, 3) for i in range(3)], [None, None, "length"])
        self.assertEqual(v.last_only("stop", 0, 3), "stop")
        raw = {"path": "a.py", "content": "x"}
        self.assertIsNone(self.norm("write_file", raw, v.last_only("length", 0, 2))[2])
        self.assertIn("output limit", self.norm("write_file", raw, v.last_only("length", 1, 2))[2])
        broken = self.norm("write_file", '{"path": "a.py", "content": "half', v.last_only("length", 0, 2))[2]
        self.assertIn("cut off", broken)                     # half a text is refused wherever it stands
        self.assertNotIn("hit the output limit", broken)


class Stream(unittest.TestCase):
    def test_a_repeated_name(self):
        self.assertEqual(streaming.add_name("read_file", "read_file"), "read_file")
        self.assertEqual(streaming.add_name("read_", "file"), "read_file")
        self.assertEqual(streaming.add_name("read_file", None), "read_file")
        calls = {}
        for _ in range(2):
            streaming.call_slot(calls, NS(index=0, id="a", function=NS(name="grep", arguments="")))
        self.assertEqual(len(calls), 1)

    def test_thoughts_without_the_opening_tag(self):
        self.assertEqual(split_think("so it is 4\n</think>\n\nIt is 4."), ("so it is 4\n", "\n\nIt is 4."))
        self.assertEqual(split_think("so it is 4.</think>It is 4."), ("so it is 4.", "It is 4."))
        for said in ("The </think> tag ends the thoughts.", "Use `</think>` here.", "no tags"):
            self.assertEqual(split_think(said), ("", said))
        self.assertEqual(split_think("<think>a</think>b"), ("a", "b"))

    def test_a_loaded_skill_is_no_request(self):
        got = compact.user_requests([{"role": "user", "content": '<skill name="x" loaded_by="user">\nlong text\n</skill>'},
                                     {"role": "user", "content": "fix the bug"}])
        self.assertNotIn("long text", str(got))
        self.assertIn("fix the bug", str(got))


if __name__ == "__main__":
    unittest.main()
