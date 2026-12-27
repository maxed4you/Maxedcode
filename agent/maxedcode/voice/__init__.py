"""Voice: talk to maxedcode ("Jarvis"). Everything runs on this PC: speech recognition, the voice, the wake word.

    maxed voice            start it (python -m maxedcode.voice; the first time it installs its packages and models)
    python -m maxedcode.voice stop | status | install | remove | learn | forget

One process owns the microphone and the speakers (service.py), so the window, the terminal and the wake word never
fight for them. It works alone (its own chat, seen in the window as the project "Jarvis") and hands what it hears to
the app window or the terminal while one of them is attached.

    languages.py which recognizer and voice each language has; phrases.json: its stop / yes / no and ready phrases
    text.py      what was said and what to say: wake word, stop / yes / no, echo, markdown -> speech, sentences
    install.py   packages into ~/.maxedcode/voice/lib (not into the user's Python), models into voice/models
    owner.py     whose voice it is: the setting "answer only me"
    engine.py    Silero VAD + the language's recognizer, Supertonic or the Windows voice (speech); CPU only
    audio.py     microphone and speakers, echo cancellation, ducking
    talk.py      the conversation: asleep -> listening -> thinking -> speaking, interruptions, approvals by voice
    talker.py    a second, fast voice for the time a turn runs: answers in a free slot or passes the words on
    brain.py     who answers: a headless turn of its own, or the attached window / terminal
    service.py   the process: a local port for the window and the terminal, the global hotkey, the orb
    client.py    how the rest of maxedcode talks to it (stdlib only, imports nothing heavy)
    orb.py       the small mark that shows what it is doing, with the buttons microphone / new conversation / close
"""
import json
import os
import sys
from contextlib import suppress
from pathlib import Path

from .. import configs

HOME = Path(os.environ.get("AGENT_HOME") or Path.home() / ".maxedcode") / "voice"
LIB = HOME / "lib" / f"py{sys.version_info[0]}{sys.version_info[1]}"      # wheels are per Python version
MODELS = HOME / "models"
WHEELS = HOME / "wheels"                 # packages built on this computer (install.py), used again
SETTINGS = configs.VOICE                 # configs/voice.json: the voice's settings, edited by hand too
STATE = HOME / "service.json"            # {"port", "token", "pid"} of the running service
LOG = HOME / "voice.log"
RUNNING = 3                              # exit code of a second one: the first is loading or closing

DEFAULTS = {
    "language": "",                      # what is spoken with it (languages.py); "" = the window's / the system's
    "word": "",                          # what it wakes up to, several separated by commas; "" = Jarvis, as each language writes it
    "wake": True,                        # listen for the word all the time (off: only the hotkey and the buttons)
    "listen": "always",                  # once called (the name, the talk button, the hotkey): "always" listens without
                                         # the name until the voice is turned off or put to sleep; "name": after
                                         # "follow" seconds of quiet it waits for its name again
    "owner": False,                      # answer only the voice it has learned (owner.py); off: everybody
    "recognizer": "",                    # the speech recognizer (install.ASR); "" = the one of the spoken language
    "speech": "supertonic3",             # the voice that speaks (install.SPEECH)
    "voice": 0,                          # 0-9: the Supertonic voices; -1: the voice built into Windows
    "speed": 1.05,
    "volume": 1.0,
    "steps": 5,                          # Supertonic quality: more is cleaner and slower
    "speak": True,                       # answer aloud
    "side": True,                        # talk while it works: a second request in a free slot of the model server
    "slots": 0,                          # requests the model server takes at once; 0 = ask the server (maxedcode/slots.py)
    "progress": True,                    # say what it is doing when it works silently
    "barge": "any",                      # what interrupts it: "any" speech, only the "word", or "off"
    "pause": 0.55,                       # seconds of silence that end a finished sentence
    "follow": 12,                        # seconds it keeps listening after an answer, without the word
    "mode": "auto",                      # how its own turns run: auto (irreversible things are refused), manual, plan
    "effort": "low",                     # reasoning of its own turns: a spoken answer should come fast
    "hotkey": "ctrl+alt+space",          # "" = none
    "orb": "active",                     # the mark on the screen: "active" while there is something to show, "always", "off"
    "sounds": True,
    "mic": "",                           # part of a device's name; "" = the system's default
    "speaker": "",
    "threads": 4,                        # measured: more is not faster
    "device": "cpu",                     # sherpa-onnx provider: "openvino" for an Intel NPU needs its own build
}
CHOICES = {"listen": ("always", "name"), "orb": ("active", "always", "off"), "barge": ("any", "word", "off"), "mode": ("auto", "manual", "accept-edits", "plan"),
           "effort": ("off", "low", "medium", "high"), "device": ("cpu", "openvino", "cuda", "coreml", "directml")}
RANGES = {"voice": (-1, 9), "speed": (0.6, 1.8), "volume": (0.0, 1.0), "steps": (2, 12), "pause": (0.3, 2.0),
          "follow": (0, 120), "threads": (1, 16), "slots": (0, 64)}


def settings():
    data = dict(DEFAULTS)
    with suppress(OSError, ValueError):
        saved = json.loads(SETTINGS.read_text(encoding="utf-8"))
        for k, v in saved.items():
            with suppress(ValueError):
                data.update(clean({k: v}))
    return data


def clean(changes):
    """Checked settings; ValueError names what is wrong. An unknown name is an error, not a silent no-op."""
    out = {}
    for k, v in changes.items():
        if k not in DEFAULTS:
            raise ValueError(f"unknown setting {k}")
        kind = type(DEFAULTS[k])
        if kind is bool:
            v = v if isinstance(v, bool) else str(v).strip().lower() in ("1", "true", "yes", "on")
        elif kind in (int, float):
            try:
                v = kind(float(v))
            except (TypeError, ValueError):
                raise ValueError(f"{k} must be a number") from None
            low, high = RANGES[k]
            if not low <= v <= high:
                raise ValueError(f"{k} must be {low}..{high}")
        else:
            if k == "orb" and isinstance(v, bool):       # what 1.3.1 and before saved
                v = "active" if v else "off"
            v = str(v).strip()[:200]
            if k in CHOICES and v not in CHOICES[k]:
                raise ValueError(f"{k} must be one of: {', '.join(CHOICES[k])}")
            if k == "word":
                v = v.strip(" ,")
            if k == "language" and v:
                from .languages import LANGS
                if v not in LANGS:
                    raise ValueError(f"language must be one of: {', '.join(LANGS)}")
            if k in ("recognizer", "speech") and v:
                from .install import ASR, SPEECH
                known = ASR if k == "recognizer" else SPEECH
                if v not in known:
                    raise ValueError(f"{k} must be one of: {', '.join(known)}")
        out[k] = v
    return out


def save(changes):
    good = clean(changes)
    data = {}
    with suppress(OSError, ValueError):
        data = json.loads(SETTINGS.read_text(encoding="utf-8"))
    data.update(good)
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, SETTINGS)
    return settings()


def language():
    """The interface language of the window ("ru" / "en"); English until one is picked."""
    with suppress(OSError):
        lang = (Path.home() / ".maxedcode-app" / "lang.txt").read_text(encoding="utf-8").strip()
        if lang in ("ru", "en"):
            return lang
    return "en"
