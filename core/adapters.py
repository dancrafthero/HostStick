#!/usr/bin/env python3

import os
import re
import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

try:
    from .compat import java_platform
    from .minecraft import MinecraftManager
    from .paper import PaperManager
    from .fabric import FabricManager
    from .software import SoftwareCatalog
    from .management import (
        MinecraftManagementError,
        management_client_for_server,
    )
except ImportError:
    from compat import java_platform
    from minecraft import MinecraftManager
    from paper import PaperManager
    from fabric import FabricManager
    from software import SoftwareCatalog
    from management import (
        MinecraftManagementError,
        management_client_for_server,
    )


@dataclass
class LaunchConfiguration:

    command: list
    working_directory: str
    log_file: str
    env: dict = field(default_factory=dict)


_placeholder = re.compile(r"\{([A-Za-z0-9_.]+)\}")

_FALSEY = (None, "", False, "false", "False", "0", 0)


def system_java_major(java_path):
    """Major version of a java executable, or None if it can't be read."""
    try:
        proc = subprocess.run(
            [str(java_path), "-version"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except Exception:
        return None

    text = (proc.stderr or "") + (proc.stdout or "")
    match = re.search(r'version "(\d+)(?:\.(\d+))?', text)
    if not match:
        return None

    major = int(match.group(1))
    # Java 8 and earlier report "1.8.0_..." — the real major is the second part.
    if major == 1 and match.group(2):
        return int(match.group(2))
    return major


def _included(value):
    """True when a conditional argument should be added."""
    return value not in _FALSEY


def _format_value(value, is_bool):
    if is_bool:
        return "1" if _included(value) else "0"
    if isinstance(value, bool):
        return "1" if value else "0"
    return "" if value is None else str(value)


def game_launch_values(server, entry, secure=False):
    """Build the placeholder context for a downloaded game's command."""
    values = dict(entry.get("defaults") or {})

    for key, value in (server.extra or {}).items():
        if isinstance(value, (str, int, float, bool)):
            values[key] = value

    values.update(server.extra.get("settings") or {})

    settings = entry.get("settings") or []
    bool_keys = {
        s.get("key") for s in settings if s.get("type") == "bool"
    }

    # Secure servers bind to localhost only; otherwise they bind the LAN.
    values["port"] = int(server.port)
    values["dir"] = str(server.directory)
    values["bind_ip"] = "127.0.0.1" if secure else "0.0.0.0"

    return values, bool_keys


def _substitute(text, values, bool_keys):
    def repl(match):
        key = match.group(1)
        if key in values:
            return _format_value(values[key], key in bool_keys)
        return ""

    return _placeholder.sub(repl, text)


def build_downloaded_command(server, entry, secure=False):
    """Turn a registry entry's launch spec into a real command list."""
    values, bool_keys = game_launch_values(server, entry, secure)

    directory = Path(server.directory)
    executable = str(entry.get("launch_exec") or "start.sh")

    specs = entry.get("launch_args")
    if specs is None:
        specs = ["-port", "{port}"]

    command = [str(directory / executable)]

    for spec in specs:
        if isinstance(spec, dict):
            if not _included(values.get(spec.get("when"))):
                continue
            spec = spec.get("template", "")
        command.append(_substitute(str(spec), values, bool_keys))

    env = {
        str(key): _substitute(str(value), values, bool_keys)
        for key, value in (entry.get("launch_env") or {}).items()
    }

    return command, env


class ServerAdapter:

    server_type = "generic"

    def __init__(
        self,
        server
    ):

        self.server = server

    def validate(self):

        return True

    def prepare(self):

        directory = Path(
            self.server.directory
        )

        directory.mkdir(
            parents=True,
            exist_ok=True
        )

    def get_launch_configuration(self):

        raise NotImplementedError(
            "This server adapter does not provide "
            "a launch command."
        )

    def can_start(self):

        return True

    def before_stop(
        self,
        process=None
    ):

        return False

    def after_stop(self):

        pass

    def management_available(self):

        return False

    def management_client(self):

        raise RuntimeError(
            "This server adapter does not provide "
            "Minecraft management."
        )


class GenericAdapter(ServerAdapter):

    server_type = "generic"

    def __init__(
        self,
        server,
        command
    ):

        super().__init__(
            server
        )

        self.command = command

    def get_launch_configuration(self):

        directory = Path(
            self.server.directory
        )

        log_file = (
            directory /
            "server.log"
        )

        return LaunchConfiguration(
            command=self.command,
            working_directory=str(
                directory
            ),
            log_file=str(
                log_file
            )
        )


class TestAdapter(GenericAdapter):

    server_type = "test"

    def __init__(
        self,
        server
    ):

        super().__init__(
            server,
            [
                "python3",
                "-u",
                "-c",
                (
                    "import time; "
                    "print('HostStick test server started', "
                    "flush=True); "
                    "time.sleep(300)"
                )
            ]
        )


class MinecraftAdapter(ServerAdapter):

    server_type = "minecraft"

    def __init__(
        self,
        server
    ):

        super().__init__(
            server
        )

        self.minecraft = (
            MinecraftManager()
        )
        self.paper = PaperManager()
        self.fabric = FabricManager()
        self.software = SoftwareCatalog()

    def _minecraft_version(self):

        version = (
            self.server.version
        )

        if not version:

            raise RuntimeError(
                f"Minecraft server "
                f"'{self.server.name}' "
                "does not have a Minecraft "
                "version configured."
            )

        return version

    def _java_path(self):
        """Use the shipped runtime when present, otherwise system Java."""
        version = self._minecraft_version()
        try:
            return self.minecraft.java_for_version(
                version, java_platform()
            )
        except FileNotFoundError:
            found = shutil.which("java")
            if not found:
                raise
            # A system Java that is too old would otherwise fail later with a
            # cryptic UnsupportedClassVersionError at launch, so reject it up
            # front and say exactly what to install.
            required = self.minecraft.required_java(version)
            major = system_java_major(found)
            if major is not None and major < required:
                if java_platform().startswith("windows"):
                    hint = "'tools\\fetch-java.ps1'"
                else:
                    hint = "'tools/fetch-java.sh'"
                raise RuntimeError(
                    f"Minecraft {version} needs Java {required}, but the Java "
                    f"on this computer is Java {major}, and no bundled Java "
                    f"{required} or newer was found. Add Java {required} with "
                    f"{hint} (or install Java {required} on this computer), "
                    f"then start the server again."
                )
            return Path(found)

    def validate(self):

        software = str(
            getattr(self.server, "software", "vanilla") or "vanilla"
        ).strip().lower()
        if software not in self.software.supported():
            raise RuntimeError(
                f"Server software '{software}' is not supported yet."
            )

        version = (
            self._minecraft_version()
        )

        if self.software.native(software):

            executable = self.software.executable(software, version)

            if not executable or not Path(executable).is_file():

                raise RuntimeError(
                    f"{software.title()} {version} is not installed for "
                    f"server '{self.server.name}'."
                )

            return True

        if not self.software.is_installed(software, version):
            raise RuntimeError(
                f"{software.title()} for Minecraft {version} is not "
                f"installed for server '{self.server.name}'."
            )

        java = (
            self._java_path()
        )

        if not java.exists():

            raise RuntimeError(
                f"Required Java runtime for "
                f"Minecraft {version} was not found."
            )

        directory = Path(
            self.server.directory
        )

        if software in ("forge", "neoforge"):
            if not (
                (directory / "run.sh").exists()
                or (directory / "run.bat").exists()
            ):
                raise RuntimeError(
                    f"The {software.title()} run script is missing "
                    f"for '{self.server.name}'."
                )
        else:
            jar = (
                directory /
                "server.jar"
            )

            if not jar.exists():

                raise RuntimeError(
                    f"Minecraft server JAR is missing "
                    f"for '{self.server.name}'."
                )

        return True

    def prepare(self):

        self.validate()

        version = (
            self._minecraft_version()
        )

        software = str(
            getattr(self.server, "software", "vanilla") or "vanilla"
        ).strip().lower()

        if self.software.native(software):
            self.software.prepare_native(self.server.name, software, version)
            return

        secure = bool(getattr(self.server, "secure_access", False))

        # Secure access binds the game port to localhost only (reachable by
        # the host and the future relay tunnel agent); otherwise bind the LAN.
        bind_port = int(self.server.port)

        software = str(
            getattr(self.server, "software", "vanilla") or "vanilla"
        ).strip().lower()

        result = (
            self.minecraft.prepare_server(
                name=self.server.name,
                version=version,
                port=bind_port,
                ip=("127.0.0.1" if secure else None),
                memory_min=self.server.memory_min,
                memory_max=self.server.memory_max,
                management_port=(
                    self.server.management_port
                ),
                source_jar=self.software.source_jar(
                    software, version
                ),
                source_dir=self.software.source_dir(
                    software, version
                ),
            )
        )

        if software in ("forge", "neoforge"):
            directory = Path(self.server.directory)
            args_file = directory / "user_jvm_args.txt"
            args_file.write_text(
                f"-Xms{self.server.memory_min}\n"
                f"-Xmx{self.server.memory_max}\n",
                encoding="utf-8",
            )
            run_sh = directory / "run.sh"
            if run_sh.exists():
                try:
                    run_sh.chmod(0o755)
                except OSError:
                    pass

        # Keep Geyser's Bedrock port in step with the server port.
        if software == "fabric-bedrock":
            try:
                self.software.write_geyser_config(
                    Path(self.server.directory),
                    int(getattr(self.server, "bedrock_port", 0)
                        or (int(self.server.port) + 1)),
                )
            except Exception:
                pass

        if not result[
            "eula_accepted"
        ]:

            raise RuntimeError(
                "Minecraft EULA has not been "
                "accepted.\n\n"
                f"Edit:\n"
                f"  {result['eula_file']}\n\n"
                "Change:\n"
                "  eula=false\n"
                "to:\n"
                "  eula=true\n\n"
                "Then start the server again."
            )

    def get_launch_configuration(self):

        software = str(
            getattr(self.server, "software", "vanilla") or "vanilla"
        ).strip().lower()

        directory = Path(
            self.server.directory
        )

        if self.software.native(software):
            meta_path = directory / "hoststick-native.json"
            executable_name = None
            try:
                executable_name = json.loads(
                    meta_path.read_text(encoding="utf-8")
                ).get("executable")
            except (OSError, ValueError):
                executable_name = None

            if not executable_name:
                raise RuntimeError(
                    f"The {software.title()} server binary is missing. "
                    "Reinstall it from the Versions page, then start again."
                )

            return LaunchConfiguration(
                command=[str(directory / executable_name)],
                working_directory=str(directory),
                log_file=str(directory / "server.log"),
            )

        version = (
            self._minecraft_version()
        )

        java = (
            self._java_path()
        )

        directory = Path(
            self.server.directory
        )

        jsr = (
            directory /
            "server.jar"
        )

        log_file = (
            directory /
            "server.log"
        )

        software = str(
            getattr(self.server, "software", "vanilla") or "vanilla"
        ).strip().lower()

        if software in ("forge", "neoforge"):
            runner = None
            if (
                java_platform().startswith("windows")
                and (directory / "run.bat").is_file()
            ):
                runner = ["cmd", "/c", str(directory / "run.bat"), "nogui"]
            elif (directory / "run.sh").is_file():
                runner = [str(directory / "run.sh"), "nogui"]

            if runner is not None:
                command = runner
            else:
                # Legacy Forge (roughly MC < 1.17) ships no run script —
                # launch the generated forge-<mc>-<loader>.jar directly.
                jar = None
                for candidate in sorted(directory.glob("forge-*.jar")):
                    if "installer" not in candidate.name:
                        jar = candidate
                        break
                if jar is None:
                    raise RuntimeError(
                        "No Forge server jar or run script was found."
                    )
                command = [
                    str(java),
                    f"-Xms{self.server.memory_min}",
                    f"-Xmx{self.server.memory_max}",
                    "-jar",
                    str(jar),
                    "nogui",
                ]
            env = {
                "PATH": str(Path(java).parent)
                + os.pathsep
                + os.environ.get("PATH", "")
            }
        else:
            command = [
                str(java),
                f"-Xms{self.server.memory_min}",
                f"-Xmx{self.server.memory_max}",
                "-jar",
                str(jsr),
                "nogui",
            ]
            env = {}

        return LaunchConfiguration(
            command=command,
            working_directory=str(
                directory
            ),
            log_file=str(
                log_file
            ),
            env=env,
        )

    def can_start(self):

        self.validate()

        return True

    def management_client(self):

        return management_client_for_server(
            self.server
        )

    def management_available(self):

        try:

            client = self.management_client()

            try:

                client.connect()

                return True

            finally:

                client.close()

        except (
            MinecraftManagementError,
            OSError,
            TimeoutError
        ):

            return False

    def before_stop(
        self,
        process=None
    ):

        if self.management_available():

            try:

                client = self.management_client()

                try:

                    client.stop()

                finally:

                    client.close()

                return True

            except (
                MinecraftManagementError,
                OSError,
                TimeoutError
            ):

                pass

        if process is None:

            return False

        if not process.running:

            return True

        try:

            process.send(
                "stop"
            )

            return True

        except RuntimeError:

            return False


class CustomAdapter(GenericAdapter):
    """The Custom type: run any command/script the operator supplies."""

    server_type = "custom"

    def __init__(
        self,
        server
    ):
        raw = server.extra.get("command") or []

        if isinstance(raw, str):
            raw = [part for part in raw.split(" ") if part]

        super().__init__(
            server,
            list(raw)
        )

    def validate(self):
        return bool(self.command)

    def get_launch_configuration(self):
        if not self.command:
            raise ValueError(
                "Set a launch command under Configuration "
                "before starting this server."
            )

        command = [
            str(part).replace("{port}", str(self.server.port))
            for part in self.command
        ]

        directory = Path(
            self.server.directory
        )

        working = str(
            self.server.extra.get("working_directory")
            or directory
        )

        return LaunchConfiguration(
            command=command,
            working_directory=working,
            log_file=str(directory / "server.log")
        )


class DownloadedAdapter(ServerAdapter):
    """
    Server types whose files are installed into the server directory
    (SteamCMD games and direct downloads). The launch executable comes from
    the game registry; launch arguments come from the server config.
    """

    server_type = "downloaded"

    def _entry(self):
        try:
            from .games import get_game
        except ImportError:
            from games import get_game

        return get_game(self.server.server_type) or {}

    def executable_path(self):
        entry = self._entry()
        executable = str(entry.get("launch_exec") or "start.sh")
        return Path(self.server.directory) / executable

    def prepare(self):
        super().prepare()
        self.validate()

    def validate(self):
        executable = self.executable_path()
        if not executable.exists():
            raise RuntimeError(
                f"Server files for '{self.server.name}' are not installed "
                "yet. Install them from the Overview tab first."
            )
        return True

    def can_start(self):
        return self.executable_path().exists()

    def get_launch_configuration(self):
        entry = self._entry()
        secure = bool(getattr(self.server, "secure_access", False))

        directory = Path(self.server.directory)

        command, env = build_downloaded_command(
            self.server, entry, secure=secure
        )

        # A user-supplied override still wins if present.
        override = self.server.extra.get("launch_args")
        if override:
            command = [command[0]] + [str(a) for a in override]

        return LaunchConfiguration(
            command=command,
            working_directory=str(directory),
            log_file=str(directory / "server.log"),
            env=env,
        )


def get_adapter(
    server
):

    from .games import get_game

    server_type = str(server.server_type or "")
    entry = get_game(server_type) or {}

    if server_type == "test":

        return TestAdapter(
            server
        )

    if server_type == "minecraft":

        return MinecraftAdapter(
            server
        )

    launch = entry.get("launch")

    if launch == "custom" or server_type == "custom":

        return CustomAdapter(
            server
        )

    if launch in ("steamcmd", "direct"):

        return DownloadedAdapter(
            server
        )

    raise ValueError(
        f"No adapter is installed for "
        f"server type "
        f"'{server.server_type}'."
    )
