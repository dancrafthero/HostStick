#!/usr/bin/env python3

import json
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

try:
    from .network import (
        find_available_port,
        find_management_port,
        port_available,
        get_reserved_server_ports,
    )
except ImportError:
    from network import (
        find_available_port,
        find_management_port,
        port_available,
        get_reserved_server_ports,
    )


ROOT = Path(__file__).resolve().parent.parent
SERVERS_DIR = ROOT / "servers"

SERVER_NAME_PATTERN = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"
)

# Software that also serves Minecraft: Bedrock clients (via NetherNet). Such a
# server reserves a second port (the game port + 1) for Bedrock, which binds
# both TCP and UDP.
BEDROCK_SOFTWARE = {"pumpkin", "fabric-bedrock"}

MEMORY_MIN_MB = 128
MEMORY_MAX_MB = 1024 * 1024  # 1 TB - purely a sanity limit


# ---------------------------------------------------------------------------
# Memory helpers
#
# Memory is stored the way the JVM wants it ("4096M"). Older servers may
# still hold "4G" style values - both forms are understood everywhere.
# ---------------------------------------------------------------------------

_MEMORY_PATTERN = re.compile(
    r"^\s*(\d+(?:\.\d+)?)\s*(k|kb|m|mb|g|gb|t|tb)?\s*$",
    re.IGNORECASE,
)

_MEMORY_FACTORS_MB = {
    None: 1,          # a bare number is megabytes
    "k": 1 / 1024,
    "kb": 1 / 1024,
    "m": 1,
    "mb": 1,
    "g": 1024,
    "gb": 1024,
    "t": 1024 * 1024,
    "tb": 1024 * 1024,
}


def parse_memory_mb(value):
    """Parse '4G', '4096', '4096MB' or 4096 into whole megabytes."""

    if isinstance(value, bool) or value is None:
        raise ValueError("Memory amount is required.")

    if isinstance(value, (int, float)):
        text = str(value)
    else:
        text = str(value)

    match = _MEMORY_PATTERN.match(text)

    if not match:
        raise ValueError(
            f"'{text.strip()}' is not a valid memory amount. "
            "Use a number of megabytes, for example 4096."
        )

    unit = match.group(2)
    unit = unit.lower() if unit else None

    return int(round(float(match.group(1)) * _MEMORY_FACTORS_MB[unit]))


def normalize_memory(value, label="Memory"):
    """Validate a memory amount and return it as '<n>M'."""

    try:
        megabytes = parse_memory_mb(value)
    except ValueError as error:
        raise ValueError(f"{label}: {error}") from error

    if megabytes < MEMORY_MIN_MB:
        raise ValueError(
            f"{label} must be at least {MEMORY_MIN_MB} MB."
        )

    if megabytes > MEMORY_MAX_MB:
        raise ValueError(f"{label} is unreasonably large.")

    return f"{megabytes}M"


def normalize_memory_pair(memory_min, memory_max):
    minimum = normalize_memory(memory_min, "Minimum memory")
    maximum = normalize_memory(memory_max, "Maximum memory")

    if parse_memory_mb(minimum) > parse_memory_mb(maximum):
        raise ValueError(
            "Minimum memory cannot be larger than maximum memory."
        )

    return minimum, maximum


@dataclass
class Server:
    name: str
    server_type: str
    port: int
    memory_min: str
    memory_max: str
    enabled: bool
    state: str
    directory: str
    version: str = ""
    software: str = "vanilla"
    loader: str = ""
    management_port: int = 0
    # Take part in the scheduled "restart all" job.
    include_in_restart: bool = False
    # Local accessibility. False = the game port also binds the LAN
    # ("Local (LAN)" switch on); True = localhost only, so just this computer
    # and the relay tunnel reach it ("Local (LAN)" switch off).
    secure_access: bool = False
    # Publish this server's port through the relay tunnel ("Relay" switch).
    # New servers default to OFF (LAN on); servers that predate this field keep
    # whatever they had (load_server's default is True - see below).
    relay_enabled: bool = False
    # Bedrock/NetherNet port (native Bedrock-capable software only; 0 = none).
    # Binds both TCP and UDP. Always game port + 1 when possible.
    bedrock_port: int = 0
    # Minecraft game rules managed by HostStick: {logical_key: value}.
    # They are re-applied every time the server starts.
    gamerules: dict = field(default_factory=dict)
    # Unknown keys found in server.json are preserved untouched.
    extra: dict = field(default_factory=dict)


