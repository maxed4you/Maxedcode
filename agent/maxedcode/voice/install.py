"""The voice's packages and models, fetched when the user turns the voice on (320 MB for Russian, 650 MB to 1 GB for
another language: only the recognizer of the chosen language is fetched).

Packages go into a folder of their own (~/.maxedcode/voice/lib): the user's Python stays as it was, a system Python
that refuses pip works too, and `remove` leaves nothing behind. Every model is checked by its SHA-256.
"""
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from contextlib import suppress
from pathlib import Path

from . import LIB, MODELS, WHEELS

# What the voice needs: recognition and speech, the sound devices, and numpy.
PACKAGES = ("sherpa-onnx==2.0.4", "sounddevice==0.5.6", "numpy>=1.26")
# What it does better with: WebRTC's echo canceller. PyPI has no build of it for Windows on ARM: there it is built on
# this computer when a compiler is here (about a minute; kept in WHEELS for the next install), else the voice's own
# canceller and its suppressor (echo.py) do its work.
OPTIONAL = ("pywebrtc-audio==0.2.0",)
BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
# Recognizers (speech to text): name -> (folder, bytes, sha256). languages.py says which one a language uses; the
# setting "recognizer" picks another one. The names are what the window shows them as (RECOGNIZER_NAMES).
ASR = {
    "giga": ("sherpa-onnx-nemo-transducer-punct-giga-am-v4-ru-en-2026-11-28", 166999918,        # GigaAM v4 (MIT)
             "e4221f872c942dd8b552df3c855eb7a7a01ab11893a0aceae7578bef2b5b2b23"),
    "parakeet": ("sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8", 488251891,                       # NVIDIA Parakeet v3 (CC-BY-4.0)
                 "a2bc508667e1016024d4a335627c1f3d866a0b9e70a2279fed299b18e756e3d1"),
    "sense": ("sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17", 163002883,             # SenseVoice (FunASR model license)
              "7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e"),
    "qwen": ("sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25", 878702423,                           # Qwen3-ASR (Apache-2.0)
             "393f8a14e2f5fb96746aaab342997a40641001fbd5bf9592a080a8329178ee96"),
}
RECOGNIZER_NAMES = {"giga": "GigaAM v4", "parakeet": "Parakeet v3", "sense": "SenseVoice", "qwen": "Qwen3-ASR"}

# Voices that speak (text to speech): name -> (folder, bytes, sha256, shown as). The setting "speech" picks one;
# a new one needs its loader in engine.py too (SPEAKERS there).
SPEECH = {
    "supertonic3": ("sherpa-onnx-supertonic-3-tts-int8-2026-05-11", 128774318,            # Supertonic 3 (weights: OpenRAIL-M)
                    "82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427", "Supertonic 3"),
}
DEFAULT_SPEECH = "supertonic3"
VAD = ("vad", "asr-models/silero_vad.onnx", 643854, "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6")

# whose voice it is (owner.py): fetched when the user has it learn their voice. 3D-Speaker CAM++ (Apache-2.0); the
# folder's name is misspelt there
SPEAKER = ("speaker", "speaker-recongition-models/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx", 28281165,
           "53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b")


def recognizer(cfg, lang):
    """The recognizer used: the one the settings pick, else the one of the spoken language."""
    from .languages import LANGS
    return cfg.get("recognizer") if cfg.get("recognizer") in ASR else LANGS[lang][1]


def speech(cfg):
    """The voice that speaks: the one the settings pick, else the first one."""
    return cfg.get("speech") if cfg.get("speech") in SPEECH else DEFAULT_SPEECH


def speech_file(name):
    """The download of a voice that speaks. The first one keeps its first name ("tts"): its download stays ready."""
    folder, size, sha, _ = SPEECH[name]
    return ("tts" if name == DEFAULT_SPEECH else name, f"tts-models/{folder}.tar.bz2", size, sha)


def files(lang=None):
    """[(name, address, bytes, sha256)] the voice needs for a language (None: the one in the settings)."""
    from . import settings
    from .languages import chosen
    cfg = settings()
    kind = recognizer(cfg, lang or chosen(cfg))
    folder, size, sha = ASR[kind]
    return (VAD, speech_file(speech(cfg)), (kind, f"asr-models/{folder}.tar.bz2", size, sha))


