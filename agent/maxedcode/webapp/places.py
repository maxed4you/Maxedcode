"""Where the window's file explorer can go besides up and down: the drives (or mounted disks) and the user's own
folders. GET /api/places; the explorer's "This PC" page shows them."""
from __future__ import annotations

import os
import shutil
from contextlib import suppress
from pathlib import Path

NO_ROOT, REMOVABLE, FIXED, REMOTE = 1, 2, 3, 4          # GetDriveTypeW
# the user's folders in the registry: they may lie elsewhere (OneDrive, another drive)
SHELL_FOLDERS = {"desktop": "Desktop", "documents": "Personal", "downloads": "{374DE290-123F-4565-9164-39C4925E467B}"}
MOUNTS = ("/Volumes", "/media", "/run/media", "/mnt")


def _drive(path, label="", usage=True):
    out = {"path": path, "label": label, "free": None, "total": None}
    if usage:
        with suppress(OSError):
            disk = shutil.disk_usage(path)
            out.update(free=disk.free, total=disk.total)
    return out


def _windows_drives():
    import ctypes
    k32 = ctypes.windll.kernel32
    mask, out = k32.GetLogicalDrives(), []
    old = k32.SetErrorMode(1)           # no "insert a disk" box for an empty card reader
    try:
        for n in range(26):
            root = f"{chr(65 + n)}:\\"
            kind = k32.GetDriveTypeW(ctypes.c_wchar_p(root)) if mask >> n & 1 else NO_ROOT
            if kind <= NO_ROOT:
                continue
            if kind == REMOTE:          # a network drive that is off answers after many seconds: named, not asked
                out.append(_drive(root, usage=False))
                continue
            name = ctypes.create_unicode_buffer(261)
            ready = k32.GetVolumeInformationW(ctypes.c_wchar_p(root), name, 261, None, None, None, None, 0)
            if ready or kind == FIXED:  # an empty reader or DVD drive has nothing to open; a locked disk still shows
                out.append(_drive(root, name.value if ready else ""))
    finally:
        k32.SetErrorMode(old)
    return out


def _posix_drives():
    out = [_drive("/")]
    for base in MOUNTS:
        with suppress(OSError):
            for p in sorted(Path(base).iterdir()):
                # /media/<user>/<disk>: one level deeper
                for q in ([p] if p.is_mount() else sorted(p.iterdir()) if p.is_dir() and "media" in base else []):
                    with suppress(OSError):
                        if q.is_mount():
                            out.append(_drive(str(q), q.name))
    return out


def _user_folders():
    home = Path.home()
    found = {"home": home, "desktop": home / "Desktop", "documents": home / "Documents", "downloads": home / "Downloads"}
    if os.name == "nt":
        import winreg
        with suppress(OSError), winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            for name, value in SHELL_FOLDERS.items():
                with suppress(OSError):
                    found[name] = Path(os.path.expandvars(str(winreg.QueryValueEx(key, value)[0])))
    return [{"key": name, "path": str(p)} for name, p in found.items() if p.is_dir()]


def places():
    return {"drives": _windows_drives() if os.name == "nt" else _posix_drives(), "folders": _user_folders()}
