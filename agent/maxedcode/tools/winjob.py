"""Windows: the programs the agent runs end with it, even when it is killed.

At a normal exit runners.cleanup() stops the shell and the background tasks. When the agent itself was killed (task
manager, a timeout, a crash) nobody did: a test in an endless loop kept a core busy for hours. Every child goes into one
job object that Windows closes with this process. At a normal exit the job lets go first (release): a program the user
asked to open stays open, as before. Elsewhere, and when Windows refuses, nothing happens."""
import ctypes
import os
from contextlib import suppress

_KILL_ON_CLOSE = 0x2000
_LIMITS = 9                 # JobObjectExtendedLimitInformation
_job = None                 # None = not tried yet, 0 = not available


class _Basic(ctypes.Structure):
    _fields_ = [("ProcessTime", ctypes.c_int64), ("JobTime", ctypes.c_int64), ("LimitFlags", ctypes.c_uint32),
                ("MinSet", ctypes.c_size_t), ("MaxSet", ctypes.c_size_t), ("ActiveLimit", ctypes.c_uint32),
                ("Affinity", ctypes.c_size_t), ("Priority", ctypes.c_uint32), ("Scheduling", ctypes.c_uint32)]


class _Extended(ctypes.Structure):
    _fields_ = [("Basic", _Basic), ("Io", ctypes.c_uint64 * 6), ("ProcessMemory", ctypes.c_size_t),
                ("JobMemory", ctypes.c_size_t), ("PeakProcess", ctypes.c_size_t), ("PeakJob", ctypes.c_size_t)]


def _api():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = k.OpenProcess.restype = ctypes.c_void_p
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    k.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    return k


def _limit(k, job, flags):
    info = _Extended()
    info.Basic.LimitFlags = flags
    return bool(k.SetInformationJobObject(job, _LIMITS, ctypes.byref(info), ctypes.sizeof(info)))


def adopt(pid):
    """Put a child just started into the job; its own children follow. True when it is in."""
    global _job
    if os.name != "nt" or not pid:
        return False
    with suppress(Exception):
        k = _api()
        if _job is None:
            _job = k.CreateJobObjectW(None, None) or 0
            if _job and not _limit(k, _job, _KILL_ON_CLOSE):
                k.CloseHandle(_job)
                _job = 0
        h = k.OpenProcess(0x0101, 0, int(pid)) if _job else None      # PROCESS_SET_QUOTA | PROCESS_TERMINATE
        if h:
            try:
                return bool(k.AssignProcessToJobObject(_job, h))
            finally:
                k.CloseHandle(h)
    return False


def release():
    """A normal exit: what is still open (a program the user asked for) outlives the agent."""
    if os.name == "nt" and _job:
        with suppress(Exception):
            _limit(_api(), _job, 0)
