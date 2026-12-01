#!/usr/bin/env python3
"""Tracks running server processes across panel restarts (Linux + Windows)."""

import json
import time
from pathlib import Path

try:
    from . import compat
except ImportError:  # pragma: no cover - script style import
    import compat

ROOT = Path(__file__).resolve().parent.parent
RUNTIME_DIR = ROOT / "runtime"


class RuntimeManager:

    def __init__(self):
        RUNTIME_DIR.mkdir(parents=True, exist_ok=True)

    def runtime_file(self, name):
        return RUNTIME_DIR / f"{name}.json"

    def save(self, name, pid, command):
        data = {
            "name": name,
            "pid": pid,
            "command": list(command),
            "started_at": time.time(),
            "process_start_time": self.get_process_start_time(pid),
        }

        with self.runtime_file(name).open("w", encoding="utf-8") as file:
            json.dump(data, file, indent=4)

        return data

    def load(self, name):
        runtime_file = self.runtime_file(name)

        if not runtime_file.exists():
            return None

        try:
            with runtime_file.open("r", encoding="utf-8") as file:
                return json.load(file)
        except Exception:
            return None

    def remove(self, name):
        runtime_file = self.runtime_file(name)

        if runtime_file.exists():
            try:
                runtime_file.unlink()
            except OSError:
                pass

    # -- process inspection (delegated to the platform layer) -------------

    def process_exists(self, pid):
        return compat.pid_alive(pid)

    def get_process_start_time(self, pid):
        return compat.process_start_time(pid)

    def get_process_command(self, pid):
        return compat.process_command(pid)

    def process_matches_runtime(self, runtime):
        if not runtime:
            return False

        pid = runtime.get("pid")

        if not self.process_exists(pid):
            return False

        expected_start = runtime.get("process_start_time")

        if expected_start is not None:
            actual_start = self.get_process_start_time(pid)

            if actual_start is None or actual_start != expected_start:
                return False

        expected_command = runtime.get("command")

        if expected_command:
            actual_command = self.get_process_command(pid)

            # Not every platform can report a command line (Windows). The
            # start-time check above already protects against PID reuse.
            if actual_command is not None:
                if str(actual_command[0]) != str(expected_command[0]):
                    return False

        return True

    def get_pid(self, name):
        runtime = self.load(name)

        if not runtime:
            return None

        if not self.process_matches_runtime(runtime):
            self.remove(name)
            return None

        return runtime.get("pid")

    def is_running(self, name):
        return self.get_pid(name) is not None

    def stop_process(self, name, timeout=10):
        runtime = self.load(name)

        if not runtime:
            return False

        pid = runtime.get("pid")

        if not self.process_matches_runtime(runtime):
            self.remove(name)
            return False

        if not compat.terminate_pid(pid):
            self.remove(name)
            return False

        if not compat.wait_for_exit(pid, timeout):
            compat.terminate_pid(pid, force=True)
            compat.wait_for_exit(pid, 5)

        self.remove(name)
        return True

    def list_runtime(self):
        results = []

        for runtime_file in RUNTIME_DIR.glob("*.json"):
            try:
                with runtime_file.open("r", encoding="utf-8") as file:
                    results.append(json.load(file))
            except Exception:
                continue

        return results
