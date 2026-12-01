#!/usr/bin/env python3

import os
import platform
import socket
import time
from pathlib import Path

try:
    from . import compat
except ImportError:  # pragma: no cover
    import compat


ROOT = Path(__file__).resolve().parent.parent


class SystemManager:

    def __init__(self):

        self.started_at = time.time()

    def hoststick_uptime_seconds(self):

        return max(
            0,
            time.time() - self.started_at
        )

    def hoststick_uptime_string(self):

        total = int(
            self.hoststick_uptime_seconds()
        )

        days, total = divmod(
            total,
            86400
        )

        hours, total = divmod(
            total,
            3600
        )

        minutes, seconds = divmod(
            total,
            60
        )

        if days:

            return (
                f"{days}d "
                f"{hours:02d}h "
                f"{minutes:02d}m"
            )

        if hours:

            return (
                f"{hours}h "
                f"{minutes:02d}m "
                f"{seconds:02d}s"
            )

        if minutes:

            return (
                f"{minutes}m "
                f"{seconds:02d}s"
            )

        return f"{seconds}s"


SYSTEM_MANAGER = SystemManager()


def _read_meminfo():

    result = {}

    try:

        text = Path(
            "/proc/meminfo"
        ).read_text(
            encoding="utf-8"
        )

    except (
        FileNotFoundError,
        PermissionError,
        OSError,
    ):

        return result

    for line in text.splitlines():

        if ":" not in line:
            continue

        key, value = (
            line.split(
                ":",
                1
            )
        )

        value = value.strip()

        parts = value.split()

        if not parts:
            continue

        try:

            amount = int(
                parts[0]
            )

        except ValueError:
            continue

        if len(parts) > 1:

            if parts[1].lower() == "kb":
                amount *= 1024

            elif parts[1].lower() == "mb":
                amount *= 1024 ** 2

            elif parts[1].lower() == "gb":
                amount *= 1024 ** 3

        result[key] = amount

    return result


def _windows_meminfo():
    if not compat.IS_WINDOWS:
        return {}

    try:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MEMORYSTATUSEX()
        status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))

        return {
            "MemTotal": int(status.ullTotalPhys),
            "MemAvailable": int(status.ullAvailPhys),
        }
    except Exception:
        return {}


def _windows_cpu_times():
    if not compat.IS_WINDOWS:
        return None

    try:
        import ctypes
        from ctypes import wintypes

        idle = wintypes.FILETIME()
        kernel = wintypes.FILETIME()
        user = wintypes.FILETIME()

        ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(idle),
            ctypes.byref(kernel),
            ctypes.byref(user),
        )

        def value(ft):
            return (ft.dwHighDateTime << 32) | ft.dwLowDateTime

        # mimic /proc/stat order: user, nice, system, idle
        return [
            value(user),
            0,
            max(0, value(kernel) - value(idle)),
            value(idle),
        ]
    except Exception:
        return None


def _cpu_times():
    if compat.IS_WINDOWS:
        return _windows_cpu_times()

    try:

        text = Path(
            "/proc/stat"
        ).read_text(
            encoding="utf-8"
        )

    except (
        FileNotFoundError,
        PermissionError,
        OSError,
    ):

        return None

    for line in text.splitlines():

        if line.startswith("cpu "):

            parts = line.split()

            try:

                values = [
                    int(value)
                    for value in parts[1:]
                ]

                return values

            except ValueError:
                return None

    return None


_LAST_CPU = None


def get_cpu_usage_percent():

    global _LAST_CPU

    current = _cpu_times()

    if current is None:
        return 0.0

    if _LAST_CPU is None:

        _LAST_CPU = current

        return 0.0

    previous = _LAST_CPU

    _LAST_CPU = current

    length = min(
        len(current),
        len(previous)
    )

    delta = [
        current[index] - previous[index]
        for index in range(length)
    ]

    total = sum(
        max(
            0,
            value
        )
        for value in delta
    )

    idle = 0

    if length > 3:

        idle = (
            max(0, delta[3])
        )

    if total <= 0:
        return 0.0

    return (
        (total - idle)
        / total
        * 100.0
    )


