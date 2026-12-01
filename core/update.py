#!/usr/bin/env python3
"""HostStick self-update.

Checks the official release channel for a newer HostStick build and, on the
user's confirmation, stops every running server and installs it.

A HostStick update is **code only**. The user's servers, worlds, settings and
backups live in ``servers/``, ``config/``, ``backups/``, ``data/``, ``runtime/``
and ``logs/`` — those directories are never written by an install, so a user's
data survives an upgrade untouched.

The official release host (the VPS website) does not exist yet, so ``check()``
reports that it cannot reach the update server unless ``HOSTSTICK_UPDATE_URL``
points at a real manifest. The manifest is a small JSON file::

    {"version": "1.2.0", "url": "https://.../hoststick-1.2.0.zip", "notes": "..."}
"""

import json
import os
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent

# The running HostStick version.
VERSION = "1.0.0"

# Set once the HostStick website exists.
DEFAULT_MANIFEST_URL = "https://hoststick.example/releases/version.json"

# Directories that an update never touches (the user's data).
PROTECTED_TOP_LEVEL = {
    "servers", "config", "backups", "data", "runtime", "logs",
    "_backups", ".git", "__pycache__", "System Volume Information",
}


def manifest_url():
    return os.environ.get("HOSTSTICK_UPDATE_URL", DEFAULT_MANIFEST_URL)


def _parse_version(value):
    parts = []
    for chunk in str(value or "").split("."):
        digits = ""
        for ch in chunk:
            if ch.isdigit():
                digits += ch
            else:
                break
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def is_newer(latest, current):
    """True when `latest` is a strictly higher dotted version than `current`."""
    a = list(_parse_version(latest))
    b = list(_parse_version(current))
    width = max(len(a), len(b))
    a += [0] * (width - len(a))
    b += [0] * (width - len(b))
    return tuple(a) > tuple(b)


def _fetch_json(url, timeout=8):
    request = urllib.request.Request(
        url, headers={"User-Agent": "HostStick/" + VERSION}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def check():
    """Ask the release channel whether a newer build is available."""
    result = {
        "current": VERSION,
        "latest": None,
        "update_available": False,
        "notes": "",
        "url": "",
        "error": "",
    }

    try:
        data = _fetch_json(manifest_url())
    except Exception as error:  # network / DNS / HTTP / JSON
        result["error"] = (
            "Could not reach the HostStick update server "
            f"({error.__class__.__name__})."
        )
        return result

    latest = str(data.get("version", "")).strip()
    result["latest"] = latest or None
    result["notes"] = str(data.get("notes", ""))
    result["url"] = str(data.get("url", ""))
    result["update_available"] = bool(latest) and is_newer(latest, VERSION)
    return result


def _download(url, destination):
    request = urllib.request.Request(
        url, headers={"User-Agent": "HostStick/" + VERSION}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        with open(destination, "wb") as handle:
            while True:
                chunk = response.read(65536)
                if not chunk:
                    break
                handle.write(chunk)


def _is_safe_member(name):
    """Reject absolute paths, parent escapes, and protected directories."""
    cleaned = name.replace("\\", "/").lstrip("/")
    if not cleaned:
        return False
    parts = Path(cleaned).parts
    if any(part == ".." for part in parts):
        return False
    if parts and parts[0] in PROTECTED_TOP_LEVEL:
        return False
    return True


def install(controller):
    """Stop all servers and install the newest build. Data is preserved.

    The download is fetched and validated *before* any server is stopped, so a
    dead update server never takes the user's servers down for nothing.
    """
    info = check()

    if info["error"]:
        return {"success": False, "stopped": [], "message": info["error"]}

    if not info["update_available"]:
        return {
            "success": False,
            "stopped": [],
            "message": "HostStick is already up to date "
                       f"(v{info['current']}).",
        }

    payload_url = info["url"]
    if not payload_url:
        return {
            "success": False,
            "stopped": [],
            "message": "The update server did not provide a download URL.",
        }

    # Stage the download first — only stop servers once we have a valid zip.
    tmp_dir = Path(tempfile.mkdtemp(prefix="hoststick-update-"))
    archive = tmp_dir / "update.zip"
    try:
        _download(payload_url, archive)
        if not zipfile.is_zipfile(archive):
            raise ValueError("the downloaded update was not a valid archive")
    except Exception as error:
        return {
            "success": False,
            "stopped": [],
            "message": f"Update download failed ({error.__class__.__name__}); "
                       "your servers were left running.",
        }

    # Now stop every server (saving worlds) before touching code.
    try:
        stopped = controller.stop_all()
    except Exception as error:
        return {
            "success": False,
            "stopped": [],
            "message": f"Could not stop servers ({error.__class__.__name__}); "
                       "update aborted.",
        }

    installed = 0
    try:
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.infolist():
                if member.is_dir() or not _is_safe_member(member.filename):
                    continue
                target = (ROOT / member.filename).resolve()
                try:
                    target.relative_to(ROOT.resolve())
                except ValueError:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_name(target.name + ".update-tmp")
                with bundle.open(member) as source, open(tmp, "wb") as out:
                    out.write(source.read())
                tmp.replace(target)
                installed += 1
    except Exception as error:
        return {
            "success": False,
            "stopped": stopped,
            "message": f"Update install failed ({error.__class__.__name__}) "
                       f"after stopping servers; {installed} files written.",
        }
    finally:
        try:
            archive.unlink()
            tmp_dir.rmdir()
        except OSError:
            pass

    return {
        "success": True,
        "installed": installed,
        "stopped": stopped,
        "latest": info["latest"],
        "message": f"Updated to HostStick v{info['latest']} "
                   f"({installed} files). Restart HostStick to finish.",
    }
