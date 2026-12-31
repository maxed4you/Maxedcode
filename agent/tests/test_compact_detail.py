"""A compaction on a large window (128k and up): it comes late, always fits, and what the work needs is still there after it."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

from maxedcode.settings import config
from maxedcode.shelltool import NAME as SHELL_TOOL
from maxedcode.tools import fs, runners
from maxedcode.turn import compact, headless

GOOD = "# Objective\nport the parser\n# Work State\n## Completed\nlexer.py done\n# Next Move\nwrite tests\n# Relevant Files\nlexer.py"


def call(i, name=SHELL_TOOL, **args):
    import json
    return {"role": "assistant", "content": f"step {i}", "tool_calls": [
        {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


def result(i, text):
    return {"role": "tool", "tool_call_id": f"c{i}", "content": text}


class Detail(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        out = Path(self.dir.name, "outputs")
        self.prefix = [{"role": "system", "content": "SYS"}]
        self.running = []
        for target, name, value in ((config, "CTX_WINDOW", 131_072), (config, "FILL", 0), (headless, "PREFIX", self.prefix), (headless, "HEAD", 1),
                                    (headless, "current_tool_specs", lambda: []), (headless, "USAGE", {}), (headless, "SYSTEM", "SYS"),
                                    (headless, "TODOS", []), (compact, "tool_output_dir", lambda: out), (fs, "tool_output_dir", lambda: out),
                                    (runners, "running_bg", lambda: self.running)):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def client(self, text=GOOD, finish="stop"):
        self.asked = []

        async def create(**kw):
            self.asked.append(kw["messages"])
            return NS(choices=[NS(message=NS(content=text, tool_calls=None), finish_reason=finish)])
        return NS(chat=NS(completions=NS(create=create)))

    def history(self, n, size=9000, start=0):
        m = []
        for i in range(start, start + n):
            m += [call(i, command=f"python job{i}.py"), result(i, f"port of job {i} is {40000 + i}\n" + "x " * (size // 2))]
        return m

    async def test_a_huge_last_step_does_not_push_the_summary_out(self):
        m = self.prefix + [{"role": "user", "content": "port the parser"}] + self.history(40) + [call(99, command="type big.log"), result(99, "y " * 60_000)]
        self.assertTrue(await headless.compact_history(self.client(), m, "s1"))
        asked = str(self.asked[0])
        self.assertEqual(len(self.asked), 1)                    # one request, on the history the server has read
        self.assertNotIn("<transcript>", asked)
        self.assertNotIn("type big.log", asked)
        self.assertIn("Be thorough", asked)
        self.assertEqual(m[-1]["tool_call_id"], "c99")          # and the step itself is there word for word

    async def test_the_last_steps_stay_word_for_word_with_their_calls(self):
        m = self.prefix + [{"role": "user", "content": "port the parser"}] + self.history(60, 4000)
        await headless.compact_history(self.client(), m, "s1")
        tail = m[2:]
        self.assertGreater(len(tail), 6)
        self.assertLess(compact.est_tokens(tail, 0, 0), 131_072 * 9 // 100)
        self.assertEqual(tail[0]["role"], "assistant")
        ids = {c["id"] for x in tail for c in x.get("tool_calls") or []}
        self.assertEqual(ids, {x["tool_call_id"] for x in tail if x["role"] == "tool"})

    async def test_exact_details_survive_two_compactions(self):
        self.running = ["ab12"]
        m = self.prefix + [{"role": "user", "content": "port the parser, never touch legacy.py"},
                           call(500, command="python server.py --port 8123", run_in_background=True), result(500, "Background id ab12: started"),
                           call(501, command="pytest"), result(501, "3 failed; full output saved to C:\\out\\tool-output-7-7.txt")] + self.history(50)
        await headless.compact_history(self.client(), m, "s1")
        m += self.history(50, start=100)
        await headless.compact_history(self.client(), m, "s1")
        body = m[1]["content"]
        for exact in ("never touch legacy.py", "running: ab12 python server.py --port 8123", "tool-output-7-7.txt", "history-s1.txt"):
            self.assertIn(exact, body)
        self.assertEqual(body.count("<also_saved>"), 1)
        full = compact.tool_output_dir() / "history-s1.txt"
        text = full.read_text(encoding="utf-8")
        for i in (0, 7, 101):
            self.assertEqual(text.count(f"port of job {i} is {40000 + i}\n"), 1, i)
        self.assertTrue(fs._trusted_tool_output_file(full))
        self.assertIn("40007", fs.tool_grep("port of job 7 ", str(full)))

    async def test_a_finished_task_is_not_called_running(self):
        m = self.prefix + [{"role": "user", "content": "x"}, call(500, command="python server.py"), result(500, "Background id ab12: started")] + self.history(50)
        await headless.compact_history(self.client(), m, "s1")
        self.assertNotIn("running: ab12", m[1]["content"])

    async def test_a_summary_without_its_end_is_completed_from_the_history(self):
        m = self.prefix + [{"role": "user", "content": "port the parser"}] + self.history(50)
        await headless.compact_history(self.client("# Objective\nport the parser\n# Work State\nlexer"), m, "s1")
        self.assertIn("The summary stopped early", m[1]["content"])
        self.assertIn("python job", m[1]["content"])

    def test_results_are_short_again_in_a_filling_window(self):
        with patch.dict(os.environ):
            for k in ("AGENT_TOOL_OUTPUT_LIMIT", "AGENT_PS_OUT_MAX", "AGENT_PY_OUT_MAX", "AGENT_BG_OUT_MAX"):
                os.environ.pop(k, None)
            compact.fill_pct(30_000, 0, 0, 131_072)
            self.assertEqual(config.output_limit("powershell"), 2 * config.TOOL_OUTPUT_LIMIT)
            compact.fill_pct(90_000, 0, 0, 131_072)
            self.assertEqual(config.output_limit("powershell"), config.TOOL_OUTPUT_LIMIT)

    def test_a_small_window_is_as_before(self):
        with patch.object(config, "CTX_WINDOW", 32_768):
            self.assertEqual(compact.detail(), "")
            self.assertEqual(compact.inplace_room(), compact.INPLACE_ROOM)
            m = self.history(10)
            self.assertEqual(compact.kept_from(m, 0, 18), 18)


if __name__ == "__main__":
    unittest.main()
