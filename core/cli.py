#!/usr/bin/env python3

import argparse
import json
import sys
from pathlib import Path

from . import launcher
from .controller import ServerController
from .minecraft import MinecraftManager
from .servers import ServerManager
from .system import get_system_info


ROOT = Path(__file__).resolve().parent.parent


def print_server(
    server
):

    print(
        f"{server['name']}"
    )

    print(
        f"  Type:     "
        f"{server.get('type', '-')}"
    )

    print(
        f"  Version:  "
        f"{server.get('version') or '-'}"
    )

    print(
        f"  State:    "
        f"{server['state']}"
    )

    print(
        f"  Port:     "
        f"{server['port']}"
    )

    print(
        f"  PID:      "
        f"{server.get('pid') or '-'}"
    )

    print()


def command_status(
    args
):

    controller = ServerController()

    servers = (
        controller.list_servers()
    )

    print()
    print(
        "HostStick STATUS"
    )
    print("=" * 60)

    launcher.status(banner=False)
    print()

    if not servers:

        print(
            "No servers configured."
        )

        print()

        return 0

    for server in servers:

        print_server(
            server
        )

    return 0


def command_list(
    args
):

    controller = ServerController()

    servers = (
        controller.list_servers()
    )

    if args.json:

        print(
            json.dumps(
                servers,
                indent=4
            )
        )

        return 0

    print()
    print(
        "HostStick SERVERS"
    )
    print("=" * 80)

    if not servers:

        print()
        print(
            "No servers configured."
        )
        print()

        return 0

    print()

    print(
        f"{'NAME':<28}"
        f"{'TYPE':<14}"
        f"{'VERSION':<12}"
        f"{'STATE':<12}"
        f"{'PORT':<8}"
    )

    print(
        "-" * 80
    )

    print()

    for server in servers:

        print(
            f"{server['name']:<28}"
            f"{server.get('type', '-'):<14}"
            f"{server.get('version') or '-':<12}"
            f"{server['state']:<12}"
            f"{server['port']:<8}"
        )

    print()

    return 0


def command_create(
    args
):

    manager = ServerManager()

    if args.type == "minecraft":

        minecraft = (
            MinecraftManager()
        )

        if not args.version:

            print(
                "Minecraft requires "
                "--version."
            )

            return 1

        if not minecraft.is_version_installed(
            args.version
        ):

            print(
                f"Minecraft {args.version} "
                "is not installed in the "
                "HostStick library."
            )

            print()

            return 1

    try:

        server = manager.create_server(
            name=args.name,
            server_type=args.type,
            port=args.port,
            memory_min=args.memory_min,
            memory_max=args.memory_max,
            version=(
                args.version
                or ""
            )
        )

    except Exception as error:

        print(
            f"ERROR: {error}"
        )

        return 1

    if args.type == "minecraft":

        try:

            prepared = (
                MinecraftManager().prepare_server(
                    name=server.name,
                    version=server.version,
                    port=server.port,
                    memory_min=server.memory_min,
                    memory_max=server.memory_max
                )
            )

        except Exception as error:

            print(
                f"WARNING: Server was created "
                f"but could not be prepared: "
                f"{error}"
            )

            prepared = None

    else:

        prepared = None

    print()

    print(
        "Server created successfully."
    )

    print()

    print(
        f"Name:     {server.name}"
    )

    print(
        f"Type:     {server.server_type}"
    )

    print(
        f"Version:  "
        f"{server.version or '-'}"
    )

    print(
        f"Port:     {server.port}"
    )

    print(
        f"Memory:   "
        f"{server.memory_min} - "
        f"{server.memory_max}"
    )

    print(
        "Directory:"
    )

    print(
        f"  {server.directory}"
    )

    if prepared:

        print()

        print(
            f"EULA:     "
            f"{'ACCEPTED' if prepared['eula_accepted'] else 'NOT ACCEPTED'}"
        )

        print(
            f"EULA file:"
        )

        print(
            f"  {prepared['eula_file']}"
        )

    print()

    return 0


def _command_start_server(
    args
):

    controller = ServerController()

    try:

        result = controller.start(
            args.name
        )

    except Exception as error:

        print()
        print(
            f"ERROR: {error}"
        )
        print()

        return 1

    print()

    print(
        f"Server '{args.name}' "
        "started successfully."
    )

    print()

    print_server(
        result
    )

    return 0


