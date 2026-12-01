#!/usr/bin/env python3
"""Scheduled tasks: scheduled restarts, backups and console commands.

Tasks live in config/schedules.json (so they travel with the drive). The
scheduler runs inside the panel process, so it only fires while HostStick is
running. A task whose time passed while HostStick was off is not run
afterwards.
"""

import json
import re
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
SCHEDULE_FILE = CONFIG_DIR / "schedules.json"
STATE_FILE = ROOT / "runtime" / "scheduler_state.json"

HISTORY_LIMIT = 60
TICK_SECONDS = 10
MAX_WARN_SECONDS = 600

ACTIONS = ("restart", "stop", "start", "backup", "command")
SCOPES = ("included", "all", "selected")

TIME_PATTERN = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

DEFAULT_TASKS = [
    {
        "id": "nightly-restart",
        "name": "Scheduled restart group",
        "enabled": True,
        "action": "restart",
        "scope": "included",
        "servers": [],
        "time": "03:00",
        "days": [0, 1, 2, 3, 4, 5, 6],
        "command": "",
        "warn_seconds": 30,
        "builtin": True,
    }
]

SUGGESTIONS = [
    {"label": "Restart servers", "action": "restart", "command": ""},
    {"label": "Create a backup", "action": "backup", "command": ""},
    {"label": "Stop servers", "action": "stop", "command": ""},
    {"label": "Start servers", "action": "start", "command": ""},
    {"label": "Save the world", "action": "command", "command": "save-all"},
    {"label": "Announce a message", "action": "command", "command": "say The server has a message for everyone!"},
    {"label": "Clear the weather", "action": "command", "command": "weather clear"},
    {"label": "Set the time to day", "action": "command", "command": "time set day"},
    {"label": "Remove dropped items", "action": "command", "command": "kill @e[type=item]"},
]


def _atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


