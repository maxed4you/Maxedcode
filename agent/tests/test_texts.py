"""The interface texts and the window's settings file.

texts.csv (maxedcode/texts.csv) holds every interface text in every language: key, en, ru (a new language is one
more column). Python reads it with maxedcode/settings/texts.py, the desktop window with desktop/electron/texts.js: both must
give the same text for every key. No translation lives in the code itself.

The window's settings (general.json, chat.json, app-config.json ... in configs/) are what the user picks in the window, editable by hand
(maxedcode/webapp/app_config.py, GET / POST /api/app-config).
"""
import csv
import http.client
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

_HOME = tempfile.TemporaryDirectory(prefix="maxedcode-texts-tests-")
os.environ["AGENT_HOME"] = _HOME.name

from maxedcode.settings import configs, texts                         # noqa: E402
from maxedcode.webapp import app_config, server          # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
ELECTRON = ROOT / "desktop" / "electron"
CYRILLIC = re.compile("[\u0400-\u04FF]")


def rows():
    with open(texts.FILE, encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


class CsvFileTests(unittest.TestCase):
    def test_key_english_russian_then_one_row_per_text(self):
        table = rows()
        self.assertEqual(table[0][:3], ["key", "en", "ru"])
        for n, row in enumerate(table[1:], 2):
            self.assertEqual(len(row), len(table[0]), f"line {n}: {row[:1]}")
            self.assertTrue(row[0] and row[1], f"line {n}: a key and its English text are needed: {row[:2]}")

    def test_every_key_once(self):
        keys = [row[0] for row in rows()[1:]]
        doubled = sorted({k for k in keys if keys.count(k) > 1})
        self.assertEqual(doubled, [])

    def test_each_language_names_itself(self):
        self.assertEqual(texts.languages()[:2], ["en", "ru"])
        self.assertEqual((texts.text("languageName", "en"), texts.text("languageName", "ru")), ("English", "Русский"))

    def test_english_cells_are_english(self):
        for row in rows()[1:]:
            self.assertIsNone(CYRILLIC.search(row[1]), f"{row[0]}: Russian in the English column")


class PythonMapperTests(unittest.TestCase):
    def test_a_text_in_each_language_and_english_for_any_other(self):
        self.assertEqual(texts.text("window.cancel", "ru"), "Отмена")
        self.assertEqual(texts.text("window.cancel", "en"), "Cancel")
        self.assertEqual(texts.text("window.cancel", "de"), "Cancel")           # no German column: English

    def test_a_missing_key_shows_itself(self):
        self.assertEqual(texts.text("no.such.key", "ru"), "no.such.key")

    def test_placeholders_are_filled_in(self):
        self.assertEqual(texts.text("window.stillWorking", "en", n=3), "maxedcode is still working (chats: 3).")
        self.assertIn("{n}", texts.text("window.stillWorking", "en"))           # nothing given: left as it is

    def test_a_system_variant_wins_on_its_system(self):
        table = (["en", "ru"], {"open": {"en": "Explorer", "ru": "Проводник"}, "open.mac": {"en": "Finder", "ru": "Finder"}})
        with patch.object(texts, "table", return_value=table):
            with patch.object(texts.sys, "platform", "darwin"):
                self.assertEqual(texts.text("open", "ru"), "Finder")
                self.assertEqual(texts.for_language("ru")["open"], "Finder")
            with patch.object(texts.sys, "platform", "win32"):
                self.assertEqual(texts.text("open", "ru"), "Проводник")
                self.assertEqual(texts.for_language("ru")["open"], "Проводник")

    def test_every_text_of_a_language(self):
        ru = texts.for_language("ru")
        self.assertEqual(len(ru), len(rows()) - 1)
        self.assertEqual(ru["window.cancel"], "Отмена")


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class JavaScriptMapperTests(unittest.TestCase):
    """desktop/electron/texts.js reads the same file by the same rules as texts.py."""

    def node(self, script):
        r = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_quotes_commas_and_line_breaks(self):
        got = self.node("const {parseCsv} = require('./desktop/electron/texts');"
                        "console.log(JSON.stringify(parseCsv('key,en\\r\\na,\"x, \"\"y\"\"\\nz\"\\nb,plain\\n')))")
        self.assertEqual(got, [["key", "en"], ["a", 'x, "y"\nz'], ["b", "plain"]])

    def test_both_mappers_agree_on_every_text(self):
        for lang in ("en", "ru", "de"):
            got = self.node("const fs = require('fs'); const {textsFor} = require('./desktop/electron/texts');"
                            "const t = textsFor(fs.readFileSync('agent/maxedcode/texts.csv', 'utf8'), "
                            f"'{lang}', 'win'); const out = {{}};"
                            f"for (const k of {json.dumps([r[0] for r in rows()[1:]])}) out[k] = t.get(k);"
                            "console.log(JSON.stringify(out))")
            with patch.object(texts.sys, "platform", "win32"):
                expected = {key: texts.text(key, lang) for key in got}
            self.assertEqual(got, expected, lang)

    def test_languages_and_their_names(self):
        got = self.node("const fs = require('fs'); const {textsFor} = require('./desktop/electron/texts');"
                        "const t = textsFor(fs.readFileSync('agent/maxedcode/texts.csv', 'utf8'), 'ru');"
                        "console.log(JSON.stringify([t.languages, t.names.ru]))")
        self.assertEqual(got, [texts.languages(), "Русский"])


class NoTranslationsInCodeTests(unittest.TestCase):
    def test_the_desktop_window_keeps_its_texts_in_the_csv(self):
        for f in ELECTRON.glob("*.js"):
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                self.assertIsNone(CYRILLIC.search(line), f"{f.name}:{n}: {line.strip()[:80]}")

    def test_every_key_the_desktop_window_uses_is_in_the_csv(self):
        keys = {row[0] for row in rows()[1:]}
        for f in ELECTRON.glob("*.js"):
            used = set(re.findall(r"(?:text|failure)\('([\w.]+)'", f.read_text(encoding="utf-8")))
            self.assertEqual(used - keys, set(), f.name)


class AppConfigTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        self.patch = patch.object(configs, "DIR", self.root)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.dir.cleanup()

    def test_one_key_at_a_time_sorted_and_indented_for_hand_editing(self):
        self.assertEqual(app_config.read()["theme"], "dark")            # nothing on the disk: the defaults
        app_config.save("theme", "light")
        app_config.save("lang", "ru")
        app_config.save("busySend", "queue")
        app_config.save("folders", ["C:\\work", "D:\\проект"])
        got = app_config.read()
        self.assertEqual((got["folders"], got["lang"], got["theme"], got["busySend"], got["fontSize"]),
                         (["C:\\work", "D:\\проект"], "ru", "light", "queue", 14))
        general = json.loads((self.root / "general.json").read_text(encoding="utf-8"))
        self.assertEqual((general["language"], general["theme"], general["font_size"]), ("ru", "light", 14))
        self.assertEqual(json.loads((self.root / "chat.json").read_text(encoding="utf-8"))["busy_send"], "queue")
        text = (self.root / "app-config.json").read_text(encoding="utf-8")
        self.assertIn('\n  "folders": [', text)
        self.assertIn("D:\\\\проект", text)                    # readable, not \\u escapes

    def test_none_is_the_default_again(self):
        app_config.save("theme", "light")
        app_config.save("theme", None)
        app_config.save("sort", "name")
        app_config.save("sort", None)
        self.assertEqual(app_config.read()["theme"], "dark")
        self.assertNotIn("name", app_config.read().values())

    def test_a_value_an_option_cannot_have_is_refused(self):
        for key, value in (("theme", "pink"), ("fontSize", 99), ("trace", "yes")):
            with self.assertRaises(ValueError):
                app_config.save(key, value)
        self.assertFalse((self.root / "general.json").exists())

    def test_a_hand_edit_is_read_at_the_next_load(self):
        (self.root / "general.json").write_text('{"font_size": 16, "theme": "pink"}', encoding="utf-8")
        self.assertEqual((app_config.read()["fontSize"], app_config.read()["theme"]), (16, "dark"))

    def test_a_file_broken_by_hand_is_kept_not_lost(self):
        (self.root / "general.json").write_text('{"theme": "light",}', encoding="utf-8")       # a trailing comma
        self.assertEqual(app_config.read()["theme"], "dark")
        app_config.save("lang", "ru")
        self.assertEqual(app_config.read()["lang"], "ru")
        self.assertEqual((self.root / "general.json.broken").read_text(encoding="utf-8"), '{"theme": "light",}')

    def test_bad_keys_and_a_huge_value_are_refused(self):
        for key in ("", None, 5, "k" * 101):
            with self.assertRaises(ValueError):
                app_config.save(key, 1)
        with self.assertRaises(ValueError):
            app_config.save("drafts", "x" * 2_000_000)
        self.assertFalse((self.root / "app-config.json").exists())


class ServerRouteTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.patch = patch.object(configs, "DIR", Path(self.dir.name))
        self.patch.start()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.patch.stop()
        self.dir.cleanup()

    def ask(self, method, path, body=None, cookie=True):
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        headers = {"Cookie": f"{server.COOKIE}={server.TOKEN}"} if cookie else {}
        c.request(method, path, json.dumps(body) if body is not None else None, headers)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, json.loads(data) if data.startswith(b"{") else data

    def test_texts_of_a_language(self):
        status, got = self.ask("GET", "/api/texts?lang=ru")
        self.assertEqual(status, 200)
        self.assertEqual(got["lang"], "ru")
        self.assertEqual(got["texts"]["window.cancel"], "Отмена")
        self.assertEqual(got["languages"][:2], [{"code": "en", "name": "English"}, {"code": "ru", "name": "Русский"}])
        self.assertEqual(self.ask("GET", "/api/texts?lang=en", cookie=False)[0], 401)

    def test_the_settings_file_through_the_server(self):
        self.assertEqual(self.ask("GET", "/api/app-config")[1]["theme"], "dark")
        self.assertEqual(self.ask("POST", "/api/app-config", {"key": "theme", "value": "light"}), (200, {"ok": True}))
        self.assertEqual(self.ask("GET", "/api/app-config")[1]["theme"], "light")
        self.assertEqual(self.ask("POST", "/api/app-config", {"key": "", "value": 1})[0], 400)
        self.assertEqual(self.ask("POST", "/api/app-config", {"key": "theme", "value": 1}, cookie=False)[0], 401)


if __name__ == "__main__":
    unittest.main()
