"""Electron: the program that draws maxedcode's desktop window (desktop/electron) on Windows, macOS and Linux.

Electron is not inside maxedcode's own download. The official build for this computer (its system and its
processor: x64 or ARM64) is downloaded once from Electron's GitHub releases, checked against the release's list of
SHA-256 sums and unpacked into ~/.maxedcode/electron/<version>-<system>-<processor>/. Every install and the git
checkout share it, so an update of maxedcode downloads nothing unless the Electron version changes. The version is
the one desktop/electron/package.json names.

A developer who ran `npm install` in desktop/electron gets that copy instead (node_modules/electron).

Standard library only: setup uses this before maxedcode's own packages are installed.
"""
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from contextlib import suppress
from pathlib import Path

CACHE = Path.home() / ".maxedcode" / "electron"
RELEASE_URL = "https://github.com/electron/electron/releases/download/v{version}/{name}"
SYSTEMS = {"win32": "win32", "darwin": "darwin", "linux": "linux"}
PROCESSORS = {"amd64": "x64", "x86_64": "x64", "x64": "x64", "arm64": "arm64", "aarch64": "arm64"}
TRIES = 4                     # a broken connection goes on from where it stopped, this many times
LOCK_STALE = 15               # seconds without a sign of life: the download that held the lock is dead
KEEP_DAYS = 14                # another version not started for that long is removed (~350 MB each)
WINDOWS_MACHINES = {0xAA64: "arm64", 0x8664: "x64"}      # IMAGE_FILE_MACHINE_* of the computer itself


def version(app_dir):
    """The Electron version desktop/electron/package.json asks for, e.g. "45.8.2"; "" when it cannot be read."""
    try:
        package = json.loads((Path(app_dir) / "package.json").read_text(encoding="utf-8"))
        return str(package["devDependencies"]["electron"]).lstrip("^~=v ")
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def system():
    """Electron's name for this operating system: win32, darwin or linux ("" for anything else)."""
    return next((name for prefix, name in SYSTEMS.items() if sys.platform.startswith(prefix)), "")


def processor():
    """Electron's name for this computer's processor: x64 or arm64 ("" for anything else).

    It is the computer's own processor, not the one Python was built for: an x64 Python on an ARM laptop
    (Windows on ARM, Rosetta on a Mac) still gets the faster ARM64 Electron."""
    if sys.platform == "win32":
        native = windows_machine()
        if native:
            return native
    if sys.platform == "darwin" and run_quietly(["sysctl", "-n", "hw.optional.arm64"]) == "1":
        return "arm64"
    return PROCESSORS.get(platform.machine().lower(), "")


def windows_machine():
    """The processor of this Windows computer itself, even when Python runs emulated ("" when unknown)."""
    try:
        import ctypes
        process_machine, native_machine = ctypes.c_ushort(), ctypes.c_ushort()
        kernel32 = ctypes.windll.kernel32
        if kernel32.IsWow64Process2(kernel32.GetCurrentProcess(), ctypes.byref(process_machine),
                                    ctypes.byref(native_machine)):
            return WINDOWS_MACHINES.get(native_machine.value, "")
    except (AttributeError, OSError):         # Windows older than 10 (1709) has no IsWow64Process2
        pass
    return ""


def run_quietly(command):
    """A command's output, stripped; "" when it cannot run."""
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def program_name():
    """The Electron program inside an unpacked build. On Windows it is renamed to maxedcode.exe: the process is
    then called maxedcode, and the agent's computer tool knows not to touch its own window (tools/computer.py)."""
    if sys.platform == "win32":
        return "maxedcode.exe"
    if sys.platform == "darwin":
        return "Electron.app/Contents/MacOS/Electron"
    return "electron"


def cache_folder(electron_version):
    """Where this Electron version for this computer is (or will be) unpacked."""
    return CACHE / f"{electron_version}-{system()}-{processor()}"


def find(app_dir):
    """The Electron program to run desktop/electron with, or None when it is not here yet."""
    developer_copy = Path(app_dir) / "node_modules" / "electron" / "dist"
    developer_program = developer_copy / ("electron.exe" if sys.platform == "win32" else program_name())
    if developer_program.is_file():
        return developer_program
    wanted = version(app_dir)
    if not wanted:
        return None
    program = cache_folder(wanted) / program_name()
    return program if program.is_file() else None


class OutOfTime(Exception):
    """install() has used up its seconds: what has arrived stays for the next call."""


