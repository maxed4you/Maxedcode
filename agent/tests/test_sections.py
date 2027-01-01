"""configs/: a file for each section of Settings (maxedcode/settings/sections.py) - every option in it, a schema next to each
file, the options of earlier versions moved there, defaults that change, files broken by hand."""
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
_HOME = tempfile.TemporaryDirectory(prefix="maxedcode-sections-tests-")
os.environ.setdefault("AGENT_HOME", _HOME.name)        # never the real ~/.maxedcode

from maxedcode import voice  # noqa: E402
from maxedcode.models import cloud  # noqa: E402
from maxedcode.settings import configs, sections  # noqa: E402


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.dir = self.home / "configs"
        move_old = configs.move_old         # never the config.json an older version left in this copy's agent/
        for p in (patch.object(configs, "DIR", self.dir), patch.dict(os.environ, {"AGENT_HOME": str(self.home)}),
                  patch.object(configs, "move_old", lambda **kw: move_old(**{"program": self.home / "program", **kw}))):
            p.start()
            self.addCleanup(p.stop)

    def put(self, name, data):
        self.dir.mkdir(exist_ok=True)
        (self.dir / f"{name}.json").write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")

    def file(self, name):
        return json.loads((self.dir / f"{name}.json").read_text(encoding="utf-8"))


class Schemas(unittest.TestCase):
    def test_every_option_is_described_and_its_default_is_allowed(self):
        for name in (*sections.FILLED, *sections.OWN):
            for key, rule in sections.options(name).items():
                self.assertTrue(rule.get("description"), f"{name}.{key}")
                if name in sections.FILLED:
                    self.assertIn("default", rule, f"{name}.{key}")
                if "default" in rule:
                    self.assertTrue(sections.valid(rule, rule["default"]), f"{name}.{key}")

    def test_every_json_of_configs_has_one(self):
        for file in (configs.SERVER, configs.SETTINGS, configs.MCP, configs.PERMISSIONS, configs.WINDOW, configs.LAUNCH,
                     configs.ENGINES, configs.MODELS, configs.VOICE, configs.CLOUD, configs.TRUSTED):
            self.assertTrue((sections.SCHEMAS / f"{file.stem}.schema.json").is_file(), file.name)

    def test_they_agree_with_the_code(self):
        rules = sections.options("voice")
        for key, value in voice.DEFAULTS.items():
            self.assertEqual(rules[key]["default"], value, key)
        for key, choices in voice.CHOICES.items():
            self.assertEqual(rules[key]["enum"], list(choices), key)
        for key, (low, high) in voice.RANGES.items():
            self.assertEqual((rules[key]["minimum"], rules[key]["maximum"]), (low, high), key)
        with patch.object(cloud, "CONFIG_PATH", Path(_HOME.name) / "none.json"), patch.dict(os.environ, {"MAXEDCODE_CLOUD": ""}):
            self.assertEqual(sections.defaults("cloud"), cloud.load_config())
        from maxedcode.settings import config
        self.assertEqual(sections.options("general")["web_search"]["enum"], list(config.WEB_SEARCH_ENGINES))