def catalog():
    """The models the window offers: each recognizer and voice, its size in MB and whether it is downloaded."""
    return {"recognizers": [{"id": k, "name": RECOGNIZER_NAMES.get(k, k), "mb": round(v[1] / 1e6), "ready": model_ready(k)}
                            for k, v in ASR.items()],
            "speech": [{"id": k, "name": v[3], "mb": round(v[1] / 1e6), "ready": model_ready(speech_file(k)[0])}
                       for k, v in SPEECH.items()]}


def packages_ready():
    """The needed packages are installed, these versions (an optional one may be missing: it has no build here)."""
    with suppress(OSError):
        return set(PACKAGES) <= set((LIB / ".ready").read_text(encoding="utf-8").splitlines())
    return False


def model_ready(name):
    return (MODELS / f"{name}.ready").is_file() or name == "giga" and (MODELS / "asr.ready").is_file()    # its first name


def ready():
    """Everything recognition and speech need is here."""
    return packages_ready() and all(model_ready(f[0]) for f in files())


def need():
    """Megabytes still to download (the packages are ~40 MB)."""
    return round((0 if packages_ready() else 40) + sum(f[2] for f in files() if not model_ready(f[0])) / 1e6)


def install_packages(say):
    """The packages into a folder of their own (LIB), only ready-made builds: the needed ones, then the optional
    ones (built here when PyPI has none for this computer and it can). A needed one without a build says which."""
    if packages_ready():
        return add_optional(say)
    say("packages", 0)
    fresh = LIB.with_name(LIB.name + ".new")
    shutil.rmtree(fresh, ignore_errors=True)
    fresh.mkdir(parents=True)
    error = pip_install(fresh, PACKAGES)
    if error:
        shutil.rmtree(fresh, ignore_errors=True)
        raise RuntimeError(install_error(error))
    have = list(PACKAGES)
    for extra in OPTIONAL:
        say("packages", 0.5)
        if install_optional(fresh, extra):
            have.append(extra)
    shutil.rmtree(LIB, ignore_errors=True)
    fresh.rename(LIB)
    (LIB / ".ready").write_text("\n".join(have), encoding="utf-8")


def add_optional(say=lambda what, part: None):
    """An optional package an install has not got yet (an older install, or one made before this computer had a
    compiler): tried once into LIB; a try that did not work is not repeated (.tried) until the list changes."""
    ready, tried = LIB / ".ready", LIB / ".tried"
    with suppress(OSError):
        have = ready.read_text(encoding="utf-8").splitlines()
        done = tried.read_text(encoding="utf-8").splitlines() if tried.is_file() else []
        for extra in OPTIONAL:
            if extra in have or extra in done:
                continue
            say("packages", 0.5)
            if install_optional(LIB, extra):
                have.append(extra)
                ready.write_text("\n".join(have), encoding="utf-8")
            else:
                done.append(extra)
                tried.write_text("\n".join(done), encoding="utf-8")


def install_optional(target, package):
    """An optional package: its ready-made build (PyPI's, or one built here before), else built here now when a
    compiler is here. -> True when it is installed; False leaves the voice without it, which it can do."""
    if not pip_install(target, (package,), "--no-deps"):         # its numpy is there already
        return True
    if not can_build() or build_wheel(package):
        return False
    return not pip_install(target, (package,), "--no-deps")


def pip_install(target, packages, *more):
    """pip (then uv, when pip cannot) installs ready-made builds of packages into target; one built here before
    (WHEELS) counts as one. -> "" or what went wrong."""
    wanted = ["install", "--only-binary", ":all:", "--target", str(target), *more, *packages]
    if WHEELS.is_dir():
        wanted[1:1] = ["--find-links", str(WHEELS)]
    tries = [[sys.executable, "-m", "pip", *wanted, "--no-input", "--disable-pip-version-check"]]
    uv = shutil.which("uv")
    if uv:
        tries.append([uv, "pip", *wanted, "--python", sys.executable])
    error = ""
    for cmd in tries:
        r = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode == 0:
            return ""
        error = (r.stderr or r.stdout).decode("utf-8", "replace").strip()
    return error or "the installer gave no reason"