def install(app_dir, say=print, progress=None, seconds=None):
    """Downloads and unpacks the Electron build for this computer (when it is not here yet).
    -> the program, or None when it could not be had (no internet, an unsupported system ...): said why.
    progress(done, total) follows the download in bytes. seconds: give up after that long; what has arrived stays, and
    the next call goes on from there."""
    found = find(app_dir)
    if found:
        return found
    wanted = version(app_dir)
    if not (wanted and system() and processor()):
        say(f"no Electron build for this computer ({sys.platform}, {platform.machine()}): the app opens in the web browser")
        return None
    deadline = time.monotonic() + seconds if seconds else None
    lock = CACHE / "download.lock"
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        while not take_lock(lock):               # setup, an update or a second click downloads it already
            if deadline and time.monotonic() > deadline:
                raise OutOfTime("another download is still running")
            time.sleep(0.5)
    except (OSError, OutOfTime) as e:
        say(f"the app window could not be downloaded: {e}")
        return None
    ended = threading.Event()

    def alive():                              # also while the build is checked, unpacked and signed
        while not ended.wait(3):
            with suppress(OSError):
                os.utime(lock)
    threading.Thread(target=alive, daemon=True).start()
    try:
        return find(app_dir) or fetch(wanted, say, progress, deadline)
    except Exception as e:                    # anything at all: the browser is used instead of the window
        say(f"the app window could not be downloaded: {e}")
        return None
    finally:
        ended.set()
        with suppress(OSError):
            lock.unlink()


def take_lock(lock):
    """One download at a time: two of them would write into the same file. -> True when it is ours."""
    with suppress(OSError):
        if time.time() - lock.stat().st_mtime > LOCK_STALE:
            lock.unlink()
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
        return True
    except (FileExistsError, PermissionError):    # PermissionError: Windows is still deleting the last one
        return False


def fetch(wanted, say, progress, deadline):
    """Downloads, checks and unpacks one version -> its program. Raises when that fails."""
    name = f"electron-v{wanted}-{system()}-{processor()}.zip"
    target = cache_folder(wanted)
    say(f"downloading the app window (Electron {wanted} for {system()} {processor()}, about 110 MB) ...")
    sums = download_text(RELEASE_URL.format(version=wanted, name="SHASUMS256.txt"))
    expected = expected_sha256(sums, name)
    if not expected:
        raise ValueError(f"{name} is not in the release's SHASUMS256.txt")
    archive = CACHE / (name + ".part")

    def follow(done, total):
        if progress:
            progress(done, total)
        if deadline and time.monotonic() > deadline:
            raise OutOfTime("it takes too long now; it goes on from here the next time")
    download_file(RELEASE_URL.format(version=wanted, name=name), archive, follow)
    if sha256_of(archive) != expected:
        archive.unlink()
        raise ValueError(f"{name}: the download is damaged (its SHA-256 does not match)")
    work = Path(tempfile.mkdtemp(prefix="download-", dir=CACHE))
    try:
        unpacked = work / "unpacked"
        unpack(archive, unpacked)
        if sys.platform == "win32":
            (unpacked / "electron.exe").rename(unpacked / "maxedcode.exe")
            sign_on_this_pc(unpacked / "maxedcode.exe", say)
        shutil.rmtree(target, ignore_errors=True)        # what an interrupted earlier try left
        move(unpacked, target)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    archive.unlink()
    say("app window downloaded")
    return target / program_name()


def move(source, target):
    """A rename; an antivirus that is still reading the new files refuses it for a moment."""
    for attempt in range(20):
        try:
            source.rename(target)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.5)


def download_text(url):
    for attempt in range(TRIES):
        try:
            with urllib.request.urlopen(request(url), timeout=30) as response:
                return response.read().decode("utf-8", "replace")
        except OSError:
            if attempt == TRIES - 1:
                raise
            time.sleep(1 + attempt)


def download_file(url, target, follow=lambda done, total: None):
    """The file at url into target. A connection that breaks is taken up where it stopped, also by a later start."""
    failures = 0
    while True:
        done = target.stat().st_size if target.exists() else 0
        asked = request(url)
        if done:
            asked.add_header("Range", f"bytes={done}-")
        try:
            with urllib.request.urlopen(asked, timeout=30) as response:
                if done and response.status != 206:       # a server or proxy without ranges: from the start
                    done = 0
                total = done + int(response.headers.get("Content-Length") or 0)
                with open(target, "ab" if done else "wb") as out:
                    while block := response.read(256 * 1024):
                        out.write(block)
                        done += len(block)
                        failures = 0
                        follow(done, total)
            if done >= total:
                return
            raise ConnectionError("the connection was cut")
        except urllib.error.HTTPError as e:
            e.close()
            if e.code == 416:                             # nothing after what is here: complete (its sum is checked)
                return
            error = e
        except OSError as e:
            error = e
        failures += 1
        if failures >= TRIES:
            raise error
        time.sleep(failures)