KNOWN_KEYS = {
    "name",
    "server_type",
    "type",
    "port",
    "memory_min",
    "memory_max",
    "enabled",
    "state",
    "directory",
    "version",
    "software",
    "loader",
    "management_port",
    "include_in_restart",
    "secure_access",
    "relay_enabled",
    "bedrock_port",
    "gamerules",
}


class ServerManager:

    def __init__(self):
        SERVERS_DIR.mkdir(parents=True, exist_ok=True)

    def _validate_name(self, name):

        if not isinstance(name, str):
            raise ValueError("Server name must be text.")

        if not SERVER_NAME_PATTERN.fullmatch(name):
            raise ValueError(
                "Invalid server name. Use only "
                "letters, numbers, '.', '_' and '-'. "
                "The name must start with a letter or number "
                "and be 1-64 characters long."
            )

    def server_directory(self, name):
        self._validate_name(name)
        return SERVERS_DIR / name

    def config_file(self, name):
        return self.server_directory(name) / "server.json"

    def exists(self, name):
        return self.config_file(name).exists()

    def _write_config(self, server):

        directory = Path(server.directory)
        directory.mkdir(parents=True, exist_ok=True)

        config = dict(server.extra or {})

        config.update({
            "name": server.name,
            "server_type": server.server_type,
            "port": server.port,
            "memory_min": server.memory_min,
            "memory_max": server.memory_max,
            "enabled": server.enabled,
            "state": server.state,
            "directory": str(directory),
            "version": server.version,
            "software": server.software,
            "loader": server.loader,
            "management_port": server.management_port,
            "include_in_restart": bool(server.include_in_restart),
            "secure_access": bool(
                getattr(server, "secure_access", False)
            ),
            "relay_enabled": bool(
                getattr(server, "relay_enabled", False)
            ),
            "bedrock_port": int(
                getattr(server, "bedrock_port", 0) or 0
            ),
            "gamerules": dict(server.gamerules or {}),
        })

        config_file = directory / "server.json"
        temporary_file = directory / "server.json.tmp"

        with temporary_file.open("w", encoding="utf-8") as file:
            json.dump(config, file, indent=4)
            file.write("\n")
            file.flush()
            try:
                os.fsync(file.fileno())
            except OSError:
                pass

        # Keep the previous good config as a fallback, so an abrupt kill or a
        # drive pulled mid-write can never leave the server unreadable.
        if config_file.exists():
            try:
                shutil.copy2(config_file, directory / "server.json.bak")
            except OSError:
                pass

        temporary_file.replace(config_file)

    def create_server(
        self,
        name,
        server_type="minecraft",
        version="",
        software="vanilla",
        loader="",
        port=None,
        management_port=None,
        memory_min="1G",
        memory_max="4G",
        enabled=True,
        include_in_restart=False,
        gamerules=None,
    ):

        self._validate_name(name)

        if self.exists(name):
            raise ValueError(f"Server already exists: {name}")

        if not server_type:
            raise ValueError("Server type is required.")

        memory_min, memory_max = normalize_memory_pair(
            memory_min,
            memory_max,
        )

        if port is None:
            port = find_available_port()
        else:
            port = int(port)

            if port < 1 or port > 65535:
                raise ValueError(f"Invalid server port: {port}")

        if management_port is None:
            management_port = find_management_port()
        else:
            management_port = int(management_port)

            if management_port < 1 or management_port > 65535:
                raise ValueError(
                    f"Invalid management port: {management_port}"
                )

        if port == management_port:
            management_port = find_management_port(
                exclude_ports={port}
            )

        # Bedrock-capable software (Pumpkin) also needs a second port for its
        # NetherNet listener, which binds TCP and UDP. Prefer game port + 1.
        bedrock_port = 0

        if str(software or "").lower() in BEDROCK_SOFTWARE:
            candidate = int(port) + 1

            excluded = {int(port), int(management_port)}

            if (
                candidate > 65535
                or candidate in get_reserved_server_ports()
                or not port_available(candidate)
            ):
                candidate = find_available_port(exclude_ports=excluded)

            bedrock_port = candidate

        directory = self.server_directory(name)

        server = Server(
            name=name,
            server_type=server_type,
            port=port,
            memory_min=memory_min,
            memory_max=memory_max,
            enabled=bool(enabled),
            state="STOPPED",
            directory=str(directory),
            version=str(version or ""),
            software=str(software or "vanilla").lower(),
            loader=str(loader or "").lower(),
            management_port=management_port,
            include_in_restart=bool(include_in_restart),
            bedrock_port=bedrock_port,
            gamerules=dict(gamerules or {}),
        )

        self._write_config(server)

        return server

    def load_server(self, name):

        self._validate_name(name)

        config_file = self.config_file(name)

        if not config_file.exists():
            raise FileNotFoundError(f"Server not found: {name}")

        data = None
        for candidate in (config_file, config_file.with_name("server.json.bak")):
            try:
                with candidate.open("r", encoding="utf-8") as file:
                    loaded = json.load(file)
            except (OSError, ValueError):
                continue
            if isinstance(loaded, dict) and loaded:
                data = loaded
                break

        if data is None:
            raise ValueError(
                f"Invalid server configuration: {config_file}"
            )

        changed = False

        server_name = data.get("name", name)

        server_type = data.get(
            "server_type",
            data.get("type", "minecraft"),
        )

        port = data.get("port")

        if port is None:
            port = find_available_port()
            changed = True

        port = int(port)

        memory_min = str(data.get("memory_min", "1G"))
        memory_max = str(data.get("memory_max", "4G"))

        enabled = data.get("enabled", True)
        state = data.get("state", "STOPPED")

        # The drive letter / mount point changes between computers, so the
        # directory is always derived from where this HostStick lives now.
        directory = str(self.server_directory(name))

        if data.get("directory") != directory:
            changed = True

        version = str(data.get("version", "") or "")
        software = str(data.get("software", "vanilla") or "vanilla").lower()
        loader = str(data.get("loader", "") or "").lower()
        management_port = data.get("management_port")

        if management_port is None:
            management_port = find_management_port(
                exclude_ports={port}
            )
            changed = True

        management_port = int(management_port)

        if management_port == port:
            management_port = find_management_port(
                exclude_ports={port}
            )
            changed = True

        gamerules = data.get("gamerules")

        if not isinstance(gamerules, dict):
            gamerules = {}

        server = Server(
            name=server_name,
            server_type=server_type,
            port=port,
            memory_min=memory_min,
            memory_max=memory_max,
            enabled=bool(enabled),
            state=state,
            directory=directory,
            version=version,
            software=software,
            loader=loader,
            management_port=management_port,
            include_in_restart=bool(data.get("include_in_restart", False)),
            secure_access=bool(data.get("secure_access", False)),
            # Servers that predate this field stay as they were (published).
            relay_enabled=bool(data.get("relay_enabled", True)),
            bedrock_port=int(data.get("bedrock_port", 0) or 0),
            gamerules=gamerules,
            extra={
                key: value
                for key, value in data.items()
                if key not in KNOWN_KEYS
            },
        )

        if changed:
            self._write_config(server)

        return server

    def save_server(self, server):

        self._validate_name(server.name)

        if not server.management_port:
            server.management_port = find_management_port(
                exclude_ports={server.port}
            )

        if server.port == server.management_port:
            server.management_port = find_management_port(
                exclude_ports={server.port}
            )

        self._write_config(server)

        return server

    def update_server(self, name, **changes):

        server = self.load_server(name)

        allowed = {
            "server_type",
            "version",
            "software",
            "loader",
            "port",
            "management_port",
            "memory_min",
            "memory_max",
            "enabled",
            "state",
            "directory",
            "include_in_restart",
            "gamerules",
        }

        unknown = set(changes) - allowed

        if unknown:
            raise ValueError(
                "Unknown server fields: " + ", ".join(sorted(unknown))
            )

        for key, value in changes.items():

            if key in {"port", "management_port"}:
                value = int(value)

            elif key in {"enabled", "include_in_restart"}:
                value = bool(value)

            elif key == "gamerules":
                value = dict(value or {})

            elif key in {
                "memory_min",
                "memory_max",
                "version",
                "server_type",
                "software",
                "loader",
                "state",
                "directory",
            }:
                value = str(value)

            setattr(server, key, value)

        if "memory_min" in changes or "memory_max" in changes:
            server.memory_min, server.memory_max = (
                normalize_memory_pair(
                    server.memory_min,
                    server.memory_max,
                )
            )

        if server.port == server.management_port:
            raise ValueError(
                "Game port and management port cannot be the same."
            )

        self.save_server(server)

        return server

    def list_servers(self):

        results = []

        for directory in sorted(SERVERS_DIR.iterdir()):

            if not directory.is_dir():
                continue

            if not (directory / "server.json").exists():
                continue

            try:
                results.append(self.load_server(directory.name))
            except Exception:
                continue

        return results

    def delete_server(self, name, delete_files=True):

        server = self.load_server(name)

        if server.state in {"RUNNING", "STARTING", "STOPPING"}:
            raise RuntimeError(
                f"Server '{name}' must be stopped "
                "before it can be deleted."
            )

        directory = self.server_directory(name).resolve()
        root = SERVERS_DIR.resolve()

        try:
            directory.relative_to(root)
        except ValueError as error:
            raise RuntimeError(
                "Refusing to delete a directory "
                "outside the HostStick server directory."
            ) from error

        if delete_files:
            if directory.exists():
                shutil.rmtree(directory)
        else:
            config_file = directory / "server.json"

            if config_file.exists():
                config_file.unlink()

        return True

    def rename_server(self, name, new_name):

        server = self.load_server(name)

        if server.state in {"RUNNING", "STARTING", "STOPPING"}:
            raise RuntimeError(
                f"Server '{name}' must be stopped before it can be renamed."
            )

        new_name = str(new_name or "").strip()

        self._validate_name(new_name)

        if new_name == name:
            return self.get_server_dict(name)

        if self.exists(new_name):
            raise FileExistsError(f"Server already exists: {new_name}")

        old_directory = self.server_directory(name).resolve()
        new_directory = self.server_directory(new_name)

        root = SERVERS_DIR.resolve()

        try:
            old_directory.relative_to(root)
            new_directory.resolve().relative_to(root)
        except ValueError as error:
            raise RuntimeError(
                "Refusing to rename a directory outside the HostStick "
                "server directory."
            ) from error

        if new_directory.exists():
            raise FileExistsError(
                f"Server directory already exists: {new_name}"
            )

        if old_directory.exists():
            old_directory.rename(new_directory)

        server.name = new_name
        server.directory = str(new_directory)

        self.save_server(server)

        return self.get_server_dict(new_name)

    def set_state(self, name, state):

        server = self.load_server(name)
        server.state = state
        self.save_server(server)

        return server

    def get_server_dict(self, name):

        server = self.load_server(name)

        return {
            "name": server.name,
            "server_type": server.server_type,
            "type": server.server_type,
            "port": server.port,
            "memory_min": server.memory_min,
            "memory_max": server.memory_max,
            "enabled": server.enabled,
            "state": server.state,
            "directory": server.directory,
            "version": server.version,
            "management_port": server.management_port,
            "include_in_restart": server.include_in_restart,
        }
