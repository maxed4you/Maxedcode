"""The settings a person may change: by hand, in the window, or by asking the agent to. All of them live in one
folder, configs/, next to program/ in an installation (next to agent/ in a git copy), and nothing else lives there:

    general.json, chat.json, connection.json (the model server), answers.json, cloud.json (/cloud; its keys stay
    encrypted in the data folder), tools.json (control of the computer, other agents), mcp.json, hooks.json, permissions.json, voice.json,
    browser.json          a section of Settings each, with every option it has (sections.py)
    <name>.schema.json    what each option of <name>.json means, the values it takes and its default
    settings.json         the agent's settings that have no place in the window: limits, model profiles ...
    app-config.json       the window's own lists: the projects in the sidebar
    launch.json           Start models: program files, ways to start, own engines, model folders, settings, the
                          last starts
    models.json           every program Start models runs (Basalt, Ollama, LM Studio, llama.cpp, own engines): the
                          models each one has, its active model, each model's last context; a model is added by hand
    engines.json          the engines Start models knows by their program's file (Basalt, KoboldCpp, llama-server):
                          their start command, model files, port and options; another one is added by hand here
    trusted_folders.json  folders whose own .maxedcode/settings.json may run commands
    texts.csv             every text of the interface: its key, then one column per language

The data (chats, sessions, memory, models) stays in the data folder (config.HOME). A test, or a copy with data of
its own, names AGENT_HOME: its settings are then in AGENT_HOME/configs; MAXEDCODE_CONFIGS names the folder itself.
Stdlib only: update.py and trust.py read it before anything else is imported.
"""
import os
import shutil
from contextlib import suppress
from pathlib import Path

PROGRAM = Path(__file__).resolve().parents[2]          # program/ (agent/ in a git copy)
SHIPPED_TEXTS = Path(__file__).parents[1] / "texts.csv"      # the texts this version brings


def folder():
    if os.environ.get("MAXEDCODE_CONFIGS"):
        return Path(os.environ["MAXEDCODE_CONFIGS"])
    if os.environ.get("AGENT_HOME"):
        return Path(os.environ["AGENT_HOME"]) / "configs"
    return PROGRAM.parent / "configs"


DIR = folder()
SERVER = DIR / "connection.json"
SETTINGS = DIR / "settings.json"
MCP = DIR / "mcp.json"
PERMISSIONS = DIR / "permissions.json"
WINDOW = DIR / "app-config.json"
LAUNCH = DIR / "launch.json"
ENGINES = DIR / "engines.json"
MODELS = DIR / "models.json"
VOICE = DIR / "voice.json"
CLOUD = DIR / "cloud.json"
TRUSTED = DIR / "trusted_folders.json"
TEXTS = DIR / "texts.csv"


def texts_file():
    """configs/texts.csv when there is one (an installation writes it), else the texts this version brings."""
    return TEXTS if TEXTS.is_file() else SHIPPED_TEXTS


def old_places(program=PROGRAM, folder=None, old=None):
    """[(where a setting was kept before configs/, where it is now)] for a program folder, its configs/ and the data
    folder earlier versions kept the settings in."""
    folder = Path(folder or DIR)
    old = Path(old or os.environ.get("AGENT_HOME") or Path.home() / ".maxedcode")
    return [(folder / "config.json", folder / "connection.json"),
            (Path(program) / "config.json", folder / "connection.json"), (old / "settings.json", folder / "settings.json"),
            (old / "mcp.json", folder / "mcp.json"), (old / "permissions.json", folder / "permissions.json"),
            (old / "app-config.json", folder / "app-config.json"), (old / "launch.json", folder / "launch.json"),
            (old / "voice" / "settings.json", folder / "voice.json"), (old / "cloud_config.json", folder / "cloud.json"),
            (old / "trusted_folders.json", folder / "trusted_folders.json")]


def copy_old():
    """At a start: settings kept where earlier versions kept them are copied into configs/ when it has none yet (a
    first start after an update the installer did not make). Copied, never moved: the installer moves them. Only until
    configs/ has its sections (sections.py): later a deleted file means its defaults, not the old settings again."""
    if (DIR / "general.json").exists():
        return []
    return move_old(copy=True)


def move_old(program=PROGRAM, folder=None, copy=True, old=None):
    """Settings kept where earlier versions kept them come into configs/ (one that is there already wins), copied
    or moved (the installer: into the installation it makes). -> [the files now in configs/]"""
    done = []
    for before, now in old_places(program, folder, old):
        if now.exists() or not before.is_file():
            continue
        with suppress(OSError):
            now.parent.mkdir(parents=True, exist_ok=True)
            if copy and before.parent != now.parent:         # config.json, the name before connection.json, is renamed
                shutil.copy2(before, now)
            else:
                shutil.move(str(before), str(now))
            done.append(now)
    return done
