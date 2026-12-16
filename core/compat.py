#!/usr/bin/env python3
"""Cross-platform helpers for HostStick (Linux and Windows).

Everything that differs between operating systems lives here so the rest of
the code base can stay platform neutral:

* process liveness / start time / command line / memory
* graceful and forced termination
* detached process creation flags
* Java runtime platform folder name
"""

import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

IS_WINDOWS = os.name == "nt"
IS_MAC = sys.platform == "darwin"
IS_LINUX = not IS_WINDOWS and not IS_MAC

# Windows process flags (defined here so this module imports on Linux too)
CREATE_NEW_PROCESS_GROUP = 0x00000200
DETACHED_PROCESS = 0x00000008
CREATE_NO_WINDOW = 0x08000000


def java_platform():
    """Folder name under runtime/java for this operating system."""
    if IS_WINDOWS:
        return "windows-x64"
    if IS_MAC:
        machine = platform.machine().lower()
        return "macosx-arm64" if machine in ("arm64", "aarch64") else "macosx-x64"
    return "linux-x64"


def python_platform():
    """Folder name under runtime/python for this operating system."""
    if IS_WINDOWS:
        return "windows-x64"
    machine = platform.machine().lower()
    if IS_MAC:
        return "macos-arm64" if machine in ("arm64", "aarch64") else "macos-x64"
    return "linux-arm64" if machine in ("aarch64", "arm64") else "linux-x64"


def bundled_python():
    """Path to the Python bundled in runtime/python/<platform>/, or None.

    HostStick can ship a relocatable Python (like the bundled JRE) so it runs
    on a machine that has no Python installed. The launchers prefer this
    interpreter; this helper is the code-side view of the same choice.
    """
    root = Path(__file__).resolve().parent.parent
    base = root / "runtime" / "python" / python_platform() / "python"
    if IS_WINDOWS:
        candidate = base / "python.exe"
    else:
        candidate = base / "bin" / "python3"
        if not candidate.is_file():
            try:
                candidate = next(
                    p for p in sorted((base / "bin").glob("python3*")) if p.is_file()
                )
            except (StopIteration, OSError):
                candidate = base / "bin" / "python3"
    return candidate if candidate.is_file() else None


def python_executable():
    """Interpreter used to launch the panel.

    The bundled interpreter wins when present; otherwise fall back to the one
    running this process (or the system ``python``/``python3``).
    """
    bundled = bundled_python()
    if bundled is not None:
        return str(bundled)
    return sys.executable or ("python" if IS_WINDOWS else "python3")


# ---------------------------------------------------------------------------
# Windows ctypes helpers
# ---------------------------------------------------------------------------

def _kernel32():
    import ctypes
    return ctypes.windll.kernel32


def _windows_open_process(pid, access=0x1000):
    """OpenProcess with PROCESS_QUERY_LIMITED_INFORMATION by default."""
    try:
        handle = _kernel32().OpenProcess(access, False, int(pid))
    except Exception:
        return None
    return handle or None


def _windows_close(handle):
    try:
        _kernel32().CloseHandle(handle)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Process inspection
# ---------------------------------------------------------------------------

