#!/usr/bin/env python3
"""Detect storage devices for the Backups tab (Linux and Windows).

The list shows the HostStick drive itself *and* the computer it is plugged
into (its internal NVMe / SSD / HDD), plus any other mounted drive.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

try:
    from . import compat
except ImportError:  # pragma: no cover
    import compat

ROOT = Path(__file__).resolve().parent.parent

IGNORED_MOUNT_PREFIXES = (
    "/boot",
    "/snap",
    "/var/lib/snapd",
    "/run",
    "/sys",
    "/proc",
    "/dev",
)


DEST_FILE = ROOT / "config" / "backup_destination.json"


def _device_backup_path(device):
    if device.get("is_hoststick"):
        return ROOT / "backups"
    if device.get("is_system"):
        return Path.home() / "HostStick-backups"
    return Path(device["mount"]) / "HostStick-backups"


def _find_mount_by_name(name):
    """Locate a current mount whose last path component matches `name`
    (case-insensitively) — used to survive a drive relabel."""
    try:
        lines = Path("/proc/mounts").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for line in lines:
        parts = line.split()
        if len(parts) < 3:
            continue
        mount = parts[1].replace("\\040", " ")
        if Path(mount).name.lower() == str(name).lower() and Path(mount).is_dir():
            return mount
    return None


def backups_root():
    """Folder backups are written to (falls back to the HostStick drive)."""
    default = ROOT / "backups"
    try:
        data = json.loads(DEST_FILE.read_text(encoding="utf-8"))
        path, mount = Path(data["path"]), Path(data["mount"])
        if mount.is_dir():
            path.mkdir(parents=True, exist_ok=True)
            return path
        # The recorded mount is gone (the drive was relabelled, e.g.
        # HostStick -> HOSTSTICK). Re-find it by name and update the record.
        moved = _find_mount_by_name(mount.name)
        if moved:
            moved_path = Path(moved)
            if _contains(moved_path.resolve(), ROOT.resolve()):
                new_path = ROOT / "backups"
            elif moved == "/":
                new_path = Path.home() / "HostStick-backups"
            else:
                new_path = moved_path / "HostStick-backups"
            new_path.mkdir(parents=True, exist_ok=True)
            try:
                DEST_FILE.write_text(
                    json.dumps({"mount": moved, "path": str(new_path)}) + "\n",
                    encoding="utf-8",
                )
            except OSError:
                pass
            return new_path
    except (OSError, ValueError, KeyError):
        pass
    default.mkdir(parents=True, exist_ok=True)
    return default


def set_backup_destination(mount):
    for device in list_storage_devices():
        if device["mount"] != mount:
            continue
        path = _device_backup_path(device)
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe = path / ".write-test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
        except OSError as error:
            raise ValueError(f"Cannot write to {device['name']}: {error}")
        DEST_FILE.parent.mkdir(parents=True, exist_ok=True)
        DEST_FILE.write_text(json.dumps({"mount": mount, "path": str(path)}) + "\n", encoding="utf-8")
        return {"success": True, "name": device["name"], "path": str(path)}
    raise ValueError("That drive is no longer available.")


def _usage(path):
    try:
        usage = shutil.disk_usage(path)
    except OSError:
        return None

    percent = usage.used / usage.total * 100 if usage.total else 0

    return {
        "total_bytes": usage.total,
        "used_bytes": usage.used,
        "free_bytes": usage.free,
        "usage_percent": percent,
    }


def _kind_label(disk):
    """Human description of the physical disk behind a partition."""

    transport = (disk.get("tran") or "").lower()
    removable = bool(disk.get("rm")) or bool(disk.get("hotplug"))

    if transport == "usb" or (removable and transport in {"", "usb"}):
        return "usb", "USB drive"

    if transport == "nvme":
        return "internal", "NVMe SSD"

    if transport in {"sata", "ata", "sas", ""}:
        if str(disk.get("rota")) in {"0", "False", "false"} or disk.get("rota") is False:
            return "internal", "SSD"

        return "internal", "Hard disk"

    return "internal", transport.upper() or "Drive"


def _contains(mount, path):
    try:
        path.relative_to(mount)
        return True
    except ValueError:
        return False


def _linux_devices():

    try:
        output = subprocess.run(
            [
                "lsblk",
                "-J",
                "-b",
                "-o",
                "NAME,TYPE,SIZE,FSTYPE,LABEL,MOUNTPOINTS,TRAN,MODEL,RM,ROTA,HOTPLUG",
            ],
            capture_output=True,
            text=True,
            timeout=8,
        )

        tree = json.loads(output.stdout)["blockdevices"]
    except Exception:
        return _linux_devices_fallback()

    devices = []

    def walk(node, disk):

        if node.get("type") == "disk":
            disk = node

        mounts = [
            mount
            for mount in (node.get("mountpoints") or [])
            if mount and not mount.startswith("[")
        ]

        if mounts and disk is not None:
            devices.append((node, disk, mounts[0]))

        for child in node.get("children") or []:
            walk(child, disk)

    for top in tree:
        walk(top, top if top.get("type") == "disk" else None)

    results = []

    for node, disk, mount in devices:

        if mount.startswith(IGNORED_MOUNT_PREFIXES):
            continue

        fstype = (node.get("fstype") or "").lower()
        kind, kind_label = _kind_label(disk)

        usage = _usage(mount)

        if usage is None:
            continue

        # Small firmware partitions (EFI, recovery) are not backup targets.
        if kind == "internal" and fstype in {"vfat", "fat32"} and usage["total_bytes"] < 8 * 1024 ** 3:
            continue

        model = (disk.get("model") or "").strip()
        label = (node.get("label") or "").strip()

        if mount == "/":
            name = "This computer"
        else:
            name = label or Path(mount).name or mount

        results.append({
            "id": mount,
            "name": name,
            "label": label,
            "model": model,
            "mount": mount,
            "filesystem": fstype,
            "kind": kind,
            "kind_label": kind_label,
            "device": node.get("name"),
            "is_system": mount == "/",
            **usage,
        })

    return results


def _linux_devices_fallback():
    """No lsblk: use /proc/mounts and do not guess hardware types."""

    results = []

    try:
        lines = Path("/proc/mounts").read_text(encoding="utf-8").splitlines()
    except OSError:
        return results

    seen = set()

    for line in lines:
        parts = line.split()

        if len(parts) < 3:
            continue

        device, mount, fstype = parts[0], parts[1].replace("\\040", " "), parts[2]

        if not device.startswith("/dev/") or mount in seen:
            continue

        if mount.startswith(IGNORED_MOUNT_PREFIXES):
            continue

        usage = _usage(mount)

        if usage is None:
            continue

        seen.add(mount)

        removable = mount.startswith(("/media/", "/run/media/", "/mnt/"))

        results.append({
            "id": mount,
            "name": "This computer" if mount == "/" else (Path(mount).name or mount),
            "label": "",
            "model": "",
            "mount": mount,
            "filesystem": fstype,
            "kind": "usb" if removable else "internal",
            "kind_label": "Removable drive" if removable else "Drive",
            "device": device,
            "is_system": mount == "/",
            **usage,
        })

    return results


def _windows_devices():

    import ctypes

    kernel32 = ctypes.windll.kernel32
    mask = kernel32.GetLogicalDrives()
    system_drive = os.environ.get("SystemDrive", "C:").upper()

    results = []

    for index in range(26):

        if not mask & (1 << index):
            continue

        letter = chr(ord("A") + index)
        root = f"{letter}:\\"
        drive_type = kernel32.GetDriveTypeW(root)

        if drive_type not in (2, 3):  # removable, fixed
            continue

        usage = _usage(root)

        if usage is None or not usage["total_bytes"]:
            continue

        label_buffer = ctypes.create_unicode_buffer(261)
        fs_buffer = ctypes.create_unicode_buffer(261)

        ok = kernel32.GetVolumeInformationW(
            root,
            label_buffer,
            261,
            None,
            None,
            None,
            fs_buffer,
            261,
        )

        label = label_buffer.value if ok else ""
        removable = drive_type == 2

        results.append({
            "id": root,
            "name": (
                "This computer"
                if f"{letter}:" == system_drive
                else (label or f"Drive {letter}:")
            ),
            "label": label,
            "model": "",
            "mount": root,
            "filesystem": fs_buffer.value if ok else "",
            "kind": "usb" if removable else "internal",
            "kind_label": "Removable drive" if removable else "Internal drive",
            "device": f"{letter}:",
            "is_system": f"{letter}:" == system_drive,
            **usage,
        })

    return results


def list_storage_devices():
    """All usable drives, HostStick first, then this computer, then the rest."""

    devices = _windows_devices() if compat.IS_WINDOWS else _linux_devices()

    # The HostStick drive is the one whose mount contains our folder
    # (longest mount point wins, e.g. /media/user/HostStick over /).
    best = None

    for device in devices:
        try:
            mount = Path(device["mount"]).resolve()
        except OSError:
            continue

        if _contains(mount, ROOT.resolve()):
            if best is None or len(str(mount)) > len(str(best[1])):
                best = (device, mount)

    for device in devices:
        device["is_hoststick"] = best is not None and device is best[0]

        device["backup_path"] = str(_device_backup_path(device))
        device["is_backup_destination"] = device["backup_path"] == str(backups_root())

    devices.sort(
        key=lambda d: (
            not d["is_hoststick"],
            not d["is_system"],
            d["name"].lower(),
        )
    )

    return devices
