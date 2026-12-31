"""Where a delete lands (tools/deletes.py): AUTO mode asks before one that leaves the project and the temp folder.
The commands here are only read by the rules, never run."""
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

from maxedcode.shelltool import NAME as SHELL
from maxedcode.tools import deletes, permissions, runners

TEMP = tempfile.gettempdir()


@unittest.skipIf(os.name != "nt", "Windows paths")
class OutsideDeletes(unittest.TestCase):
    def setUp(self):
        base = os.path.join(os.environ.get("SystemDrive", "C:") + os.sep, "mx-not-there")
        self.home, self.project = os.path.join(base, "me"), os.path.join(base, "me", "work", "proj")
        self.live = None
        for p in (patch.object(deletes, "_home", lambda: self.home),
                  patch.object(permissions.os, "getcwd", lambda: self.project),
                  patch.object(runners, "shell_location", lambda: self.live),
                  patch.dict(os.environ, {"USERPROFILE": self.home, "TEMP": TEMP})):
            p.start()
            self.addCleanup(p.stop)

    def asks(self, command):
        return permissions.dangerous(SHELL, command) in permissions.SERIOUS

    def test_deletes_outside_the_project_ask(self):
        h = self.home
        for c in (f"Remove-Item {h}\\Documents -Recurse -Force",
                  "cd C:\\; Remove-Item * -Recurse -Force",
                  "$d='C:\\'; Remove-Item $d -Recurse -Force",
                  "Remove-Item ..\\other -Recurse",
                  "Remove-Item ~\\Desktop\\*.docx",
                  "Remove-Item \"$env:USERPROFILE\\Pictures\" -r",
                  "Remove-Item ${env:USERPROFILE}\\x -Recurse",
                  f"Remove-Item build,{h}\\Music -Recurse",
                  f"Remove-Item -Path:{h}\\Music -Recurse",
                  f"Get-ChildItem {h}\\Documents -Recurse | Remove-Item -Force",
                  f"gci {h}\\Documents | % {{ Remove-Item $_.FullName }}",
                  f"foreach ($f in Get-ChildItem {h}\\Documents) {{ Remove-Item $f }}",
                  f"gci {h} | % Delete",
                  f"[IO.Directory]::Delete('{h}\\Documents', $true)",
                  f"cmd /c \"rd /s /q {h}\\Documents\"",
                  f"powershell -Command \"Remove-Item {h}\\Documents -Recurse\"",
                  f"python -c \"import shutil; shutil.rmtree(r'{h}\\Documents')\"",
                  f"robocopy C:\\empty {h}\\Documents /MIR",
                  "Remove-Item HKCU:\\Software\\Foo",
                  f"Remove-Item (Join-Path '{h}' 'Documents') -Recurse",
                  f"$p = Join-Path '{h}' 'Documents'; Remove-Item $p -Recurse",
                  "Remove-Item $unknown -Recurse -Force",
                  "Remove-Item . -Recurse -Force",
                  "Remove-Item * -Recurse",
                  "Remove-Item .git -Recurse -Force",
                  f"Remove-Item {TEMP}\\* -Recurse",
                  "Remove-Item __pycache__\\..\\..\\other -Recurse"):
            self.assertTrue(self.asks(c), c)

    def test_ordinary_deletes_still_run_in_auto(self):
        for c in ("Remove-Item build -Recurse -Force",
                  "Remove-Item .\\dist\\* -Recurse",
                  "Remove-Item *.log",
                  f"Remove-Item {self.project}\\dist -Recurse -Force",
                  "cd src; Remove-Item a.txt",
                  "Remove-Item \"$env:TEMP\\probe\" -Recurse -Force",
                  "$t = Join-Path $env:TEMP 'x'; Remove-Item $t -Recurse -Force",
                  "Get-ChildItem build -Recurse | Remove-Item -Force",
                  "Get-ChildItem -Filter *.tmp | Remove-Item",
                  "$out='build'; Remove-Item $out -Recurse",
                  "Push-Location ..; Pop-Location; Remove-Item old.txt",
                  "Remove-Item a.txt -ErrorAction SilentlyContinue; python run.py",
                  "rd /s /q node_modules",
                  "git rm old.txt"):
            self.assertFalse(self.asks(c), c)

    def test_the_folder_of_the_live_shell_counts(self):
        self.assertFalse(self.asks("Remove-Item logs -Recurse"))
        self.live = self.home + "\\Documents"          # `cd ~\Documents` in an earlier call
        self.assertTrue(self.asks("Remove-Item logs -Recurse"))

    def test_started_in_the_home_folder_nothing_there_is_the_project(self):
        self.project = self.home
        self.assertTrue(self.asks("Remove-Item Documents -Recurse"))
        self.assertFalse(self.asks("Remove-Item $env:TEMP\\x -Recurse"))

    def test_a_named_file_in_another_repository_is_ordinary_work(self):
        repo = tempfile.mkdtemp(dir=os.path.dirname(os.path.abspath(__file__)))
        self.addCleanup(shutil.rmtree, repo, True)
        os.mkdir(os.path.join(repo, ".git"))
        self.assertFalse(self.asks(f"cd '{repo}'; Remove-Item probe.py"))
        self.assertTrue(self.asks(f"cd '{repo}'; Remove-Item src -Recurse"))
        self.assertTrue(self.asks(f"Remove-Item '{repo}\\.git\\index'"))

    def test_python_snippets(self):
        h = self.home.replace("\\", "/")
        for c in (f"import shutil\nshutil.rmtree('{h}/Documents')",
                  f"import shutil\nd = '{h}'\nshutil.rmtree(d + '/x')",
                  f"import os\nfor r, d, f in os.walk('{h}'):\n    for x in f:\n        os.remove(os.path.join(r, x))",
                  f"from pathlib import Path\nfor p in Path('{h}').rglob('*.txt'):\n    p.unlink()",
                  "import shutil\nshutil.rmtree(where())",
                  "import subprocess\nsubprocess.run(['git', 'reset', '--hard'])",
                  f"import os\nos.chdir('{h}')\nimport shutil\nshutil.rmtree('Documents')"):
            self.assertIn(permissions.dangerous_python(c, auto=True), permissions.SERIOUS, c)
        for c in ("import shutil\nshutil.rmtree('build')",
                  "import tempfile, shutil\nd = tempfile.mkdtemp()\nshutil.rmtree(d)",
                  "import os\nos.remove('a.txt')",
                  "from pathlib import Path\nfor p in Path('logs').glob('*.log'):\n    p.unlink()",
                  "import subprocess\nsubprocess.run(['git', 'status'])"):
            self.assertNotIn(permissions.dangerous_python(c, auto=True), permissions.SERIOUS, c)