def get_memory_info():
    meminfo = _read_meminfo() or _windows_meminfo()

    total = meminfo.get(
        "MemTotal",
        0
    )

    available = meminfo.get(
        "MemAvailable",
        meminfo.get(
            "MemFree",
            0
        )
    )

    used = max(
        0,
        total - available
    )

    usage_percent = (
        used / total * 100
        if total
        else 0
    )

    return {
        "total_bytes": total,
        "used_bytes": used,
        "available_bytes": available,
        "usage_percent": usage_percent,
    }


def get_cpu_cores():

    cores = []

    try:

        text = Path(
            "/proc/stat"
        ).read_text(
            encoding="utf-8"
        )

    except (
        FileNotFoundError,
        PermissionError,
        OSError,
    ):

        return cores

    for line in text.splitlines():

        if not line.startswith("cpu"):
            continue

        parts = line.split()

        if len(parts) < 5:
            continue

        name = parts[0]

        if name == "cpu":
            continue

        if not name[3:].isdigit():
            continue

        try:

            values = [
                int(value)
                for value in parts[1:]
            ]

        except ValueError:
            continue

        total = sum(values)

        idle = (
            values[3]
            if len(values) > 3
            else 0
        )

        cores.append(
            {
                "name": name,
                "usage_percent": (
                    0.0
                    if total <= 0
                    else (
                        (total - idle)
                        / total
                        * 100
                    )
                ),
            }
        )

    return cores


def get_network_addresses():

    addresses = []

    # Primary outbound address: the interface this machine would use to
    # reach the local network. This is normally the real LAN address
    # (e.g. 192.168.x.x) and is the one other devices can reach.
    try:

        probe = socket.socket(
            socket.AF_INET,
            socket.SOCK_DGRAM
        )

        try:
            probe.connect(
                ("8.8.8.8", 80)
            )
            primary = probe.getsockname()[0]
        finally:
            probe.close()

        if (
            primary
            and not primary.startswith("127.")
            and primary not in addresses
        ):
            addresses.append(
                primary
            )

    except OSError:
        pass

    try:

        hostname = socket.gethostname()

        host_addresses = socket.getaddrinfo(
            hostname,
            None,
            socket.AF_INET
        )

        for item in host_addresses:

            address = item[4][0]

            if (
                address
                and address not in addresses
                and not address.startswith("127.")
            ):

                addresses.append(
                    address
                )

    except OSError:
        pass

    return addresses


def get_disk_info(path):
    path = Path(path)

    try:
        total, used, free = compat.disk_usage(path)

        return {
            "path": str(path),
            "total_bytes": total,
            "used_bytes": used,
            "free_bytes": free,
            "usage_percent": used / total * 100 if total else 0,
        }
    except OSError:
        return {
            "path": str(path),
            "total_bytes": 0,
            "used_bytes": 0,
            "free_bytes": 0,
            "usage_percent": 0,
        }


def get_system_info():

    memory = get_memory_info()

    hoststick_disk = get_disk_info(
        ROOT
    )

    return {
        "os": platform.system(),
        "os_release": platform.release(),
        "hostname": socket.gethostname(),
        "architecture": platform.machine(),
        "addresses": get_network_addresses(),

        "cpu_usage_percent": (
            get_cpu_usage_percent()
        ),

        "cpu_cores": get_cpu_cores(),

        "memory": memory,

        "memory_total_bytes": (
            memory["total_bytes"]
        ),

        "memory_used_bytes": (
            memory["used_bytes"]
        ),

        "memory_usage_percent": (
            memory["usage_percent"]
        ),

        "hoststick": {
            "uptime_seconds": (
                SYSTEM_MANAGER
                .hoststick_uptime_seconds()
            ),
            "uptime": (
                SYSTEM_MANAGER
                .hoststick_uptime_string()
            ),
        },

        "hoststick_uptime_seconds": (
            SYSTEM_MANAGER
            .hoststick_uptime_seconds()
        ),

        "hoststick_uptime": (
            SYSTEM_MANAGER
            .hoststick_uptime_string()
        ),

        "disk": hoststick_disk,

        "storage": hoststick_disk,

        "wifi_ssid": None,
    }
