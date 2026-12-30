"""What a walk through the app window by hand found (2026-11-11), kept from coming back.

* A refused step (plan mode, a result that starts with "[Arguments normalized: ...]") was shown as a success:
  "Changed files: hello.txt +2" and the "+N -M" button over a write that never happened.
* The words pointed at "Settings -> maxedcode", a section the window no longer has (Connection, Browser).
* A server that runs, but whose program is not found here, was offered for download."""
import csv
import re
import unittest
from pathlib import Path

from maxedcode.settings import config

ROOT = Path(__file__).resolve().parents[1]
REFUSED = "[Arguments normalized: path: 'hello.txt' -> 'C:\\\\x...']\nError: plan mode is read-only; describe it"
CASES = [(REFUSED, True), ("Wrote 2 lines to hello.txt", False), ("[note]\n[x]\nError: y", True),
         ("[Arguments normalized: a]\nWrote 3 lines", False), ("[1, 2, 3]", False), ("Error: no", True),
         ("Tool error: x", True), ("exit code 1", True), ("", False)]


class RefusedSteps(unittest.TestCase):
    def test_the_agent_tells_a_refusal_after_a_note(self):
        for text, failed in CASES:
            self.assertEqual(config.step_failed(text), failed, text)

    # the window's stepFailed is tested with the same cases in ui/ (step-info.spec.ts)


class Words(unittest.TestCase):
    """Every place that tells the user where a setting is names a section the window has."""
    OLD = re.compile(r"(Settings|Настройки)\s*(→|->|-|–)\s*maxedcode\b")
    FILES = ["maxedcode/texts.csv", "maxedcode/chrome/extension/_locales/en/messages.json",
             "maxedcode/chrome/extension/_locales/ru/messages.json", "maxedcode/chrome/guide/index.html",
             "maxedcode/tools/browser.py", "install.py", "../README.md"]

    def test_no_word_points_at_the_old_section(self):
        for rel in self.FILES:
            path = ROOT / rel
            if not path.exists():
                continue
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if self.OLD.search(line) and not line.strip().startswith(("//", "#", "/*")):
                    self.fail(f"{rel}:{n}: {line.strip()[:120]}")

    def test_the_sections_named_exist(self):
        texts = {row[0]: row[1:] for row in csv.reader((ROOT / "maxedcode" / "texts.csv").open(encoding="utf-8"))}
        self.assertEqual(texts["connTab"][:2], ["Connection", "Подключение"])
        self.assertEqual(texts["brHead"][:2], ["Browser", "Браузер"])


# Tested in ui/ since the window is Angular: no download offer over a server that runs (launch-panel.spec.ts), a
# menu closes when the window loses the focus or resizes and Escape closes one layer (menu-host.spec.ts), the
# panel's own browser hides under every dialog (browser-view.ts, covered).


if __name__ == "__main__":
    unittest.main()