def _command_stop_server(
    args
):

    controller = ServerController()

    try:

        result = controller.stop(
            args.name
        )

    except Exception as error:

        print()
        print(
            f"ERROR: {error}"
        )
        print()

        return 1

    print()

    print(
        f"Server '{args.name}' "
        "stopped."
    )

    print()

    print_server(
        result
    )

    return 0


def _command_restart_server(
    args
):

    controller = ServerController()

    try:

        result = controller.restart(
            args.name
        )

    except Exception as error:

        print()
        print(
            f"ERROR: {error}"
        )
        print()

        return 1

    print()

    print(
        f"Server '{args.name}' "
        "restarted."
    )

    print()

    print_server(
        result
    )

    return 0


def command_logs(
    args
):

    manager = ServerManager()

    try:

        server = manager.load_server(
            args.name
        )

    except Exception as error:

        print(
            f"ERROR: {error}"
        )

        return 1

    log_file = (
        Path(server.directory)
        / "server.log"
    )

    if not log_file.exists():

        print(
            "No server log exists yet."
        )

        return 0

    try:

        with log_file.open(
            "r",
            encoding="utf-8",
            errors="replace"
        ) as file:

            lines = file.readlines()

    except Exception as error:

        print(
            f"ERROR: {error}"
        )

        return 1

    count = max(
        1,
        args.lines
    )

    for line in lines[-count:]:

        print(
            line.rstrip()
        )

    return 0


def command_versions(
    args
):

    minecraft = (
        MinecraftManager()
    )

    try:

        versions = (
            minecraft.list_version_info(
                include_snapshots=args.snapshots,
                refresh=args.refresh
            )
        )

    except Exception as error:

        print(
            f"ERROR: {error}"
        )

        return 1

    if args.json:

        print(
            json.dumps(
                versions,
                indent=4
            )
        )

        return 0

    print()
    print(
        "MINECRAFT VERSIONS"
    )
    print("=" * 90)
    print()

    print(
        f"{'VERSION':<15}"
        f"{'TYPE':<10}"
        f"{'JAVA':<8}"
        f"{'STATUS':<15}"
        f"{'LATEST':<12}"
    )

    print(
        "-" * 70
    )

    for version in versions:

        if version["installed"]:

            status = "INSTALLED"

        else:

            status = "AVAILABLE"

        if version["latest_release"]:

            latest = "RELEASE"

        elif version["latest_snapshot"]:

            latest = "SNAPSHOT"

        else:

            latest = ""

        print(
            f"{version['version']:<15}"
            f"{version['type']:<10}"
            f"{version['required_java']:<8}"
            f"{status:<15}"
            f"{latest:<12}"
        )

    print()

    return 0


def command_install_version(
    args
):

    minecraft = (
        MinecraftManager()
    )

    print()

    print(
        f"Installing Minecraft "
        f"{args.version}..."
    )

    print()

    try:

        result = (
            minecraft.install_version(
                args.version,
                overwrite=args.overwrite
            )
        )

    except Exception as error:

        print(
            f"ERROR: {error}"
        )

        return 1

    print(
        "Installation complete."
    )

    print()

    print(
        f"Version: "
        f"{result['version']}"
    )

    print(
        f"Java:    "
        f"{result['required_java']}"
    )

    print(
        f"Path:    "
        f"{result['path']}"
    )

    if result.get(
        "size"
    ):

        print(
            f"Size:    "
            f"{result['size']:,} bytes"
        )

    print()

    return 0


def command_system(
    args
):

    try:

        data = get_system_info()

    except Exception as error:

        print(
            f"ERROR: {error}"
        )

        return 1

    if args.json:

        print(
            json.dumps(
                data,
                indent=4
            )
        )

        return 0

    print()
    print(
        "HostStick SYSTEM"
    )
    print("=" * 60)
    print()

    print(
        f"OS:           {data['os']}"
    )

    print(
        f"Kernel:       {data['kernel']}"
    )

    print(
        f"Architecture: {data['architecture']}"
    )

    print(
        f"Hostname:     {data['hostname']}"
    )

    print(
        f"CPU:          "
        f"{data['cpu'].get('processor') or '-'}"
    )

    print(
        f"CPU cores:    "
        f"{data['cpu'].get('cpu_count') or '-'}"
    )

    print(
        f"CPU usage:    "
        f"{data.get('cpu_usage_percent')}%"
    )

    memory = data.get(
        "memory"
    )

    if memory:

        print(
            f"RAM total:    "
            f"{memory['total']:,} bytes"
        )

        print(
            f"RAM used:     "
            f"{memory['used']:,} bytes"
        )

        print(
            f"RAM free:     "
            f"{memory['available']:,} bytes"
        )

        print(
            f"RAM usage:    "
            f"{memory['percent']}%"
        )

    print()

    print(
        "Network:"
    )

    for address in data.get(
        "addresses",
        []
    ):

        print(
            f"  {address}"
        )

    print()

    return 0


