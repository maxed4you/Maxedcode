"""The voice's packages and models, fetched when the user turns the voice on (about 320 MB, once).

Packages go into a folder of their own (~/.maxedcode/voice/lib): the user's Python stays as it was, a system Python
that refuses pip works too, and `remove` leaves nothing behind. Every model is checked by its SHA-256.
"""
import hashlib
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from contextlib import suppress

from . import LIB, MODELS

PACKAGES = ("sherpa-onnx==2.0.4", "sounddevice==0.5.6", "pywebrtc-audio==0.2.0", "numpy>=1.26")
BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
ASR = "sherpa-onnx-nemo-transducer-punct-giga-am-v4-ru-en-2026-11-28"     # GigaAM v4 (MIT)
TTS = "sherpa-onnx-supertonic-3-tts-int8-2026-05-11"                      # Supertonic 3 (weights: OpenRAIL-M)
FILES = (
    ("vad", "asr-models/silero_vad.onnx", 643854, "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"),
    ("asr", f"asr-models/{ASR}.tar.bz2", 166999918, "e4221f872c942dd8b552df3c855eb7a7a01ab11893a0aceae7578bef2b5b2b23"),
    ("tts", f"tts-models/{TTS}.tar.bz2", 128774318, "82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427"),
)


def packages_ready():
    return (LIB / ".ready").is_file() and (LIB / ".ready").read_text(encoding="utf-8") == "\n".join(PACKAGES)


def model_ready(name):
    return (MODELS / f"{name}.ready").is_file()


def ready():
    """Everything recognition and speech need is here."""
    return packages_ready() and all(model_ready(f[0]) for f in FILES)


def need():
    """Megabytes still to download (the packages are ~40 MB)."""
    return round((0 if packages_ready() else 40) + sum(f[2] for f in FILES if not model_ready(f[0])) / 1e6)


def install_packages(say):
    if packages_ready():
        return
    say("packages", 0)
    fresh = LIB.with_name(LIB.name + ".new")
    shutil.rmtree(fresh, ignore_errors=True)
    fresh.mkdir(parents=True)
    wanted = ["install", "--only-binary", ":all:", "--target", str(fresh), *PACKAGES]
    tries = [[sys.executable, "-m", "pip", *wanted, "--no-input", "--disable-pip-version-check"]]
    uv = shutil.which("uv")
    if uv:
        tries.append([uv, "pip", *wanted, "--python", sys.executable])
    error = ""
    for cmd in tries:
        r = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode == 0:
            break
        error = (r.stderr or r.stdout).decode("utf-8", "replace").strip()[-600:]
    else:
        shutil.rmtree(fresh, ignore_errors=True)
        raise RuntimeError("the voice packages were not installed: " + error)
    shutil.rmtree(LIB, ignore_errors=True)
    fresh.rename(LIB)
    (LIB / ".ready").write_text("\n".join(PACKAGES), encoding="utf-8")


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
    for name, rel, size, sha in FILES:
        install_model(name, rel, size, sha, say)


def remove():
    """The packages and models go; the settings stay."""
    for d in (LIB.parent, MODELS):
        with suppress(OSError):
            shutil.rmtree(d)
