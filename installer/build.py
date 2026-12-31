"""Builds everything a release carries into build/. The same on Windows, macOS and Linux: a click on build.cmd (Windows)
or build.command (macOS, Linux), or python installer/build.py.

    build/maxedcode/           the program (made anew every time)
    build/maxedcode.zip        the same, packed by zip_program.py: auto-update (maxedcode/update.py), install.ps1 and
                               install.sh download it from the GitHub release
    build/Maxedcode_setup.zip  on Windows only: Maxedcode_setup.exe with the program inside (setup/setup.ps1) + README.txt

Tests, developer docs and personal data (sessions, keys, indexes) never go in. Electron is not inside: setup downloads
the build for the user's own computer (agent/maxedcode/webapp/electron.py).
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import zip_program

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
AGENT = ROOT / "agent"
BUILD = ROOT / "build"

NOT_SHIPPED = shutil.ignore_patterns(
    # folders
    "tests", "__pycache__", ".git", ".maxedcode", ".pytest_cache", "sessions", ".agent-home", "outputs", "checkpoints",
    "memory", "bg", "tags_cache", "node_modules",
    # files
    "run_all_tests.py", "run_all_tests.bat", "TESTING.md", "*_REPORT.md", "start.bat", "maxed.bat", "configure.bat",
    "settings.json", "config.json", "cloud_config.json", "permissions.json", "state.json", "mcp.json",
    "input_history.jsonl", "*.dpapi", "*.db", "*.pyc", "*.log", "*.bat.old", "*.bak*")
NOT_SHIPPED_DESKTOP = shutil.ignore_patterns("__pycache__", "node_modules", "README.md")
PERSONAL = ("*.db", "*.dpapi", "config.json", "*.jsonl")


def windows_setup(app):
    """build/Maxedcode_setup.zip: the setup exe, compiled and signed by Windows' own tools."""
    script = HERE / "setup" / "setup.ps1"
    # started from PowerShell 7 (release.yml), Windows PowerShell got its module folders too and loaded the wrong modules:
    # the certificate store then had no -CodeSigningCert. Without the variable it takes its own.
    env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    if subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                       "-App", str(app), "-Out", str(BUILD)], env=env).returncode:
        sys.exit("Maxedcode_setup.zip was not built (see above)")


def build():
    sys.path.insert(0, str(AGENT))
    import install
    if not install.window_page():         # ui/ (Angular), built when it is missing or older than its source
        sys.exit(1)
    app = BUILD / "maxedcode"
    if app.exists():
        shutil.rmtree(app)
    shutil.copytree(AGENT, app, ignore=NOT_SHIPPED)
    shutil.copytree(ROOT / "desktop", app / "desktop", ignore=NOT_SHIPPED_DESKTOP)
    for name in ("bootstrap.ps1", "bootstrap.sh"):       # the first step of a setup: finds or installs Python
        shutil.copy2(HERE / name, app / name)
    personal = [str(path) for pattern in PERSONAL for path in app.rglob(pattern)]
    if personal:
        sys.exit("Personal data in build/maxedcode, build stopped: " + ", ".join(personal))
    zip_program.pack(app, BUILD / "maxedcode.zip")
    if os.name == "nt":
        windows_setup(app)
    print(f"\n  Done: {BUILD}\n    " + "\n    ".join(sorted(p.name for p in BUILD.glob("*.zip"))))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")      # npm prints characters a redirected output may not have
    build()
