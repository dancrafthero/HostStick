#!/usr/bin/env python3
"""Managed child processes (Linux + Windows)."""

import subprocess
from pathlib import Path

try:
    from . import compat
except ImportError:  # pragma: no cover - script style import
    import compat


class ManagedProcess:

    def __init__(self, command, working_directory, log_file=None, env=None):
        self.command = list(command)
        self.working_directory = Path(working_directory)
        self.log_file = Path(log_file) if log_file else None
        self.env = dict(env) if env else {}
        self.process = None
        self._log_handle = None

    @property
    def pid(self):
        return None if self.process is None else self.process.pid

    @property
    def running(self):
        return self.process is not None and self.process.poll() is None

    @property
    def return_code(self):
        return None if self.process is None else self.process.poll()

    def start(self):
        if self.running:
            raise RuntimeError("Process is already running.")

        self.working_directory.mkdir(parents=True, exist_ok=True)

        stdout = subprocess.PIPE
        stderr = subprocess.STDOUT

        if self.log_file:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            self._log_handle = self.log_file.open("a", encoding="utf-8")
            stdout = self._log_handle

        try:
            environment = None

            if self.env:
                environment = os.environ.copy()
                environment.update(self.env)

            self.process = subprocess.Popen(
                self.command,
                cwd=self.working_directory,
                stdin=subprocess.PIPE,
                stdout=stdout,
                stderr=stderr,
                text=True,
                bufsize=1,
                env=environment,
                **compat.popen_group_kwargs()
            )
        except Exception:
            self._close_log()
            raise

        return self.process.pid

    def send(self, command):
        if not self.running:
            raise RuntimeError("Process is not running.")

        if self.process.stdin is None:
            raise RuntimeError("Process stdin is unavailable.")

        try:
            self.process.stdin.write(command + "\n")
            self.process.stdin.flush()
        except (BrokenPipeError, OSError, ValueError) as error:
            raise RuntimeError("Unable to send command to process.") from error

    def poll(self):
        return None if self.process is None else self.process.poll()

    def wait(self, timeout=None):
        if self.process is None:
            return None

        result = self.process.wait(timeout=timeout)
        self._close_log()
        return result

    def stop(self, timeout=10):
        if not self.running:
            self._close_log()
            return

        try:
            if self.process.stdin:
                self.process.stdin.close()
        except Exception:
            pass

        try:
            self.process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.kill()

        self._close_log()

    def terminate(self, timeout=10):
        if not self.running:
            self._close_log()
            return

        compat.terminate_pid(self.process.pid)

        try:
            self.process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.kill()

        self._close_log()

    def kill(self):
        if not self.running:
            self._close_log()
            return

        # SIGTERM first; a Minecraft JVM runs its shutdown hook (saving the
        # world) on SIGTERM, so give it a generous window before SIGKILL.
        compat.terminate_pid(self.process.pid)

        try:
            self.process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            compat.terminate_pid(self.process.pid, force=True)

            try:
                self.process.wait(timeout=10)
            except Exception:
                pass

        self._close_log()

    def _close_log(self):
        if self._log_handle:
            try:
                self._log_handle.close()
            except Exception:
                pass

            self._log_handle = None

    def close(self):
        if self.running:
            self.stop()
        else:
            self._close_log()


class ProcessManager:

    def __init__(self):
        self.processes = {}

    def create(self, name, command, working_directory, log_file=None, env=None):
        if name in self.processes:
            raise ValueError(f"Process already exists: {name}")

        process = ManagedProcess(
            command=command,
            working_directory=working_directory,
            log_file=log_file,
            env=env,
        )

        self.processes[name] = process
        return process

    def get(self, name):
        return self.processes.get(name)

    def remove(self, name):
        process = self.processes.get(name)

        if process is None:
            return False

        process.close()
        del self.processes[name]
        return True

    def running(self):
        return {
            name: process
            for name, process in self.processes.items()
            if process.running
        }

    def stop_all(self):
        for process in list(self.processes.values()):
            process.stop()