def command_version(
    args
):

    print(
        "HostStick"
    )

    print(
        "Portable server management platform"
    )

    print()

    return 0


def _panel_for_server_command():
    """The running panel, so servers keep their console attached."""

    state = launcher.read_panel_state()

    if state is not None and launcher.panel_responding(state):
        return state

    return None


def _server_action_via_panel(state, name, action):
    from urllib.parse import quote

    try:
        result = launcher.panel_request(
            state,
            "POST",
            f"/api/servers/{quote(name)}/{action}",
            {},
            timeout=300,
        )
    except Exception as error:
        message = str(error)

        try:
            import json as _json
            message = _json.loads(error.read().decode("utf-8")).get("error", message)
        except Exception:
            pass

        print()
        print(f"ERROR: {message}")
        print()
        return 1

    print()
    print(f"Server '{name}' {action} request completed.")
    print()

    if isinstance(result, dict) and "state" in result:
        print_server({
            "name": result.get("name", name),
            "type": result.get("type"),
            "version": result.get("version"),
            "state": result.get("state"),
            "port": result.get("port"),
            "pid": result.get("pid"),
        })

    return 0


def command_start(args):

    if not args.name:
        return launcher.start(
            host="0.0.0.0" if args.lan else args.host,
            port=args.port,
            servers=args.with_servers,
            foreground=args.foreground,
            keep_servers=args.keep_servers,
        )

    state = _panel_for_server_command()

    if state is not None:
        return _server_action_via_panel(state, args.name, "start")

    return _command_start_server(args)


def command_stop(args):

    if not args.name:
        return launcher.stop()

    state = _panel_for_server_command()

    if state is not None:
        return _server_action_via_panel(state, args.name, "stop")

    return _command_stop_server(args)


def command_restart(args):

    if not args.name:
        code = launcher.stop()

        if code != 0:
            return code

        return launcher.start(
            host="0.0.0.0" if args.lan else args.host,
            port=args.port,
            servers=args.with_servers,
            foreground=False,
            keep_servers=False,
        )

    state = _panel_for_server_command()

    if state is not None:
        return _server_action_via_panel(state, args.name, "restart")

    return _command_restart_server(args)


def command_toggle(args):
    """Start HostStick if it is stopped, or stop it if it is running.

    A single double-click launcher cannot know which it should do, so this
    checks the panel state and does the opposite. Stopping also saves and stops
    every running server.
    """

    if launcher.read_panel_state() is not None:
        return launcher.stop()

    return launcher.start(
        host="0.0.0.0",
        port=64001,
        servers=False,
        foreground=False,
        keep_servers=False,
    )


