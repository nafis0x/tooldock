"""Runs a helper process with a memory limit, and makes sure it never outlives ToolDock."""

import ctypes
import os
import signal
import subprocess
import sys

WINDOWS = sys.platform == "win32"


class LimitedProcess:
    """A child process whose whole process tree can be stopped at once."""

    def __init__(self, command: list[str], *, memory_mb: int, environment: dict[str, str]):
        self._job = None
        options: dict = {}
        if WINDOWS:
            # Start it frozen, so it cannot create children before the limits apply.
            options["creationflags"] = subprocess.CREATE_NO_WINDOW | 0x4  # CREATE_SUSPENDED
        else:
            options["start_new_session"] = True
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={**os.environ, **environment},
            **options,
        )
        if WINDOWS:
            try:
                self._job = _create_job(self.process, memory_mb * 1024 * 1024)
                ctypes.WinDLL("ntdll").NtResumeProcess(ctypes.c_void_p(int(self.process._handle)))
            except OSError:
                self.process.kill()
                raise

    def stop(self) -> None:
        """Stop the process and everything it started. Safe to call more than once."""
        if WINDOWS:
            if self._job is not None:
                ctypes.WinDLL("kernel32").CloseHandle(ctypes.c_void_p(self._job))
                self._job = None
        else:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass  # It has already finished.
        self.process.wait()


def limit_own_memory(memory_mb: int) -> None:
    """Called inside a helper on Linux and macOS. Windows uses a job instead."""
    if WINDOWS:
        return
    import resource

    size = memory_mb * 1024 * 1024
    try:
        resource.setrlimit(resource.RLIMIT_AS, (size, size))
    except (ValueError, OSError):
        pass  # macOS does not support this limit. The time limit still applies.


def _create_job(process: subprocess.Popen, memory_bytes: int) -> int:
    """Put a process in a Windows job. Closing the job stops all of its processes."""
    from ctypes import wintypes

    size_t = ctypes.c_size_t

    class BasicLimits(ctypes.Structure):
        _fields_ = [
            ("process_time", ctypes.c_longlong),
            ("job_time", ctypes.c_longlong),
            ("flags", wintypes.DWORD),
            ("min_set", size_t),
            ("max_set", size_t),
            ("active_processes", wintypes.DWORD),
            ("affinity", size_t),
            ("priority", wintypes.DWORD),
            ("scheduling", wintypes.DWORD),
        ]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("basic", BasicLimits),
            ("io", ctypes.c_ulonglong * 6),
            ("process_memory", size_t),
            ("job_memory", size_t),
            ("peak_process", size_t),
            ("peak_job", size_t),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())
    limits = ExtendedLimits()
    limits.basic.flags = 0x200 | 0x2000  # memory for the whole job, stop all when closed
    limits.job_memory = memory_bytes
    if not kernel.SetInformationJobObject(
        job, 9, ctypes.byref(limits), ctypes.sizeof(limits)
    ) or not kernel.AssignProcessToJobObject(job, int(process._handle)):
        error = ctypes.WinError(ctypes.get_last_error())
        kernel.CloseHandle(job)
        raise error
    return job