class Scheduler:

    def __init__(self, api):
        self.api = api
        self._lock = threading.RLock()
        self._running_tasks = set()
        self._stop = threading.Event()
        self._thread = None
        self._ensure_defaults()

    # -- persistence -------------------------------------------------------

    def _ensure_defaults(self):
        with self._lock:
            if SCHEDULE_FILE.exists():
                return

            _atomic_write(
                SCHEDULE_FILE,
                {"version": 1, "tasks": [dict(t) for t in DEFAULT_TASKS]},
            )

    def _load_tasks(self):
        try:
            data = json.loads(SCHEDULE_FILE.read_text(encoding="utf-8"))
            tasks = data.get("tasks", [])
            return tasks if isinstance(tasks, list) else []
        except (OSError, ValueError):
            return [dict(t) for t in DEFAULT_TASKS]

    def _save_tasks(self, tasks):
        _atomic_write(SCHEDULE_FILE, {"version": 1, "tasks": tasks})

    def _load_state(self):
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("last_run", {})
                data.setdefault("history", [])
                return data
        except (OSError, ValueError):
            pass

        return {"last_run": {}, "history": []}

    def _save_state(self, state):
        state["history"] = state["history"][-HISTORY_LIMIT:]
        _atomic_write(STATE_FILE, state)

    # -- public API --------------------------------------------------------

    def snapshot(self):
        with self._lock:
            tasks = self._load_tasks()
            state = self._load_state()

        now = datetime.now().astimezone()

        result = []

        for task in tasks:
            item = dict(task)
            item["last_run"] = state["last_run"].get(task.get("id"))
            item["next_run"] = self._next_run(task, now)
            item["running"] = task.get("id") in self._running_tasks
            item["targets"] = [s.name for s in self._targets(task)]
            result.append(item)

        return {
            "tasks": result,
            "history": list(reversed(state["history"])),
            "suggestions": SUGGESTIONS,
            "server_time": now.isoformat(timespec="seconds"),
            "timezone": now.tzname() or "",
        }

    def create(self, data):
        task = self._clean_task(data)
        task["id"] = "task-" + uuid.uuid4().hex[:8]
        task["builtin"] = False

        with self._lock:
            tasks = self._load_tasks()
            tasks.append(task)
            self._save_tasks(tasks)

        return task

    def update(self, task_id, data):
        with self._lock:
            tasks = self._load_tasks()

            for index, existing in enumerate(tasks):
                if existing.get("id") == task_id:
                    task = self._clean_task(data, existing)
                    task["id"] = task_id
                    task["builtin"] = bool(existing.get("builtin"))
                    tasks[index] = task
                    self._save_tasks(tasks)
                    return task

        raise FileNotFoundError("Scheduled task not found.")

    def delete(self, task_id):
        with self._lock:
            tasks = self._load_tasks()

            for existing in tasks:
                if existing.get("id") == task_id:
                    if existing.get("builtin"):
                        raise ValueError(
                            "The built-in scheduled restart group cannot be deleted. "
                            "Turn it off instead."
                        )

                    tasks.remove(existing)
                    self._save_tasks(tasks)
                    return {"success": True, "deleted": task_id}

        raise FileNotFoundError("Scheduled task not found.")

    def run_now(self, task_id):
        with self._lock:
            tasks = self._load_tasks()

        for task in tasks:
            if task.get("id") == task_id:
                if task_id in self._running_tasks:
                    raise RuntimeError("That task is already running.")

                threading.Thread(
                    target=self._run_task,
                    args=(task, "manual"),
                    name=f"schedule-{task_id}",
                    daemon=True,
                ).start()

                return {"success": True, "started": task_id}

        raise FileNotFoundError("Scheduled task not found.")

    # -- validation --------------------------------------------------------

    def _clean_task(self, data, existing=None):

        if not isinstance(data, dict):
            raise ValueError("Task must be a JSON object.")

        base = dict(existing or {})

        trigger = str(data.get("trigger", base.get("trigger", "time"))).strip().lower()

        if trigger not in ("time", "startup"):
            raise ValueError("Unknown task trigger: " + trigger)

        if trigger == "startup":
            data = dict(data, time="00:00", days=[0, 1, 2, 3, 4, 5, 6])

        def pick(key, default=None):
            return data[key] if key in data else base.get(key, default)

        name = str(pick("name", "")).strip()

        if not name:
            raise ValueError("Give the task a name.")

        if len(name) > 80:
            raise ValueError("Task name is too long (80 characters maximum).")

        action = str(pick("action", "restart")).strip().lower()

        if action not in ACTIONS:
            raise ValueError("Unknown task action: " + action)

        scope = str(pick("scope", "included")).strip().lower()

        if scope not in SCOPES:
            raise ValueError("Unknown task scope: " + scope)

        servers = pick("servers", [])

        if not isinstance(servers, list):
            raise ValueError("Servers must be a list of names.")

        servers = [str(s) for s in servers]

        if scope == "selected" and not servers:
            raise ValueError("Choose at least one server for this task.")

        at = str(pick("time", "03:00")).strip()

        if not TIME_PATTERN.match(at):
            raise ValueError("Time must look like 03:00 (24-hour).")

        days = pick("days", [0, 1, 2, 3, 4, 5, 6])

        if not isinstance(days, list) or not days:
            raise ValueError("Choose at least one day.")

        try:
            days = sorted({int(d) for d in days})
        except (TypeError, ValueError):
            raise ValueError("Days must be numbers 0 (Monday) to 6 (Sunday).")

        if any(d < 0 or d > 6 for d in days):
            raise ValueError("Days must be numbers 0 (Monday) to 6 (Sunday).")

        command = str(pick("command", "")).replace("\r", " ").replace("\n", " ").strip()

        if command.startswith("/"):
            command = command[1:].strip()

        if action == "command" and not command:
            raise ValueError("Enter the console command to run.")

        if len(command) > 400:
            raise ValueError("Command is too long (400 characters maximum).")

        try:
            warn = int(pick("warn_seconds", 30))
        except (TypeError, ValueError):
            raise ValueError("Warning time must be a number of seconds.")

        warn = max(0, min(warn, MAX_WARN_SECONDS))

        return {
            "name": name,
            "enabled": bool(pick("enabled", True)),
            "trigger": trigger,
            "action": action,
            "scope": scope,
            "servers": servers,
            "time": at,
            "days": days,
            "command": command if action == "command" else "",
            "warn_seconds": warn,
        }

    # -- scheduling --------------------------------------------------------

    def _next_run(self, task, now):

        if not task.get("enabled") or task.get("trigger") == "startup":
            return None

        match = TIME_PATTERN.match(str(task.get("time", "")))

        if not match:
            return None

        hour, minute = int(match.group(1)), int(match.group(2))
        days = task.get("days") or list(range(7))

        from datetime import timedelta

        for offset in range(0, 8):
            candidate = (now + timedelta(days=offset)).replace(
                hour=hour,
                minute=minute,
                second=0,
                microsecond=0,
            )

            if candidate > now and candidate.weekday() in days:
                return candidate.isoformat(timespec="seconds")

        return None

    def start(self):
        if self._thread and self._thread.is_alive():
            return

        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop,
            name="hoststick-scheduler",
            daemon=True,
        )
        self._thread.start()
        threading.Thread(
            target=self._run_startup_tasks,
            name="hoststick-startup-tasks",
            daemon=True,
        ).start()

    def _run_startup_tasks(self):
        time.sleep(3)

        with self._lock:
            tasks = self._load_tasks()

        for task in tasks:
            if task.get("enabled") and task.get("trigger") == "startup":
                threading.Thread(
                    target=self._run_task,
                    args=(task, "startup"),
                    daemon=True,
                ).start()

    def stop(self):
        self._stop.set()

    def _loop(self):

        while not self._stop.wait(TICK_SECONDS):

            try:
                self._tick()
            except Exception as error:  # never let the loop die
                print("[HostStick scheduler] tick failed:", repr(error))

    def _tick(self):

        now = datetime.now()
        minute_key = now.strftime("%Y-%m-%d %H:%M")

        with self._lock:
            tasks = self._load_tasks()
            state = self._load_state()

            due = []

            for task in tasks:
                if not task.get("enabled") or task.get("trigger") == "startup":
                    continue

                if task.get("time") != now.strftime("%H:%M"):
                    continue

                if now.weekday() not in (task.get("days") or range(7)):
                    continue

                if state["last_run"].get(task.get("id")) == minute_key:
                    continue

                if task.get("id") in self._running_tasks:
                    continue

                state["last_run"][task["id"]] = minute_key
                due.append(task)

            if due:
                self._save_state(state)

        for task in due:
            threading.Thread(
                target=self._run_task,
                args=(task, "schedule"),
                name=f"schedule-{task['id']}",
                daemon=True,
            ).start()

    # -- running -----------------------------------------------------------

    def _targets(self, task):
        try:
            servers = self.api.server_manager.list_servers()
        except Exception:
            return []

        scope = task.get("scope", "included")

        if scope == "all":
            return servers

        if scope == "selected":
            wanted = set(task.get("servers") or [])
            return [s for s in servers if s.name in wanted]

        return [s for s in servers if s.include_in_restart]

    def _log_history(self, task, trigger, results, started):

        entry = {
            "time": started,
            "task_id": task.get("id"),
            "task": task.get("name"),
            "action": task.get("action"),
            "trigger": trigger,
            "results": results,
            "ok": all(r.get("ok") for r in results) if results else True,
        }

        with self._lock:
            state = self._load_state()

            if trigger == "manual":
                state["last_run"][task["id"]] = datetime.now().strftime("%Y-%m-%d %H:%M")

            state["history"].append(entry)
            self._save_state(state)

    def _say(self, name, text):
        process = self.api.controller.processes.get(name)

        if process is not None and process.running:
            try:
                process.send("say " + text)
            except RuntimeError:
                pass

    def _run_task(self, task, trigger):

        task_id = task.get("id")

        with self._lock:
            if task_id in self._running_tasks:
                return

            self._running_tasks.add(task_id)

        started = datetime.now().astimezone().isoformat(timespec="seconds")
        results = []

        try:
            action = task.get("action")
            controller = self.api.controller
            targets = self._targets(task)

            if not targets:
                results.append({
                    "server": "-",
                    "ok": True,
                    "message": "No servers matched this task.",
                })

            # ---- advance warning for restart / stop ---------------------
            if action in {"restart", "stop"}:
                warn = int(task.get("warn_seconds") or 0)
                verb = "restarting" if action == "restart" else "shutting down"
                announced = False

                for server in targets:
                    try:
                        if controller.status(server.name)["state"] == "RUNNING":
                            self._say(
                                server.name,
                                f"[HostStick] Server {verb} in {warn} seconds.",
                            )
                            announced = True
                    except Exception:
                        pass

                if warn > 0 and announced:
                    time.sleep(warn)

            for server in targets:
                name = server.name

                try:
                    results.append(self._run_one(task, name))
                except Exception as error:
                    results.append({
                        "server": name,
                        "ok": False,
                        "message": str(error),
                    })

        finally:
            with self._lock:
                self._running_tasks.discard(task_id)

        self._log_history(task, trigger, results, started)

    def _run_one(self, task, name):

        controller = self.api.controller
        action = task.get("action")
        state = controller.status(name)["state"]

        if action == "restart":
            if state in {"RUNNING", "CRASHED"}:
                controller.restart(name)
                return {"server": name, "ok": True, "message": "Restarted."}

            return {"server": name, "ok": True, "message": f"Skipped ({state.lower()})."}

        if action == "stop":
            if state in {"RUNNING", "CRASHED"}:
                controller.stop(name)
                return {"server": name, "ok": True, "message": "Stopped."}

            return {"server": name, "ok": True, "message": f"Skipped ({state.lower()})."}

        if action == "start":
            if state in {"STOPPED", "CRASHED"}:
                controller.start(name)
                return {"server": name, "ok": True, "message": "Started."}

            return {"server": name, "ok": True, "message": f"Skipped ({state.lower()})."}

        if action == "backup":
            backup = self.api.backups.create_backup(
                name=name,
                description="Scheduled: " + str(task.get("name")),
                stop_running=False,
            )
            return {
                "server": name,
                "ok": True,
                "message": "Backup " + str(backup.get("id")) + " created.",
            }

        if action == "command":
            process = controller.processes.get(name)

            if state != "RUNNING" or process is None or not process.running:
                return {"server": name, "ok": True, "message": "Skipped (not running)."}

            process.send(task.get("command", ""))
            return {"server": name, "ok": True, "message": "Command sent."}

        return {"server": name, "ok": False, "message": "Unknown action."}