class OtherRules(unittest.TestCase):
    def test_git_forms_that_lose_work_ask(self):
        for c in ("git.exe reset --hard", "& \"C:\\Program Files\\Git\\cmd\\git.exe\" reset --hard",
                  "git -C \"C:\\my repo\" reset --hard", "git clean --force -d", "git checkout -- .", "git checkout .",
                  "git restore .", "git restore --staged --worktree .", "git checkout -f main",
                  "git switch --discard-changes main", "git stash drop", "git stash clear", "git branch -D x",
                  "git push origin --delete main", "git push origin :main", "git push --mirror"):
            self.assertIn(permissions.dangerous(SHELL, c), permissions.SERIOUS, c)
        for c in ("git checkout -- a.py", "git checkout main", "git checkout -b fix", "git restore --staged .",
                  "git restore a.py", "git stash", "git stash pop", "git branch -d done", "git push origin HEAD:main",
                  "git push -u origin main", "git commit -m \"document git push --force\"",
                  "Write-Output 'git reset --hard is dangerous'", "git diff ."):
            self.assertIsNone(permissions.dangerous(SHELL, c), c)

    def test_a_printed_command_that_is_piped_or_evaluated_still_counts(self):
        for c in ("Write-Output 'git reset --hard' | iex", "git commit -m \"$(git reset --hard)\""):
            self.assertIsNotNone(permissions.dangerous(SHELL, c), c)

    @unittest.skipIf(os.name != "nt", "Windows programs")
    def test_system_commands_ask(self):
        for c in ("format D: /q", "Clear-Disk -Number 1", "Stop-Computer -Force", "Restart-Computer",
                  "shutdown /s /t 0", "reg delete HKCU\\Software\\Foo /f", "setx PATH \"C:\\x\""):
            self.assertIn(permissions.dangerous(SHELL, c), permissions.SERIOUS, c)
        for c in ("shutdown /a", "reg query HKCU\\Software", "Get-Date -Format D:", "npm run format",
                  "Write-Output 'restart: Restart-Computer'", "setx MYVAR 1"):
            self.assertIsNone(permissions.dangerous(SHELL, c), c)

    @unittest.skipIf(os.name != "nt", "Windows default protected paths")
    def test_reading_a_protected_path_is_allowed_and_writing_it_is_not(self):
        with patch.object(permissions, "load", return_value={"allow": [], "deny": [], "ask": []}):
            for c in ("Get-Content .env", "git show HEAD:.env", "Set-Content .env.example x",
                      "Get-Content C:\\Users\\me\\AppData\\Roaming\\npm\\x.js"):
                self.assertNotEqual(permissions.check(SHELL, c), "deny", c)
            for c in ("cmd /c \"echo x> .env\"", "python -c \"open('.env','w').write('x')\"",
                      "Set-Content \"$env:APPDATA\\x\" y"):
                self.assertEqual(permissions.check(SHELL, c), "deny", c)


if __name__ == "__main__":
    unittest.main()
