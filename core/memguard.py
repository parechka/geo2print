"""Hard memory cap for heavy builds, so a runaway boolean can never exhaust system memory.
Allocations beyond the cap fail inside the build process only.

- Windows: a Job Object with a committed-memory limit.
- Linux: RLIMIT_AS (address-space limit).
- macOS: the kernel does not enforce RLIMIT_AS, so there is no hard cap; builds still run in a
  separate low-priority process.

Background: on 2026-12-01 a multi-colour test build exhausted the 64 GB + 4 GB commit limit of the
dev PC and froze Windows. Every build now runs in a child process under this cap.
"""
from __future__ import annotations

import ctypes
import os
import sys

if sys.platform == "win32":
    from ctypes import wintypes

    JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
    JOB_OBJECT_LIMIT_JOB_MEMORY = 0x00000200
    JobObjectExtendedLimitInformation = 9

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in
                    ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                     "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class BASIC(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class EXTENDED(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", IO_COUNTERS),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


def total_ram():
    """(total, available) physical RAM in bytes."""
    if sys.platform != "win32":
        import psutil
        vm = psutil.virtual_memory()
        return vm.total, vm.available

    class MS(ctypes.Structure):
        _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    ms = MS()
    ms.dwLength = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
    return ms.ullTotalPhys, ms.ullAvailPhys


def default_cap():
    """40% of physical RAM, at most 24 GB, at least 4 GB (env GEO2PRINT_MEM_GB overrides)."""
    env = os.environ.get("GEO2PRINT_MEM_GB")
    if env:
        return int(float(env) * 2 ** 30)
    tot, _ = total_ram()
    return int(max(4 * 2 ** 30, min(0.40 * tot, 24 * 2 ** 30)))


_job = None


def limit_current_process(cap_bytes):
    """Cap this process's memory (Job Object on Windows, RLIMIT_AS on Linux). True on success."""
    global _job
    if sys.platform == "darwin":
        return False                         # RLIMIT_AS is not enforced by macOS
    if sys.platform != "win32":
        try:
            import resource
            resource.setrlimit(resource.RLIMIT_AS, (cap_bytes, cap_bytes))
            return True
        except (ValueError, OSError):
            return False
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    job = k32.CreateJobObjectW(None, None)
    if not job:
        return False
    info = EXTENDED()
    info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_PROCESS_MEMORY | JOB_OBJECT_LIMIT_JOB_MEMORY
    info.ProcessMemoryLimit = cap_bytes
    info.JobMemoryLimit = cap_bytes
    ok = k32.SetInformationJobObject(wintypes.HANDLE(job), JobObjectExtendedLimitInformation,
                                     ctypes.byref(info), ctypes.sizeof(info))
    if not ok:
        return False
    ok = k32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(k32.GetCurrentProcess()))
    if ok:
        _job = job
    return bool(ok)


def rss_gb():
    try:
        import psutil
        return psutil.Process().memory_info().rss / 2 ** 30
    except Exception:  # noqa: BLE001
        return -1.0