class Prepare(Case):
    def test_a_first_start_writes_every_option_with_its_default(self):
        sections.prepare()
        for name in sections.FILLED:
            data = self.file(name)
            self.assertEqual(data.pop("$schema"), f"./{name}.schema.json")
            self.assertEqual(data.pop("version"), sections.VERSION)
            self.assertEqual(data, sections.defaults(name), name)
        for schema in sections.SCHEMAS.glob("*.json"):
            self.assertEqual((self.dir / schema.name).read_bytes(), schema.read_bytes())
        self.assertFalse((self.dir / ".lock").exists())

    def test_a_second_start_writes_nothing(self):
        sections.prepare()
        before = {f.name: f.stat().st_mtime_ns for f in self.dir.iterdir()}
        sections.prepare()
        self.assertEqual({f.name: f.stat().st_mtime_ns for f in self.dir.iterdir()}, before)

    def test_options_of_earlier_versions_move_to_their_section(self):
        self.put("config", {"base_url": "http://h/v1", "home": "D:/own"})
        self.put("settings", {"auto_update": False, "max_turns": 40, "other_agents": False, "browser_tool": True})
        self.put("app-config", {"lang": "ru", "fontSize": 16, "folders": ["D:/x"], "voiceAuto": True, "theme": "pink"})
        self.put("cloud", {"base_url": "https://api.openai.com/v1", "model": "m"})
        self.put("voice", {"version": 3, "computer_tool": True, "word": "Max"})
        (self.home / "state.json").write_text('{"effort": "high", "sampling": {"temperature": 0.3}}', encoding="utf-8")
        sections.prepare()
        general = self.file("general")
        self.assertEqual((general["auto_update"], general["language"], general["font_size"], general["theme"]), (False, "ru", 16, "dark"))
        self.assertEqual((self.file("connection")["base_url"], self.file("connection")["home"]), ("http://h/v1", "D:/own"))
        self.assertEqual((self.file("answers")["effort"], self.file("answers")["temperature"]), ("high", 0.3))
        self.assertIs(self.file("tools")["other_agents"], False)
        self.assertTrue(self.file("tools")["computer_tool"] and "computer_tool" not in self.file("voice"))      # before 2.3: with the voice
        self.assertEqual(self.file("voice")["word"], "Max")
        self.assertTrue(self.file("browser")["browser_tool"] and self.file("voice")["auto_start"])
        self.assertFalse(self.file("cloud")["enabled"])          # only its switch turns it on
        self.assertEqual({k for k in self.file("settings") if k[0] != "$"}, {"version", "max_turns"})
        self.assertEqual(self.file("app-config")["folders"], ["D:/x"])
        self.assertFalse((self.dir / "config.json").exists())

    def test_a_changed_default_reaches_only_who_never_chose(self):
        sections.prepare()
        sections.write("general", {"theme": "light"})
        new = json.loads(json.dumps(sections._schema("general")))
        new["properties"]["font_size"]["default"] = 15
        new["properties"]["theme"]["default"] = "system"
        new["properties"]["added"] = {"type": "boolean", "description": "x", "default": True}
        shipped = self.home / "schemas"
        shipped.mkdir()
        (shipped / "general.schema.json").write_text(json.dumps(new), encoding="utf-8")
        sections._schema.cache_clear()
        self.addCleanup(sections._schema.cache_clear)
        with patch.object(sections, "SCHEMAS", shipped):
            sections._bring_up("general")
        data = self.file("general")
        self.assertEqual((data["font_size"], data["theme"], data["added"]), (15, "light", True))

    def test_an_older_layout_goes_through_its_steps_and_a_newer_one_is_left_alone(self):
        self.put("chat", {"version": 1, "old_name": "queue"})
        self.put("general", {"version": 99, "theme": "light"})
        with patch.object(sections, "VERSION", 2), patch.dict(sections.STEPS, {
                2: lambda name, data: name == "chat" and data.update(busy_send=data.pop("old_name"))}):
            sections.prepare()
        self.assertEqual((self.file("chat")["busy_send"], self.file("chat")["version"]), ("queue", 2))
        self.assertEqual(self.file("general"), {"version": 99, "theme": "light"})

    def test_cloud_help_is_turned_off_once_and_a_choice_made_later_stays(self):
        self.put("cloud", {"version": 1, "enabled": True, "accounts": [{"id": "default"}]})
        sections.prepare()
        self.assertEqual((self.file("cloud")["enabled"], self.file("cloud")["accounts"]), (False, [{"id": "default"}]))
        sections.write("cloud", {"enabled": True})
        sections.prepare()
        self.assertTrue(self.file("cloud")["enabled"])

    def test_a_file_broken_by_hand_is_left_alone(self):
        self.put("general", '{"theme": "light",}')
        sections.prepare()
        self.assertEqual((self.dir / "general.json").read_text(encoding="utf-8"), '{"theme": "light",}')
        self.assertEqual(sections.get("general")["theme"], "dark")
        with self.assertRaises(ValueError):
            sections.write("general", {"theme": "light"})


class Write(Case):
    def test_options_a_person_added_and_the_header_stay(self):
        self.put("chat", {"mine": 1, "fold": "never"})
        sections.write("chat", {"trace": False, "fold": None})
        data = self.file("chat")
        self.assertEqual((data["mine"], data["trace"], data["fold"], data["$schema"]), (1, False, "done", "./chat.schema.json"))

    def test_many_writers_lose_nothing(self):
        keys = ["details", "fold", "replies", "busy_send"]
        values = {"details": "terse", "fold": "never", "replies": "final", "busy_send": "queue"}
        threads = [threading.Thread(target=sections.write, args=("chat", {k: values[k]})) for k in keys]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual({k: self.file("chat")[k] for k in keys}, values)


if __name__ == "__main__":
    unittest.main()
