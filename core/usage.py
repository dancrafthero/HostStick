#!/usr/bin/env python3
"""What takes up the space on the HostStick drive.

The panel draws the drive to scale. ``shutil.disk_usage`` only knows used and
free, so this walks HostStick's own folders and adds them up by kind. A walk
can take a while on a slow stick, so it runs in the background, the last
result is kept for a few minutes and a request never waits for it.
"""

import os
import shutil
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MAX_AGE = 300.0  # seconds before the folders are walked again

MOD_FOLDERS = {"mods", "plugins"}

_lock = threading.Lock()
_state = {"parts": None, "servers": {}, "at": 0.0, "running": False}


def _size(path):
    """Bytes of all files below ``path``. Links are not followed."""
    total = 0
    stack = [str(path)]

    while stack:
        try:
            with os.scandir(stack.pop()) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        elif entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue

    return total


def _measure():
    servers = {}
    worlds = mods = 0

    try:
        folders = [f for f in (ROOT / "servers").iterdir() if f.is_dir()]
    except OSError:
        folders = []

    for folder in folders:
        own_mods = sum(
            _size(folder / name)
            for name in MOD_FOLDERS
            if (folder / name).is_dir()
        )
        total = _size(folder)
        servers[folder.name] = total
        mods += own_mods
        worlds += total - own_mods

    parts = {
        "servers": worlds,
        "mods": mods,
        "backups": _size(ROOT / "backups"),
        "software": _size(ROOT / "data") + _size(ROOT / "runtime"),
    }

    return parts, servers


def _refresh():
    try:
        parts, servers = _measure()
        with _lock:
            _state.update(parts=parts, servers=servers, at=time.time())
    finally:
        with _lock:
            _state["running"] = False


def drive_usage():
    """Total, used and free bytes, plus the last known split by kind."""
    with _lock:
        stale = time.time() - _state["at"] > MAX_AGE
        if stale and not _state["running"]:
            _state["running"] = True
            threading.Thread(
                target=_refresh,
                name="hoststick-usage",
                daemon=True,
            ).start()
        parts = dict(_state["parts"]) if _state["parts"] else None
        servers = dict(_state["servers"])

    disk = shutil.disk_usage(ROOT)

    if parts is not None:
        parts["other"] = max(0, disk.used - sum(parts.values()))

    return {
        "total_bytes": disk.total,
        "used_bytes": disk.used,
        "free_bytes": disk.free,
        "parts": parts,
        "servers": servers,
    }
