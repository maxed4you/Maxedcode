"""grep, glob and the repo map leave out the folders git ignores, and still find what is only there."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from maxedcode.knowledge import repo_map
from maxedcode.tools import fs, gitignore


@unittest.skipUnless(shutil.which("git"), "needs git")
class IgnoredFolders(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name).resolve() / "proj"
        for rel, text in {".gitignore": "/old/\n*.log\n", "app/core.py": "def price():\n    return 1\n", "app/__init__.py": "", "old/core.py": "def price():\n    return 0\n\ndef gone():\n    pass\n",
                          "run.log": "ERROR price missing\n", "app/main.py": "from app.core import price\n", "app/other.py": "from . import core\n"}.items():
            f = self.root / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(self.root)], check=True, capture_output=True)
        gitignore._CACHE.clear()
        self.addCleanup(gitignore._CACHE.clear)
        p = patch.object(fs.shutil, "which", lambda name: None if name == "rg" else shutil.which(name))
        p.start()
        self.addCleanup(p.stop)

    def test_a_copy_in_an_ignored_folder_is_left_out_and_named(self):
        out = fs.tool_grep("def price", str(self.root))
        self.assertIn("core.py", out)
        self.assertNotIn("return 0", out)
        self.assertIn("git ignores them: old/", out)

    def test_what_is_only_there_is_found_and_marked(self):
        out = fs.tool_grep("def gone", str(self.root))
        self.assertTrue(out.startswith("[only in folders git ignores"), out)
        self.assertIn("old", out)
        self.assertEqual(fs.tool_grep("nowhere_at_all", str(self.root)), "No matches.")

    def test_an_ignored_folder_named_as_the_path_is_searched(self):
        self.assertIn("return 0", fs.tool_grep("def price", str(self.root / "old")))

    def test_an_ignored_single_file_is_still_searched(self):
        self.assertIn("run.log", fs.tool_grep("ERROR price", str(self.root), output_mode="files_with_matches"))

    def test_glob_prefers_the_living_files(self):
        out = fs.tool_glob("**/*.py", str(self.root))
        self.assertNotIn(str(self.root / "old"), out)
        self.assertIn("main.py", out)

    def test_outside_a_repository_nothing_changes(self):
        plain = Path(self.dir.name).resolve() / "plain"
        plain.mkdir()
        (plain / "a.py").write_text("x = 1\n", encoding="utf-8")
        self.assertEqual(gitignore.ignored_dirs(plain), frozenset())
        self.assertNotIn("git ignores", fs.tool_grep("x = 1", str(plain)))

    def test_the_repo_map_ranks_the_module_that_is_used(self):
        with patch.object(repo_map, "HOME", Path(self.dir.name) / "home"):
            text = repo_map.build_repo_map(self.root, 400)
        self.assertNotIn("old/", text)
        self.assertLess(text.index("app/core.py"), text.index("app/main.py"))

    def test_methods_have_one_dot(self):
        f = self.root / "app" / "k.py"
        f.write_text("class A:\n    def m(self):\n        pass\n\n    class B:\n        pass\n", encoding="utf-8")
        lines = "\n".join(repo_map._parse_symbols(f)[0])
        self.assertIn("def A.m(self)", lines)
        self.assertIn("class A.B", lines)


if __name__ == "__main__":
    unittest.main()
