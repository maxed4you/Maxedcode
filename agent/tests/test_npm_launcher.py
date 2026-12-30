"""bin/maxedcode.js, the npm package's command: the first run installs with nothing asked and goes on to what was typed,
an install made before is used as it is, a newer package updates it, `maxedcode setup` opens the wizard.

The real launcher in a package of its own, with a bootstrap that names this Python and an install.py that only notes
its arguments and makes the program's launcher."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
NODE = shutil.which("node")
INSTALL = '''import json, os, sys
from pathlib import Path
a = sys.argv[1:]
root = Path(a[a.index("--dir") + 1])
with open(os.environ["MX_TEST_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(a) + "\\n")
print("SETUP TALKS")
bin = root / "program" / "bin"
bin.mkdir(parents=True, exist_ok=True)
(root / "program" / "maxedcode").mkdir(exist_ok=True)
(root / "program" / "maxedcode" / "version.py").write_text('VERSION = "2.0.0"')
(bin / "maxed.bat").write_text("@echo off\\necho RAN %*\\n")
(bin / "maxed").write_text('#!/bin/sh\\necho "RAN $*"\\n', newline="\\n")
(bin / "maxed").chmod(0o755)
Path(os.environ["MX_DIRFILE"]).write_text(str(root), encoding="utf-8")
'''


@unittest.skipUnless(NODE and (REPO / "bin" / "maxedcode.js").exists(), "needs Node.js and bin/maxedcode.js")
class NpmLauncher(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.package("2.0.0")
        (self.tmp / "pkg" / "bin").mkdir()
        shutil.copy2(REPO / "bin" / "maxedcode.js", self.tmp / "pkg" / "bin" / "maxedcode.js")
        for name, text in (("agent/install.py", INSTALL),
                           ("installer/bootstrap.ps1", f"[IO.File]::WriteAllText($env:MX_PYFILE, '{sys.executable}')"),
                           ("installer/bootstrap.sh", f"printf '%s' '{sys.executable}' > \"$MX_PYFILE\"\n")):
            (self.tmp / "pkg" / name).parent.mkdir(exist_ok=True)
            (self.tmp / "pkg" / name).write_text(text, encoding="utf-8", newline="\n")
        self.log, self.root = self.tmp / "log.jsonl", self.tmp / "install"

    def package(self, version):
        (self.tmp / "pkg").mkdir(exist_ok=True)
        (self.tmp / "pkg" / "package.json").write_text(json.dumps({"name": "maxedcode", "version": version}))

    def run_it(self, *args):
        """-> (what it printed, the setups that ran since the last call)"""
        self.log.write_text("")
        env = {**os.environ, "HOME": str(self.tmp / "home"), "USERPROFILE": str(self.tmp / "home"),
               "MAXEDCODE_DIR": str(self.root), "MX_TEST_LOG": str(self.log), "MAXEDCODE_ARGS": ""}
        r = subprocess.run([NODE, str(self.tmp / "pkg" / "bin" / "maxedcode.js"), *args], env=env, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip(), [json.loads(x) for x in self.log.read_text(encoding="utf-8").splitlines()]

    def test_the_first_run_asks_nothing_and_runs_what_was_typed(self):
        out, setups = self.run_it("--print", "hi there")
        self.assertEqual(setups, [["--dir", str(self.root), "--brief", "--window-later"]])
        self.assertTrue(out.startswith("RAN --print"), out)           # setup talks on stderr: --print stays clean
        self.assertEqual(self.run_it()[1], [])                        # once

    def test_the_app_gets_its_window_at_once(self):
        self.assertEqual(self.run_it("app")[1], [["--dir", str(self.root), "--brief"]])

    def test_an_install_made_before_is_used_and_updated_only_to_something_newer(self):
        self.run_it()
        (self.tmp / "home" / ".maxedcode" / "npm-install.json").unlink()        # made by install.ps1 or the zip
        self.assertEqual(self.run_it("a")[1], [])
        self.package("1.9.0")
        self.assertEqual(self.run_it("a")[1], [])
        self.package("2.0.1")
        self.assertEqual(self.run_it("a")[1], [["--dir", str(self.root), "--update", "--brief"]])

    def test_setup_opens_the_wizard(self):
        out, setups = self.run_it("setup")
        self.assertEqual(setups, [["--dir", str(self.root)]])
        self.assertIn("is installed in", out)
        self.assertNotIn("RAN", out)


if __name__ == "__main__":
    unittest.main()
