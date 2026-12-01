"""
SteamCMD installer for downloaded game servers.

SteamCMD is fetched into <project>/runtime/steamcmd on first use. Nothing is
installed until the operator explicitly asks for it (consistent with the
Minecraft side, where no versions are installed by default).

A single install job per server is tracked in memory so the panel can show
progress and the log while a server is being installed or updated.
"""

import os
import shutil
import subprocess
import tarfile
import threading
import time
import urllib.request
from pathlib import Path

STEAMCMD_URL = (
    "https://steamcdn-a.akamaihd.net/client/installer/steamcmd_linux.tar.gz"
)


def runtime_dir():
    return Path(__file__).resolve().parent.parent / "runtime"


def steamcmd_dir():
    return runtime_dir() / "steamcmd"


def steamcmd_script():
    return steamcmd_dir() / "steamcmd.sh"


def _log(on_log, message):
    if on_log:
        try:
            on_log(str(message))
        except Exception:
            pass


def ensure_steamcmd(on_log=None):
    """Download + bootstrap SteamCMD if it is not already present."""
    script = steamcmd_script()

    if script.exists():
        return True

    target = steamcmd_dir()
    target.mkdir(parents=True, exist_ok=True)

    archive = target / "steamcmd_linux.tar.gz"

    if not archive.exists():
        _log(on_log, "Downloading SteamCMD…")
        urllib.request.urlretrieve(STEAMCMD_URL, archive)

    _log(on_log, "Extracting SteamCMD…")
    with tarfile.open(archive) as handle:
        handle.extractall(target)

    os.chmod(script, 0o755)

    _log(on_log, "Bootstrapping SteamCMD…")
    try:
        subprocess.run(
            [str(script), "+quit"],
            cwd=str(target),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=600,
        )
    except Exception as error:
        _log(on_log, f"SteamCMD bootstrap warning: {error}")

    return script.exists()


def install_app(appid, directory, on_log=None, beta=None, platform="linux"):
    """Install/update one Steam app into ``directory`` (anonymous login)."""
    if not ensure_steamcmd(on_log):
        raise RuntimeError("SteamCMD is unavailable.")

    Path(directory).mkdir(parents=True, exist_ok=True)

    args = [
        str(steamcmd_script()),
        "+force_install_dir", str(directory),
        "+login", "anonymous",
        "+app_update", str(appid),
    ]

    if beta:
        args += ["-beta", str(beta)]

    args += ["validate", "+quit"]

    _log(on_log, "Running SteamCMD for app " + str(appid) + " …")

    process = subprocess.Popen(
        args,
        cwd=str(steamcmd_dir()),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    for line in process.stdout:
        line = line.rstrip("\n")
        if line:
            _log(on_log, line)

    return process.wait()


class InstallManager:
    """Tracks one install/update job per server name."""

    def __init__(self):
        self._jobs = {}
        self._lock = threading.Lock()

    def status(self, name):
        with self._lock:
            job = self._jobs.get(name)
            if not job:
                return {"state": "idle", "log": []}
            return {
                "state": job["state"],
                "started_at": job["started_at"],
                "finished_at": job["finished_at"],
                "returncode": job.get("returncode"),
                "log": list(job["log"][-400:]),
            }

    def is_running(self, name):
        with self._lock:
            job = self._jobs.get(name)
            return bool(job and job["state"] == "running")

    def start(self, name, appid, directory, beta=None):
        if self.is_running(name):
            raise RuntimeError("An install is already running.")

        with self._lock:
            self._jobs[name] = {
                "state": "running",
                "log": [],
                "started_at": time.time(),
                "finished_at": None,
            }

        def on_log(message):
            with self._lock:
                job = self._jobs.get(name)
                if job is not None:
                    job["log"].append(message)

        def run():
            code = None
            try:
                code = install_app(
                    appid, directory, on_log=on_log, beta=beta
                )
                state = "done" if code == 0 else "error"
            except Exception as error:
                on_log(f"Install failed: {error}")
                state = "error"

            with self._lock:
                job = self._jobs.get(name)
                if job is not None:
                    job["state"] = state
                    job["returncode"] = code
                    job["finished_at"] = time.time()

        threading.Thread(target=run, daemon=True).start()
        return True