def request(url):
    return urllib.request.Request(url, headers={"User-Agent": "maxedcode-setup"})


def expected_sha256(sums, name):
    """The SHA-256 a SHASUMS256.txt lists for a file name ("<hex> *<name>" lines), "" when it is not listed."""
    for line in sums.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name:
            return parts[0].lower()
    return ""


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def unpack(archive, target):
    """Unpacks a build. macOS keeps its app bundle's links and signature only with its own `ditto`; elsewhere the
    zip's file modes are put back (Linux needs the executable bit)."""
    target.mkdir(parents=True)
    if sys.platform == "darwin":
        subprocess.run(["ditto", "-x", "-k", str(archive), str(target)], check=True, capture_output=True)
        return
    with zipfile.ZipFile(archive) as z:
        for member in z.infolist():
            path = Path(z.extract(member, target))
            mode = (member.external_attr >> 16) & 0o777
            if mode and not member.is_dir():
                os.chmod(path, mode)


# Windows' Smart App Control blocks programs that are neither signed nor known to it, and Electron's own
# electron.exe is not signed. A signature made with this PC's own certificate is enough for it to run.
SIGN_SCRIPT = r"""
$cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert |
    Where-Object { $_.Subject -eq 'CN=maxedcode' -and $_.NotAfter -gt (Get-Date).AddDays(30) } |
    Sort-Object NotAfter -Descending | Select-Object -First 1
if (-not $cert) {
    $cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject 'CN=maxedcode' -CertStoreLocation Cert:\CurrentUser\My `
        -KeyExportPolicy NonExportable -NotAfter (Get-Date).AddYears(5)
}
$signed = Set-AuthenticodeSignature -FilePath $env:MX_FILE -Certificate $cert -HashAlgorithm SHA256
if (-not $signed.SignerCertificate) { throw $signed.StatusMessage }
"""


def sign_on_this_pc(program, say=print):
    """Signs the window's program with this PC's own code-signing certificate "CN=maxedcode" (made once in the
    user's certificate store, its key cannot be exported, nothing is added to the trusted roots)."""
    try:
        result = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", SIGN_SCRIPT],
                                env={**os.environ, "MX_FILE": str(program)}, capture_output=True, text=True,
                                errors="replace", timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        say(f"the app window is not signed ({e}): Smart App Control, when on, may block it")
        return
    if result.returncode != 0:
        say(f"the app window is not signed ({result.stderr.strip()[:200]}): Smart App Control, when on, may block it")


def in_use(program):
    """True when that program runs (Windows and Linux refuse to open it for writing then)."""
    try:
        with open(program, "r+b"):
            return False
    except FileNotFoundError:
        return False
    except OSError:
        return True


def clean_up(program):
    """At the window's start: notes that this version is used, and removes versions nobody has started for
    KEEP_DAYS. Not right after a download: the window of the older version may be the one that downloads."""
    keep = next((x for x in Path(program).parents if x.parent == CACHE), None)
    if keep is None:                          # a developer's own copy
        return
    with suppress(OSError):
        os.utime(keep)
        for folder in CACHE.iterdir():
            old = time.time() - folder.stat().st_mtime > KEEP_DAYS * 86400
            if folder != keep and old and folder.is_dir() and not in_use(folder / program_name()):
                shutil.rmtree(folder, ignore_errors=True)
            elif old and folder.name.endswith(".part"):
                folder.unlink()


def needs_no_sandbox(program):
    """Linux: Electron's sandbox needs either user namespaces (some systems, like Ubuntu 24.04, restrict them) or its
    chrome-sandbox helper owned by root. With neither it cannot start at all, so it is started with --no-sandbox."""
    if not sys.platform.startswith("linux"):
        return False
    helper = Path(program).parent / "chrome-sandbox"
    try:
        info = helper.stat()
        if info.st_uid == 0 and info.st_mode & 0o4000:
            return False
    except OSError:
        pass
    restricted = read_number("/proc/sys/kernel/apparmor_restrict_unprivileged_userns") == 1 or \
        read_number("/proc/sys/kernel/unprivileged_userns_clone") == 0
    return restricted


def read_number(path):
    try:
        return int(Path(path).read_text().strip())
    except (OSError, ValueError):
        return None
