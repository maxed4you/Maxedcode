"""configs/: every setting a person may change in one folder next to the program (maxedcode/settings/configs.py), the
settings of earlier versions brought there, and texts.csv kept across updates with the person's own changes."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
_HOME = tempfile.TemporaryDirectory(prefix="maxedcode-configs-tests-")
os.environ.setdefault("AGENT_HOME", _HOME.name)        # never the real ~/.maxedcode

from maxedcode.settings import configs, texts  # noqa: E402


class Folder(unittest.TestCase):
    def test_next_to_the_program_unless_a_home_or_the_folder_is_named(self):
        with patch.dict(os.environ, {"AGENT_HOME": "", "MAXEDCODE_CONFIGS": ""}):
            self.assertEqual(configs.folder(), configs.PROGRAM.parent / "configs")
        with patch.dict(os.environ, {"AGENT_HOME": "/h", "MAXEDCODE_CONFIGS": ""}):
            self.assertEqual(configs.folder(), Path("/h") / "configs")
        with patch.dict(os.environ, {"AGENT_HOME": "/h", "MAXEDCODE_CONFIGS": "/c"}):
            self.assertEqual(configs.folder(), Path("/c"))


class OldSettings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.program, self.folder, self.old = root / "program", root / "configs", root / "data"
        (self.old / "voice").mkdir(parents=True)
        self.program.mkdir()
        (self.program / "config.json").write_text('{"base_url": "x"}', encoding="utf-8")
        (self.old / "settings.json").write_text('{"auto_update": false}', encoding="utf-8")
        (self.old / "voice" / "settings.json").write_text('{"language": "ru"}', encoding="utf-8")
        (self.old / "cloud_config.json").write_text("{}", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_setup_moves_them_under_their_new_names(self):
        done = configs.move_old(self.program, self.folder, copy=False, old=self.old)
        self.assertEqual(sorted(f.name for f in done), ["cloud.json", "connection.json", "settings.json", "voice.json"])
        self.assertEqual((self.folder / "voice.json").read_text(encoding="utf-8"), '{"language": "ru"}')
        self.assertFalse((self.old / "settings.json").exists())
        self.assertFalse((self.program / "config.json").exists())

    def test_a_start_copies_them_and_one_already_there_wins(self):
        self.folder.mkdir()
        (self.folder / "settings.json").write_text('{"mine": 1}', encoding="utf-8")
        configs.move_old(self.program, self.folder, copy=True, old=self.old)
        self.assertEqual((self.folder / "settings.json").read_text(encoding="utf-8"), '{"mine": 1}')
        self.assertTrue((self.old / "settings.json").exists())
        self.assertTrue((self.folder / "connection.json").exists() and (self.program / "config.json").exists())


class Texts(unittest.TestCase):
    BEFORE = [["key", "en", "ru"], ["a", "Open", "Открыть"], ["b", "Old", "Старый"], ["gone", "x", "x"]]
    MINE = [["key", "en", "ru", "de"], ["a", "Open", "Открой!", "Öffnen"], ["b", "Old", "Старый", ""],
            ["gone", "x", "x", ""], ["mine", "My", "Моё", "Mein"]]
    NOW = [["key", "en", "ru"], ["a", "Open file", "Открыть файл"], ["b", "New", "Новый"], ["c", "C", "Ц"]]

    def test_an_update_keeps_what_the_person_changed_and_brings_the_rest(self):
        self.assertEqual(texts.merge(self.BEFORE, self.MINE, self.NOW), [
            ["key", "en", "ru", "de"],
            ["a", "Open file", "Открой!", "Öffnen"],      # their Russian and their German stay, the English is new
            ["b", "New", "Новый", ""],                    # never touched: this version's words
            ["c", "C", "Ц", ""],                          # a new text
            ["mine", "My", "Моё", "Mein"]])               # their own key; "gone" left with the version that dropped it

    def test_the_first_install_takes_this_versions_texts(self):
        self.assertEqual(texts.merge([], [], self.NOW), self.NOW)

    def test_the_configs_copy_is_read_when_it_is_there(self):
        with tempfile.TemporaryDirectory() as d:
            mine = Path(d, "texts.csv")
            texts.write_rows([["key", "en", "ru"], ["newChat", "Fresh chat", "Свежий чат"]], mine)
            with patch.object(configs, "TEXTS", mine):
                self.assertEqual(texts.text("newChat", "ru"), "Свежий чат")
            with patch.object(configs, "TEXTS", Path(d, "none.csv")):
                self.assertEqual(texts.text("newChat", "en"), "New session")


if __name__ == "__main__":
    unittest.main()