def pid_alive(pid):
    """True when a process with this PID currently exists.

    NOTE: os.kill(pid, 0) must never be used on Windows - there it
    terminates the process instead of probing it.
    """
    if not isinstance(pid, int) or pid <= 0:
        return False

    if IS_WINDOWS:
        import ctypes
        from ctypes import wintypes

        handle = _windows_open_process(pid)
        if not handle:
            return False
        try:
            code = wintypes.DWORD()
            ok = _kernel32().GetExitCodeProcess(handle, ctypes.byref(code))
            return bool(ok) and code.value == 259  # STILL_ACTIVE
        finally:
            _windows_close(handle)

    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def process_start_time(pid):
    """Opaque, stable start-time token used to detect PID reuse."""
    if not isinstance(pid, int):
        return None

    if IS_WINDOWS:
        import ctypes
        from ctypes import wintypes

        handle = _windows_open_process(pid)
        if not handle:
            return None
        try:
            creation = wintypes.FILETIME()
            exit_time = wintypes.FILETIME()
            kernel = wintypes.FILETIME()
            user = wintypes.FILETIME()
            ok = _kernel32().GetProcessTimes(
                handle,
                ctypes.byref(creation),
                ctypes.byref(exit_time),
                ctypes.byref(kernel),
                ctypes.byref(user),
            )
            if not ok:
                return None
            return (creation.dwHighDateTime << 32) | creation.dwLowDateTime
        finally:
            _windows_close(handle)

    try:
        text = Path("/proc", str(pid), "stat").read_text(encoding="utf-8")
        closing = text.rfind(")")
        if closing == -1:
            return None
        return int(text[closing + 2:].split()[19])
    except (OSError, ValueError, IndexError):
        return None


def process_command(pid):
    """Command line of a process, or None when it cannot be determined."""
    if not isinstance(pid, int) or IS_WINDOWS:
        return None

    try:
        raw = Path("/proc", str(pid), "cmdline").read_bytes()
    except OSError:
        return None

    if not raw:
        return None

    return [
        part.decode("utf-8", errors="replace")
        for part in raw.split(b"\0")
        if part
    ]


