#!/usr/bin/env python3
"""HostStick self-update.

Checks HostStick's public GitHub repository for a newer release and, on the
user's confirmation, stops every running server and installs it.

A HostStick update is **code only**. The user's servers, worlds, settings and
backups live in ``servers/``, ``config/``, ``backups/``, ``data/``, ``runtime/``
and ``logs/`` — those directories are never written by an install, so a user's
data survives an upgrade.

The update source is the GitHub **Releases** page of ``GITHUB_REPO``. The latest
release's tag (``v1.2.3`` -> ``1.2.3``) is compared with the running ``VERSION``;
if it is newer, the release's ZIP (an attached ``*.zip`` asset if present,
otherwise GitHub's auto-generated source zip) is unpacked over the code tree.

Set the ``HOSTSTICK_UPDATE_URL`` environment variable to point at a different
JSON manifest (``{"version", "url", "notes"}``) to override GitHub — that is how
a dedicated update server can be switched on later.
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
VERSION = "1.0.3"

# HostStick's public repository — the panel's update button reads its Releases.
GITHUB_REPO = "dancrafthero/HostStick"
GITHUB_LATEST_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
GITHUB_RELEASES_PAGE = f"https://github.com/{GITHUB_REPO}/releases"

# Directories that an update never touches (the user's data).
PROTECTED_TOP_LEVEL = {
    "servers", "config", "backups", "data", "runtime", "logs",
    "_backups", ".git", "__pycache__", "System Volume Information",
}


def manifest_url():
    """Explicit override manifest, or "" to use GitHub releases."""
    return os.environ.get("HOSTSTICK_UPDATE_URL", "").strip()


def _user_agent():
    return "HostStick/" + VERSION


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


def _fetch_json(url, timeout=10):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": _user_agent(),
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _github_release():
    """Latest GitHub release, normalised to {version, url, notes}."""
    data = _fetch_json(GITHUB_LATEST_API)
    tag = str(data.get("tag_name") or data.get("name") or "").strip()
    version = tag[1:] if tag[:1].lower() == "v" else tag
    url = str(data.get("zipball_url") or "")
    for asset in data.get("assets", []) or []:
        name = str(asset.get("name", ""))
        if name.lower().endswith(".zip"):
            url = str(asset.get("browser_download_url") or url)
            break
    return {
        "version": version,
        "url": url,
        "notes": str(data.get("body") or ""),
    }


def _manifest():
    """The update manifest from the override URL, or from GitHub."""
    override = manifest_url()
    if override:
        data = _fetch_json(override)
        return {
            "version": str(data.get("version", "")),
            "url": str(data.get("url", "")),
            "notes": str(data.get("notes", "")),
        }
    return _github_release()


def check():
    """Ask the release channel whether a newer build is available."""
    result = {
        "current": VERSION,
        "latest": None,
        "update_available": False,
        "notes": "",
        "url": "",
        "source": "github" if not manifest_url() else "custom",
        "error": "",
    }

    try:
        data = _manifest()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            # No releases published yet — nothing to install.
            return result
        result["error"] = (
            f"Could not reach the HostStick update server (HTTP {error.code})."
        )
        return result
    except Exception as error:  # network / DNS / JSON
        result["error"] = (
            "Could not reach the HostStick update server "
            f"({error.__class__.__name__})."
        )
        return result

    latest = str(data.get("version", "")).strip()
    result["latest"] = latest or None
    result["notes"] = data.get("notes", "")
    result["url"] = data.get("url", "")
    result["update_available"] = bool(latest) and is_newer(latest, VERSION)
    return result


def _download(url, destination):
    request = urllib.request.Request(url, headers={"User-Agent": _user_agent()})
    with urllib.request.urlopen(request, timeout=120) as response:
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


def _common_top_dir(names):
    """The shared top-level folder of an archive ('x/'), or ''.

    GitHub source zips wrap everything in one folder like
    ``dancrafthero-HostStick-<sha>/`` which must be stripped on unpack.
    """
    tops = set()
    for name in names:
        cleaned = name.replace("\\", "/").strip("/")
        if not cleaned:
            continue
        parts = cleaned.split("/")
        if len(parts) < 2:
            return ""
        tops.add(parts[0])
    return (tops.pop() + "/") if len(tops) == 1 else ""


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
            "message": f"HostStick is already up to date (v{info['current']}).",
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
            prefix = _common_top_dir(
                [m.filename for m in bundle.infolist() if not m.is_dir()]
            )
            for member in bundle.infolist():
                if member.is_dir():
                    continue
                name = member.filename.replace("\\", "/")
                if prefix and name.startswith(prefix):
                    name = name[len(prefix):]
                if not _is_safe_member(name):
                    continue
                target = (ROOT / name).resolve()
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