def build_parser():

    parser = argparse.ArgumentParser(
        prog="hoststick",
        description=(
            "HostStick portable server manager"
        )
    )

    parser.add_argument(
        "--version",
        action="store_true",
        dest="show_version",
        help="Show HostStick version."
    )

    subparsers = (
        parser.add_subparsers(
            dest="command"
        )
    )

    status = subparsers.add_parser(
        "status",
        help="Show HostStick status."
    )

    status.set_defaults(
        function=command_status
    )

    list_command = subparsers.add_parser(
        "list",
        help="List configured servers."
    )

    list_command.add_argument(
        "--json",
        action="store_true",
        help="Output JSON."
    )

    list_command.set_defaults(
        function=command_list
    )

    create = subparsers.add_parser(
        "create",
        help="Create a server."
    )

    create.add_argument(
        "type",
        choices=[
            "minecraft",
            "test",
        ],
        help="Server type."
    )

    create.add_argument(
        "name",
        help="Server name."
    )

    create.add_argument(
        "--version",
        help="Minecraft version."
    )

    create.add_argument(
        "--port",
        type=int,
        help="Specific server port."
    )

    create.add_argument(
        "--memory-min",
        default="1G",
        help="Minimum Java memory."
    )

    create.add_argument(
        "--memory-max",
        default="4G",
        help="Maximum Java memory."
    )

    create.set_defaults(
        function=command_create
    )

    start = subparsers.add_parser(
        "start",
        help="Start the HostStick panel (or one server by name).",
    )

    start.add_argument(
        "name",
        nargs="?",
        help="Server name. Leave out to affect the whole HostStick.",
    )

    start.add_argument(
        "--with-servers",
        action="store_true",
        help="Also start every enabled server (default: panel only).",
    )

    start.add_argument(
        "--lan",
        action="store_true",
        help="Make the panel reachable from your WiFi/network (no password - use on trusted networks only).",
    )

    start.add_argument(
        "--host",
        default="0.0.0.0",
        help="Panel bind address (default 0.0.0.0 = reachable on your network).",
    )

    start.add_argument(
        "--port",
        type=int,
        default=64001,
        help="Panel port (default 64001).",
    )

    start.add_argument(
        "--foreground",
        action="store_true",
        help="Keep the panel in this window instead of the background.",
    )

    start.add_argument(
        "--keep-servers",
        action="store_true",
        help="When the panel stops, leave servers running.",
    )

    start.set_defaults(
        function=command_start
    )

    stop = subparsers.add_parser(
        "stop",
        help="Stop HostStick (all servers + panel), or one server by name.",
    )

    stop.add_argument(
        "name",
        nargs="?",
        help="Server name. Leave out to affect the whole HostStick.",
    )


    stop.set_defaults(
        function=command_stop
    )

    restart = subparsers.add_parser(
        "restart",
        help="Restart HostStick, or one server by name.",
    )

    restart.add_argument(
        "name",
        nargs="?",
        help="Server name. Leave out to affect the whole HostStick.",
    )

    restart.add_argument(
        "--with-servers",
        action="store_true",
        help="Also start every enabled server (default: panel only).",
    )

    restart.add_argument(
        "--lan",
        action="store_true",
        help="Make the panel reachable from your WiFi/network (no password - use on trusted networks only).",
    )

    restart.add_argument(
        "--host",
        default="0.0.0.0",
        help="Panel bind address (default 0.0.0.0 = reachable on your network).",
    )

    restart.add_argument(
        "--port",
        type=int,
        default=64001,
        help="Panel port (default 64001).",
    )

    restart.set_defaults(
        function=command_restart
    )

    toggle = subparsers.add_parser(
        "toggle",
        aliases=["start-or-stop"],
        help="Start HostStick if it is stopped, or stop it if it is running.",
    )

    toggle.set_defaults(
        function=command_toggle
    )

    logs = subparsers.add_parser(
        "logs",
        help="Show server logs."
    )

    logs.add_argument(
        "name"
    )

    logs.add_argument(
        "-n",
        "--lines",
        type=int,
        default=40,
        help="Number of lines."
    )

    logs.set_defaults(
        function=command_logs
    )

    versions = subparsers.add_parser(
        "versions",
        help="Show Minecraft versions."
    )

    versions.add_argument(
        "--json",
        action="store_true",
        help="Output JSON."
    )

    versions.add_argument(
        "--refresh",
        action="store_true",
        help="Download a fresh Mojang manifest."
    )

    versions.add_argument(
        "--snapshots",
        action="store_true",
        help="Include snapshots and other non-release versions."
    )

    versions.set_defaults(
        function=command_versions
    )

    install = subparsers.add_parser(
        "install-version",
        help="Install a Minecraft version."
    )

    install.add_argument(
        "version"
    )

    install.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace an existing installation."
    )

    install.set_defaults(
        function=command_install_version
    )

    system = subparsers.add_parser(
        "system",
        help="Show host hardware and resource information."
    )

    system.add_argument(
        "--json",
        action="store_true",
        help="Output JSON."
    )

    system.set_defaults(
        function=command_system
    )

    return parser


def main():

    parser = build_parser()

    args = parser.parse_args()

    if args.show_version:

        return command_version(
            args
        )

    if not hasattr(
        args,
        "function"
    ):

        parser.print_help()

        return 0

    try:

        return args.function(
            args
        )

    except KeyboardInterrupt:

        print()

        return 130

    except Exception as error:

        print(
            f"ERROR: {error}",
            file=sys.stderr
        )

        return 1


if __name__ == "__main__":

    raise SystemExit(
        main()
    )
