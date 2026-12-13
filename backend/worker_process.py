"""Keep Windows generation workers tied to the lifetime of their backend."""
import atexit
import ctypes
import os
import subprocess
from ctypes import wintypes
from functools import lru_cache


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_longlong), ("job_time", ctypes.c_longlong),
        ("flags", wintypes.DWORD), ("min_ws", ctypes.c_size_t), ("max_ws", ctypes.c_size_t),
        ("active", wintypes.DWORD), ("affinity", ctypes.c_size_t),
        ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [("basic", _BasicLimits), ("io", ctypes.c_ulonglong * 6),
                ("memory_limits_and_peaks", ctypes.c_size_t * 4)]


@lru_cache(maxsize=1)
def _worker_group():
    # The backend holds the only non-inheritable handle. Windows closes
    # it even on a forced Electron shutdown, releasing any orphaned GPU workers.
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = wintypes.HANDLE
    api.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    api.CreateJobObjectW.restype = handle
    api.SetInformationJobObject.argtypes = [handle, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    api.AssignProcessToJobObject.argtypes = [handle, handle]
    api.CloseHandle.argtypes = [handle]
    group = api.CreateJobObjectW(None, None)
    if not group:
        raise ctypes.WinError(ctypes.get_last_error())
    limits = _ExtendedLimits()
    limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not api.SetInformationJobObject(group, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
        error = ctypes.get_last_error()
        api.CloseHandle(group)
        raise ctypes.WinError(error)
    atexit.register(api.CloseHandle, group)
    return api, group


def start_worker(*args, **kwargs):
    proc = subprocess.Popen(*args, **kwargs)
    if os.name == "nt" and isinstance(getattr(proc, "_handle", None), int):
        try:
            api, group = _worker_group()
            if not api.AssignProcessToJobObject(group, proc._handle):
                raise ctypes.WinError(ctypes.get_last_error())
        except OSError as exc:
            # Some hosts restrict nested jobs. Normal cancellation still works.
            if proc.poll() is None:
                print(f"Worker crash cleanup unavailable: {exc}")
    return proc