def can_build():
    """A compiler for this computer's processor is here: Visual Studio's C++ tools on Windows (vswhere knows them),
    a C++ compiler on Linux and macOS."""
    if sys.platform != "win32":
        return bool(shutil.which("c++") or shutil.which("g++") or shutil.which("clang++"))
    vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vswhere.is_file():
        return False
    tools = ("Microsoft.VisualStudio.Component.VC.Tools.ARM64" if platform.machine().upper() == "ARM64"
             else "Microsoft.VisualStudio.Component.VC.Tools.x86.x64")
    with suppress(OSError, subprocess.SubprocessError):
        r = subprocess.run([str(vswhere), "-all", "-products", "*", "-requires", tools, "-property", "installationPath"],
                           capture_output=True, text=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return bool(r.stdout.strip())
    return False


def build_wheel(package):
    """Builds a package for this computer into WHEELS (its build tools come from PyPI). -> "" or what went wrong."""
    WHEELS.mkdir(parents=True, exist_ok=True)
    name = re.split(r"[=<>!~ ]", package, 1)[0]
    with suppress(subprocess.TimeoutExpired):
        r = subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-binary", name, "-w", str(WHEELS),
                            package, "--no-input", "--disable-pip-version-check"], capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=1800, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return "" if r.returncode == 0 else (r.stderr or r.stdout).decode("utf-8", "replace").strip()[-600:]
    return "the build took too long"


def install_error(output):
    """What a failed install means, said plainly: a package without a build for this computer, or the rest."""
    found = re.search(r"([A-Za-z0-9_.-]+)==[\w.]+ has no usable wheels|No matching distribution found for ([A-Za-z0-9_.-]+)",
                      output)
    if found:
        name = found.group(1) or found.group(2)
        here = f"{platform.system()} {platform.machine()}, Python {platform.python_version()}"
        return f"the voice cannot be installed on this computer yet: {name} has no ready-made build for {here}"
    return "the voice packages were not installed (no internet? a proxy?): " + output[-600:]


def fetch(url, path, size, sha, tell):
    """Downloads to path; a broken download continues where it stopped."""
    for attempt in range(4):
        have = path.stat().st_size if path.exists() else 0
        if have < size:
            req = urllib.request.Request(url, headers={"User-Agent": "maxedcode", **({"Range": f"bytes={have}-"} if have else {})})
            try:
                with urllib.request.urlopen(req, timeout=30) as r, open(path, "ab" if r.status == 206 else "wb") as f:
                    have = have if r.status == 206 else 0
                    while chunk := r.read(1 << 18):
                        f.write(chunk)
                        have += len(chunk)
                        tell(have / size)
            except OSError:
                if attempt == 3:
                    raise
                continue
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            while chunk := f.read(1 << 20):
                digest.update(chunk)
        if digest.hexdigest() == sha:
            return
        path.unlink()                    # cut or changed on the way: from the start
    raise RuntimeError(f"{path.name}: the download does not match its checksum")


def install_model(name, rel, size, sha, say):
    if model_ready(name):
        return
    MODELS.mkdir(parents=True, exist_ok=True)
    path = MODELS / rel.rsplit("/", 1)[-1]
    fetch(BASE + rel, path, size, sha, lambda part: say(name, part))
    if path.name.endswith(".tar.bz2"):
        say(name + " unpack", 1)
        with tarfile.open(path) as tar:
            if hasattr(tarfile, "data_filter"):
                tar.extractall(MODELS, filter="data")
            else:                        # Python 3.10/3.11 before the filter: the same rule by hand
                root = MODELS.resolve()
                for m in tar.getmembers():
                    if not (m.isfile() or m.isdir()) or not (root / m.name).resolve().is_relative_to(root):
                        raise RuntimeError(f"unexpected file in {path.name}: {m.name}")
                tar.extractall(MODELS)
        path.unlink()
    (MODELS / f"{name}.ready").write_text(sha, encoding="utf-8")


def install(say=lambda what, part: None):
    """say(what, 0..1) is told how far it is."""
    install_packages(say)
    for name, rel, size, sha in files():
        install_model(name, rel, size, sha, say)


def remove():
    """The packages, the models and the learned voice go; the settings stay."""
    from . import owner
    owner.forget()
    for d in (LIB.parent, MODELS):
        with suppress(OSError):
            shutil.rmtree(d)
