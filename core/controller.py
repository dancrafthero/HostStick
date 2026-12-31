#!/usr/bin/env python3

import threading
import time
from pathlib import Path

from . import compat
from .adapters import get_adapter
from .port_manager import PortManager
from .process import ProcessManager
from .runtime import RuntimeManager
from .servers import ServerManager


class ServerController:

    def __init__(self):
        self.servers = ServerManager()
        self.processes = ProcessManager()
        self.runtime = RuntimeManager()
        self.ports = PortManager(self.servers)

        # Callables run as hook(name, process, log_file) after a server starts.
        self.post_start_hooks = []

    # ---------------------------------------------------------
    # Helpers
    # ---------------------------------------------------------

    def get_server(self, name):
        return self.servers.load_server(name)

    # ---------------------------------------------------------
    # Memory
    # ---------------------------------------------------------

    def _memory_limit_bytes(self, value):
        if value is None:
            return 0

        text = str(value).strip().upper()

        if not text:
            return 0

        multipliers = {
            "K": 1024,
            "KB": 1024,
            "M": 1024 ** 2,
            "MB": 1024 ** 2,
            "G": 1024 ** 3,
            "GB": 1024 ** 3,
            "T": 1024 ** 4,
            "TB": 1024 ** 4,
        }

        for suffix in ("GB", "G", "MB", "M", "KB", "K", "TB", "T"):
            if text.endswith(suffix):
                number = text[:-len(suffix)]

                try:
                    return int(
                        float(number) *
                        multipliers[suffix]
                    )
                except (TypeError, ValueError):
                    return 0

        try:
            return int(float(text))
        except (TypeError, ValueError):
            return 0

    def _process_memory_bytes(self, pid):
        return compat.process_rss_bytes(pid)

    def _memory_info(self, server, pid):
        used_bytes = self._process_memory_bytes(pid)

        maximum_bytes = self._memory_limit_bytes(
            server.memory_max
        )

        used_gb = (
            used_bytes /
            (1024 ** 3)
        )

        max_gb = (
            maximum_bytes /
            (1024 ** 3)
        )

        used_percent = (
            used_bytes /
            maximum_bytes *
            100
            if maximum_bytes
            else 0
        )

        return {
            "used_bytes": used_bytes,
            "max_bytes": maximum_bytes,
            "used_gb": used_gb,
            "max_gb": max_gb,
            "used_percent": used_percent,
        }

    # ---------------------------------------------------------
    # Uptime
    # ---------------------------------------------------------

    def _uptime_info(self, runtime):
        if not runtime:
            return {
                "uptime_seconds": 0,
                "uptime": "0s",
                "started_at": None,
            }

        started_at = runtime.get("started_at")

        if started_at is None:
            return {
                "uptime_seconds": 0,
                "uptime": "0s",
                "started_at": None,
            }

        try:
            elapsed = max(
                0,
                int(
                    time.time() -
                    float(started_at)
                )
            )
        except (
            TypeError,
            ValueError
        ):
            return {
                "uptime_seconds": 0,
                "uptime": "0s",
                "started_at": None,
            }

        days, remainder = divmod(
            elapsed,
            86400
        )

        hours, remainder = divmod(
            remainder,
            3600
        )

        minutes, seconds = divmod(
            remainder,
            60
        )

        if days:
            uptime = (
                f"{days}d "
                f"{hours:02d}h "
                f"{minutes:02d}m"
            )

        elif hours:
            uptime = (
                f"{hours}h "
                f"{minutes:02d}m "
                f"{seconds:02d}s"
            )

        elif minutes:
            uptime = (
                f"{minutes}m "
                f"{seconds:02d}s"
            )

        else:
            uptime = f"{seconds}s"

        return {
            "uptime_seconds": elapsed,
            "uptime": uptime,
            "started_at": started_at,
        }

    # ---------------------------------------------------------
    # Status formatting
    # ---------------------------------------------------------

    def _status_data(
        self,
        server,
        state,
        pid=None,
        runtime=None,
        port_changes=None
    ):
        memory = self._memory_info(
            server,
            pid
        )

        uptime = self._uptime_info(
            runtime
        )

        return {
            "name": server.name,
            "state": state,
            "pid": pid,

            "port": server.port,
            "management_port": server.management_port,

            "type": server.server_type,
            "version": server.version,
            "software": server.software,
            "loader": server.loader,

            "memory_min": server.memory_min,
            "memory_max": server.memory_max,

            "enabled": server.enabled,
            "directory": server.directory,

            "include_in_restart": getattr(
                server,
                "include_in_restart",
                False
            ),
            "secure_access": getattr(
                server,
                "secure_access",
                False
            ),
            "relay_enabled": getattr(
                server,
                "relay_enabled",
                True
            ),
            "bedrock_port": getattr(
                server,
                "bedrock_port",
                0
            ) or 0,
            "memory": memory,

            "memory_used_bytes": (
                memory["used_bytes"]
            ),

            "memory_max_bytes": (
                memory["max_bytes"]
            ),

            "memory_used_gb": (
                memory["used_gb"]
            ),

            "memory_max_gb": (
                memory["max_gb"]
            ),

            "memory_used_percent": (
                memory["used_percent"]
            ),

            "uptime_seconds": (
                uptime["uptime_seconds"]
            ),

            "uptime": uptime["uptime"],

            "started_at": uptime["started_at"],

            "port_changes": (
                port_changes or []
            ),
        }

    # ---------------------------------------------------------
    # Status
    # ---------------------------------------------------------

    def status(self, name):
        server = self.get_server(name)

        runtime = self.runtime.load(name)

        running = self.runtime.is_running(name)

        if running:
            pid = runtime.get("pid")

            if server.state != "RUNNING":
                server.state = "RUNNING"
                self.servers.save_server(server)

            return self._status_data(
                server=server,
                state="RUNNING",
                pid=pid,
                runtime=runtime,
            )

        if runtime is not None:
            self.runtime.remove(name)

        if server.state in {
            "RUNNING",
            "STARTING",
            "STOPPING",
        }:
            server.state = "CRASHED"

            self.servers.save_server(server)

        return self._status_data(
            server=server,
            state=server.state,
            pid=None,
            runtime=None,
        )

    # ---------------------------------------------------------
    # Minecraft management
    # ---------------------------------------------------------

    def _management_client(self, name):
        server = self.get_server(name)
        adapter = get_adapter(server)
        return adapter.management_client()

    def management_status(self, name):
        client = self._management_client(name)

        try:
            return client.status()
        finally:
            client.close()

    def management_players(self, name):
        client = self._management_client(name)

        try:
            return client.players()
        finally:
            client.close()

    def management_discover(self, name):
        client = self._management_client(name)

        try:
            return client.discover()
        finally:
            client.close()

    def management_save(self, name, flush=True):
        client = self._management_client(name)

        try:
            return client.save(flush=flush)
        finally:
            client.close()

    def management_stop(self, name):
        client = self._management_client(name)

        try:
            return client.stop()
        finally:
            client.close()

    # ---------------------------------------------------------
    # Start validation
    # ---------------------------------------------------------

    def _validate_start(self, server, adapter):
        if not server.enabled:
            raise RuntimeError(
                f"Server '{server.name}' is disabled."
            )

        if not server.directory:
            raise RuntimeError(
                f"Server '{server.name}' has no "
                "server directory configured."
            )

        if server.port < 1 or server.port > 65535:
            raise RuntimeError(
                f"Server '{server.name}' has an invalid "
                f"port: {server.port}"
            )

        if server.management_port:
            if (
                server.management_port < 1
                or server.management_port > 65535
            ):
                raise RuntimeError(
                    f"Server '{server.name}' has an invalid "
                    "management port."
                )

            if server.management_port == server.port:
                raise RuntimeError(
                    f"Server '{server.name}' uses the same "
                    "port for its game and management "
                    "interfaces."
                )

        if not adapter.can_start():
            if server.server_type == "minecraft":
                if not server.version:
                    raise RuntimeError(
                        f"Minecraft server '{server.name}' "
                        "does not have a Minecraft version "
                        "configured."
                    )

                raise RuntimeError(
                    f"Minecraft server '{server.name}' "
                    f"cannot start. Make sure Minecraft "
                    f"{server.version} is installed and "
                    "the required Java runtime is available."
                )

            # Let the adapter explain exactly what is missing
            # (for example "server files are not installed yet").
            try:
                adapter.validate()
            except Exception as error:
                raise RuntimeError(str(error)) from error

            raise RuntimeError(
                f"Server '{server.name}' cannot currently start."
            )

    # ---------------------------------------------------------
    # Start
    # ---------------------------------------------------------

    def start(self, name):
        server = self.get_server(name)

        current = self.status(name)

        if current["state"] == "RUNNING":
            raise RuntimeError(
                f"Server '{name}' is already running."
            )

        if current["state"] in {
            "STARTING",
            "STOPPING",
        }:
            raise RuntimeError(
                f"Server '{name}' is currently "
                f"in state {current['state']}."
            )

        adapter = get_adapter(server)

        self._validate_start(
            server,
            adapter
        )

        # -----------------------------------------------------
        # Portable ports
        #
        # This is deliberately performed while stopped.
        # A saved port that has been taken by another process
        # is automatically replaced with a free port.
        # -----------------------------------------------------

        port_result = self.ports.ensure_ports(server)

        server = port_result["server"]

        port_changes = port_result["changes"]

        # Recreate the adapter so it sees the updated server.
        adapter = get_adapter(server)

        self._validate_start(
            server,
            adapter
        )

        adapter.prepare()

        launch = adapter.get_launch_configuration()

        existing_process = self.processes.get(name)

        if existing_process:
            if existing_process.running:
                raise RuntimeError(
                    f"Server '{name}' is already running."
                )

            self.processes.remove(name)

        self.runtime.remove(name)

        # A fresh console for every start: the previous run's log
        # is archived (not deleted) under logs/hoststick/.
        self._archive_log(launch.log_file)

        server.state = "STARTING"

        self.servers.save_server(server)

        process = None

        try:
            process = self.processes.create(
                name=name,
                command=launch.command,
                working_directory=(
                    launch.working_directory
                ),
                log_file=launch.log_file,
                env=getattr(launch, "env", None),
            )

            pid = process.start()

            self.runtime.save(
                name=name,
                pid=pid,
                command=launch.command,
            )

            time.sleep(0.25)

            if not process.running:
                return_code = process.return_code

                raise RuntimeError(
                    "Server process exited immediately"
                    + (
                        f" with exit code {return_code}."
                        if return_code is not None
                        else "."
                    )
                )

            server.state = "RUNNING"

            self.servers.save_server(server)

            for hook in list(self.post_start_hooks):
                try:
                    hook(name, process, launch.log_file)
                except Exception:
                    pass

            result = self.status(name)

            result["port_changes"] = port_changes

            return result

        except Exception:
            self.runtime.remove(name)

            if process:
                try:
                    if process.running:
                        process.kill()
                except Exception:
                    pass

                try:
                    process.close()
                except Exception:
                    pass

                try:
                    self.processes.remove(name)
                except Exception:
                    pass

            server.state = "CRASHED"

            self.servers.save_server(server)

            raise

    # ---------------------------------------------------------
    # Stop
    # ---------------------------------------------------------

    def stop(self, name, timeout=30):
        server = self.get_server(name)

        current = self.status(name)

        if current["state"] == "STOPPED":
            return current

        if current["state"] == "CRASHED":
            server.state = "STOPPED"

            self.servers.save_server(server)

            self.runtime.remove(name)

            process = self.processes.get(name)

            if process:
                try:
                    process.close()
                except Exception:
                    pass

                try:
                    self.processes.remove(name)
                except Exception:
                    pass

            return self.status(name)

        process = self.processes.get(name)

        adapter = get_adapter(server)

        server.state = "STOPPING"

        self.servers.save_server(server)

        try:
            graceful = False

            if process and process.running:
                graceful = adapter.before_stop(process)

                if graceful:
                    deadline = (
                        time.time() +
                        timeout
                    )

                    while (
                        process.running
                        and time.time() < deadline
                    ):
                        time.sleep(0.25)

                if process.running:
                    process.terminate(timeout=10)

            else:
                self.runtime.stop_process(
                    name,
                    timeout=10
                )

            if process:
                if process.running:
                    process.kill()

                process.close()

                self.processes.remove(name)

            self.runtime.remove(name)

            server.state = "STOPPED"

            self.servers.save_server(server)

            adapter.after_stop()

            return self.status(name)

        except Exception:
            server.state = "CRASHED"

            self.servers.save_server(server)

            raise

    # ---------------------------------------------------------
    # Restart
    # ---------------------------------------------------------

    def restart(self, name):
        current = self.status(name)

        if current["state"] == "RUNNING":
            self.stop(name)

        elif current["state"] == "CRASHED":
            server = self.get_server(name)

            server.state = "STOPPED"

            self.servers.save_server(server)

            self.runtime.remove(name)

        return self.start(name)

    # ---------------------------------------------------------
    # Delete
    # ---------------------------------------------------------

    def delete(self, name, delete_files=True):
        current = self.status(name)

        if current["state"] in {
            "RUNNING",
            "STARTING",
            "STOPPING",
        }:
            raise RuntimeError(
                f"Server '{name}' must be stopped "
                "before it can be deleted."
            )

        process = self.processes.get(name)

        if process:
            try:
                process.close()
            except Exception:
                pass

            try:
                self.processes.remove(name)
            except Exception:
                pass

        self.runtime.remove(name)

        self.servers.delete_server(
            name,
            delete_files=delete_files,
        )

        return {
            "success": True,
            "name": name,
            "deleted": True,
        }

    def rename(self, name, new_name):
        """Rename a stopped server: move its folder and update its config."""
        process = self.processes.get(name)

        if process and getattr(process, "running", False):
            raise RuntimeError(
                f"Server '{name}' must be stopped before it can be renamed."
            )

        renamed = self.servers.rename_server(name, new_name)

        return {
            "success": True,
            "name": renamed["name"],
            "renamed_from": name,
        }

    # ---------------------------------------------------------
    # Lists
    # ---------------------------------------------------------

    def list_servers(self):
        results = []

        for server in self.servers.list_servers():
            try:
                results.append(
                    self.status(server.name)
                )
            except Exception as error:
                results.append({
                    "name": server.name,
                    "state": "CRASHED",
                    "pid": None,
                    "port": server.port,
                    "management_port": (
                        server.management_port
                    ),
                    "type": server.server_type,
                    "version": server.version,
                    "software": server.software,
                    "loader": server.loader,
                    "memory_min": server.memory_min,
                    "memory_max": server.memory_max,
                    "enabled": server.enabled,
                    "directory": server.directory,
                    "secure_access": getattr(
                        server,
                        "secure_access",
                        False
                    ),
                    "relay_enabled": getattr(
                        server,
                        "relay_enabled",
                        True
                    ),
                    "error": str(error),
                    "port_changes": [],
                })

        for item in results:
            try:
                directory = self.servers.server_directory(item.get("name"))
                item["has_icon"] = (directory / "server-icon.png").is_file()
            except Exception:
                item["has_icon"] = False

        return results

    def stop_all(self):
        results = []

        for server in self.servers.list_servers():
            try:
                results.append(
                    self.stop(server.name)
                )
            except Exception as error:
                results.append({
                    "name": server.name,
                    "state": "CRASHED",
                    "error": str(error),
                })

        return results

    # ---------------------------------------------------------
    # Console log housekeeping
    # ---------------------------------------------------------

    ARCHIVED_LOGS_KEPT = 20

    def _archive_log(self, log_file):
        """Move the previous run's server.log out of the way."""

        if not log_file:
            return

        path = Path(log_file)

        try:
            if not path.exists() or path.stat().st_size == 0:
                return

            archive_dir = path.parent / "logs" / "hoststick"
            archive_dir.mkdir(parents=True, exist_ok=True)

            stamp = time.strftime(
                "%Y%m%d-%H%M%S",
                time.localtime(path.stat().st_mtime),
            )

            target = archive_dir / f"server-{stamp}.log"
            counter = 1

            while target.exists():
                counter += 1
                target = archive_dir / f"server-{stamp}-{counter}.log"

            path.replace(target)

            old = sorted(archive_dir.glob("server-*.log"))

            for stale in old[:-self.ARCHIVED_LOGS_KEPT]:
                try:
                    stale.unlink()
                except OSError:
                    pass

        except OSError:
            try:
                path.write_text("", encoding="utf-8")
            except OSError:
                pass

    # ---------------------------------------------------------
    # Whole-HostStick shutdown
    # ---------------------------------------------------------

    def running_server_names(self):
        names = []

        for server in self.servers.list_servers():
            try:
                if self.status(server.name)["state"] in {
                    "RUNNING",
                    "STARTING",
                    "STOPPING",
                }:
                    names.append(server.name)
            except Exception:
                continue

        return names

    def shutdown_all(self):
        """Stop every running server at the same time (each saves its world)."""

        names = self.running_server_names()
        results = {}

        def worker(server_name):
            try:
                results[server_name] = self.stop(server_name)
            except Exception as error:
                results[server_name] = {
                    "name": server_name,
                    "state": "CRASHED",
                    "error": str(error),
                }

        threads = [
            threading.Thread(target=worker, args=(name,), daemon=True)
            for name in names
        ]

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join()

        return results

    def start_enabled(self):
        """Start every enabled server that is not already running."""

        results = {}

        for server in self.servers.list_servers():

            if not server.enabled:
                continue

            try:
                if self.status(server.name)["state"] == "RUNNING":
                    continue

                results[server.name] = self.start(server.name)

            except Exception as error:
                results[server.name] = {
                    "name": server.name,
                    "state": "CRASHED",
                    "error": str(error),
                }

        return results