def process_rss_bytes(pid):
    """Resident memory of a process in bytes (0 when unknown)."""
    if not pid:
        return 0

    if IS_WINDOWS:
        import ctypes
        from ctypes import wintypes

        class COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        handle = _windows_open_process(int(pid), 0x1000)
        if not handle:
            return 0
        try:
            counters = COUNTERS()
            counters.cb = ctypes.sizeof(COUNTERS)
            ok = ctypes.windll.psapi.GetProcessMemoryInfo(
                handle, ctypes.byref(counters), counters.cb
            )
            return int(counters.WorkingSetSize) if ok else 0
        except Exception:
            return 0
        finally:
            _windows_close(handle)

    try:
        text = Path("/proc", str(pid), "status").read_text(encoding="utf-8")
    except OSError:
        return 0

    for line in text.splitlines():
        if not line.startswith("VmRSS:"):
            continue
        parts = line.split()
        try:
            value = int(parts[1])
        except (IndexError, ValueError):
            return 0
        unit = parts[2].lower() if len(parts) > 2 else "b"
        return value * {"kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3}.get(unit, 1)

    return 0


# ---------------------------------------------------------------------------
# Termination
# ---------------------------------------------------------------------------

def _taskkill(pid, force):
    command = ["taskkill", "/PID", str(int(pid)), "/T"]
    if force:
        command.append("/F")
    try:
        subprocess.run(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
            timeout=20,
        )
    except Exception:
        pass


def terminate_pid(pid, force=False):
    """Ask a process (and its children) to end. Returns False if it is gone."""
    if not isinstance(pid, int) or pid <= 0:
        return False

    if IS_WINDOWS:
        if not pid_alive(pid):
            return False
        # Console Java processes ignore the polite request, so on Windows the
        # polite path (management API / "stop" command) happens before this.
        _taskkill(pid, force=True)
        return True

    import signal

    sig = signal.SIGKILL if force else signal.SIGTERM
    try:
        try:
            os.killpg(os.getpgid(pid), sig)
        except (ProcessLookupError, PermissionError):
            os.kill(pid, sig)
    except ProcessLookupError:
        return False
    except OSError:
        return False
    return True


def wait_for_exit(pid, timeout):
    """Wait until pid is gone. Returns True if it exited within timeout."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not pid_alive(pid):
            return True
        time.sleep(0.25)
    return not pid_alive(pid)


def popen_group_kwargs():
    """subprocess.Popen kwargs that put a child into its own process group."""
    if IS_WINDOWS:
        return {"creationflags": CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW}
    return {"start_new_session": True}


def popen_detached_kwargs():
    """subprocess.Popen kwargs for a background process that outlives us."""
    if IS_WINDOWS:
        return {
            "creationflags": (
                DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
            )
        }
    return {"start_new_session": True}


def disk_usage(path):
    usage = shutil.disk_usage(str(path))
    return usage.total, usage.used, usage.free


# ---------------------------------------------------------------------------
# exFAT rename/replace guard (Windows)
# ---------------------------------------------------------------------------
#
# A Windows exFAT driver bug faults when a file is *replaced onto an existing
# name* on an exFAT volume. The observed bugcheck (2026-12-16) was:
#
#     EXFAT_FILE_SYSTEM (0x12C)
#     exfat!FppInsertName <- exfat!FppCreateFcb <- exfat!FppDeleteFile
#                        <- exfat!FppSetRenameInfo <- nt!NtSetInformationFile
#     PROCESS_NAME: python.exe          (the HostStick panel)
#
# i.e. ``os.replace(tmp, already_existing_file)`` on exFAT. HostStick writes
# nearly every config/metric file with exactly that "temp file + os.replace"
# idiom, so on the portable exFAT drive that pattern can reboot the machine.
# Off exFAT (e.g. NTFS) and on Linux/macOS behaviour is unchanged - those
# filesystems do not have this bug and keep a genuine atomic replace.
#
# The guard rewrites a replace-onto-FAT into an in-place overwrite, which never
# enters the faulty rename path.

FAT_FILESYSTEMS = {"exfat", "fat", "fat32", "fat16", "fat12", "vfat"}


def _windows_volume_filesystem(path):
    """Filesystem name of the volume holding ``path`` (Windows only)."""
    if not IS_WINDOWS:
        return ""
    try:
        import ctypes

        drive = os.path.splitdrive(os.path.abspath(str(path)))[0]
        if not drive:
            return ""
        buffer = ctypes.create_unicode_buffer(256)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(
            drive + "\\", None, 0, None, None, None, buffer, 256
        )
        return buffer.value if ok else ""
    except Exception:
        return ""


def is_fat_filesystem(path):
    """True when ``path`` lives on an exFAT/FAT volume (the Windows bug zone)."""
    return _windows_volume_filesystem(path).lower() in FAT_FILESYSTEMS


def replace_via_copy(src, dst):
    """Overwrite ``dst`` with ``src``'s bytes in place, then remove ``src``.

    Avoids the exFAT rename path entirely: ``dst`` keeps its directory entry and
    only its contents change. Returns ``dst``.
    """
    with open(src, "rb") as source, open(dst, "wb") as target:
        shutil.copyfileobj(source, target, 1024 * 256)
        target.flush()
        try:
            os.fsync(target.fileno())
        except OSError:
            pass
    try:
        os.remove(src)
    except OSError:
        pass
    return dst


def install_exfat_replace_guard():
    """Make ``os.replace`` safe on exFAT (Windows). Idempotent; no-op elsewhere."""
    if not IS_WINDOWS:
        return False
    if getattr(os.replace, "_hoststick_exfat_guard", False):
        return True

    real_replace = os.replace

    def guarded_replace(src, dst, *args, **kwargs):
        try:
            if (
                isinstance(src, (str, bytes, os.PathLike))
                and isinstance(dst, (str, bytes, os.PathLike))
                and os.path.abspath(os.fspath(src))
                != os.path.abspath(os.fspath(dst))
                and os.path.isfile(src)
                and not os.path.isdir(dst)
                and is_fat_filesystem(dst)
            ):
                return replace_via_copy(src, dst)
        except Exception:
            pass
        return real_replace(src, dst, *args, **kwargs)

    guarded_replace._hoststick_exfat_guard = True
    os.replace = guarded_replace
    return True


# Patch as soon as this module is imported - every HostStick process imports it.
install_exfat_replace_guard()
