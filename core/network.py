#!/usr/bin/env python3

import json
import socket
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent

SERVERS_DIR = ROOT / "servers"

HostStick_PANEL_DEFAULT = 64001

HostStick_SERVER_MIN = 64005
HostStick_SERVER_MAX = 64100

HostStick_MANAGEMENT_MIN = 64101
HostStick_MANAGEMENT_MAX = 64200

HostStick_FALLBACK_MAX = 65535


def port_available(
    port,
    host="0.0.0.0"
):

    try:

        sock = socket.socket(
            socket.AF_INET,
            socket.SOCK_STREAM
        )

        sock.setsockopt(
            socket.SOL_SOCKET,
            socket.SO_REUSEADDR,
            1
        )

        sock.bind(
            (host, int(port))
        )

        sock.close()

        return True

    except (
        OSError,
        ValueError,
    ):

        try:
            sock.close()
        except Exception:
            pass

        return False


def _server_configs():

    if not SERVERS_DIR.exists():
        return []

    results = []

    for config_file in SERVERS_DIR.glob(
        "*/server.json"
    ):

        try:

            with config_file.open(
                "r",
                encoding="utf-8"
            ) as file:

                data = json.load(file)

            results.append(
                data
            )

        except Exception:
            continue

    return results


def get_reserved_server_ports():

    ports = set()

    for data in _server_configs():

        port = data.get(
            "port"
        )

        management_port = data.get(
            "management_port"
        )

        bedrock_port = data.get(
            "bedrock_port"
        )

        try:

            if port is not None:
                ports.add(
                    int(port)
                )

        except (
            TypeError,
            ValueError,
        ):
            pass

        try:

            if management_port is not None:
                ports.add(
                    int(management_port)
                )

        except (
            TypeError,
            ValueError,
        ):
            pass

        try:

            if bedrock_port:
                ports.add(
                    int(bedrock_port)
                )

        except (
            TypeError,
            ValueError,
        ):
            pass

    return ports


def get_reserved_management_ports():

    ports = set()

    for data in _server_configs():

        port = data.get(
            "management_port"
        )

        try:

            if port is not None:
                ports.add(
                    int(port)
                )

        except (
            TypeError,
            ValueError,
        ):
            pass

    return ports


def port_available_for_server(
    port,
    exclude_ports=None
):

    exclude_ports = (
        set(exclude_ports or ())
    )

    port = int(port)

    if port in exclude_ports:
        return False

    reserved = (
        get_reserved_server_ports()
    )

    if port in reserved:
        return False

    return port_available(
        port
    )


def find_available_port(
    exclude_ports=None
):

    exclude_ports = set(
        exclude_ports or ()
    )

    reserved = (
        get_reserved_server_ports()
    )

    excluded = (
        reserved |
        exclude_ports
    )

    for port in range(
        HostStick_SERVER_MIN,
        HostStick_SERVER_MAX + 1
    ):

        if port in excluded:
            continue

        if port_available(port):
            return port

    for port in range(
        HostStick_MANAGEMENT_MIN,
        HostStick_FALLBACK_MAX + 1
    ):

        if port in excluded:
            continue

        if port_available(port):
            return port

    raise RuntimeError(
        "No available TCP port could be found."
    )


def find_server_port(
    exclude_ports=None
):

    return find_available_port(
        exclude_ports=exclude_ports
    )


def find_management_port(
    exclude_ports=None
):

    exclude_ports = set(
        exclude_ports or ()
    )

    reserved = (
        get_reserved_management_ports()
    )

    for port in range(
        HostStick_MANAGEMENT_MIN,
        HostStick_MANAGEMENT_MAX + 1
    ):

        if port in exclude_ports:
            continue

        if port in reserved:
            continue

        if port_available(port):
            return port

    for port in range(
        HostStick_MANAGEMENT_MAX + 1,
        HostStick_FALLBACK_MAX + 1
    ):

        if port in exclude_ports:
            continue

        if port in reserved:
            continue

        if port_available(port):
            return port

    raise RuntimeError(
        "No available management TCP port "
        "could be found."
    )


def find_panel_port(
    preferred=None
):

    if preferred is None:

        preferred = (
            HostStick_PANEL_DEFAULT
        )

    preferred = int(
        preferred
    )

    if port_available(
        preferred
    ):

        return preferred

    for port in range(
        preferred + 1,
        HostStick_FALLBACK_MAX + 1
    ):

        if port_available(
            port
        ):

            return port

    raise RuntimeError(
        "No available panel TCP port "
        "could be found."
    )


def check_required_ports(
    panel_port,
    minecraft_port,
    management_port=None
):

    result = {
        "panel_port": {
            "port": int(panel_port),
            "available": port_available(
                panel_port
            ),
        },
        "minecraft_port": {
            "port": int(minecraft_port),
            "available": port_available(
                minecraft_port
            ),
        },
    }

    if management_port is not None:

        result[
            "management_port"
        ] = {
            "port": int(
                management_port
            ),
            "available": port_available(
                management_port
            ),
        }

    return result


def find_port_replacement(
    current_port,
    exclude_ports=None
):

    exclude_ports = set(
        exclude_ports or ()
    )

    exclude_ports.add(
        int(current_port)
    )

    return find_available_port(
        exclude_ports=exclude_ports
    )


def find_management_replacement(
    current_port,
    exclude_ports=None
):

    exclude_ports = set(
        exclude_ports or ()
    )

    exclude_ports.add(
        int(current_port)
    )

    return find_management_port(
        exclude_ports=exclude_ports
    )
