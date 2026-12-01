#!/usr/bin/env python3

from pathlib import Path

try:
    from .network import (
        port_available,
        find_port_replacement,
        find_management_replacement,
    )
except ImportError:
    from network import (
        port_available,
        find_port_replacement,
        find_management_replacement,
    )


class PortManager:

    def __init__(
        self,
        server_manager
    ):

        self.server_manager = (
            server_manager
        )

    def _server_properties_file(
        self,
        server
    ):

        return (
            Path(server.directory) /
            "server.properties"
        )

    def _update_server_properties(
        self,
        server
    ):

        file = (
            self._server_properties_file(
                server
            )
        )

        if not file.exists():
            return False

        try:

            lines = file.read_text(
                encoding="utf-8"
            ).splitlines()

        except OSError:

            return False

        values = {
            "server-port": str(
                server.port
            ),
            "management-server-port": str(
                server.management_port
            ),
        }

        found = set()
        output = []

        for line in lines:

            stripped = line.strip()

            if (
                not stripped
                or stripped.startswith("#")
                or "=" not in stripped
            ):

                output.append(line)
                continue

            key, value = (
                stripped.split(
                    "=",
                    1
                )
            )

            key = key.strip()

            if key in values:

                output.append(
                    f"{key}={values[key]}"
                )

                found.add(key)

            else:

                output.append(line)

        for key, value in values.items():

            if key not in found:

                output.append(
                    f"{key}={value}"
                )

        file.write_text(
            "\n".join(output) + "\n",
            encoding="utf-8"
        )

        return True

    def _other_servers(
        self,
        server
    ):

        return [
            item
            for item in self.server_manager.list_servers()
            if item.name != server.name
        ]

    def _reserved_ports(
        self,
        server
    ):

        reserved = set()

        for other in self._other_servers(
            server
        ):

            try:
                reserved.add(
                    int(other.port)
                )
            except (
                TypeError,
                ValueError
            ):
                pass

            try:

                if other.management_port:
                    reserved.add(
                        int(
                            other.management_port
                        )
                    )

            except (
                TypeError,
                ValueError
            ):
                pass

        return reserved

    def ensure_ports(
        self,
        server
    ):

        changed = False
        changes = []

        reserved = self._reserved_ports(
            server
        )

        game_port = int(
            server.port
        )

        management_port = int(
            server.management_port
        )

        if game_port in reserved:

            new_game = (
                find_port_replacement(
                    game_port,
                    exclude_ports=(
                        reserved |
                        {
                            management_port
                        }
                    )
                )
            )

            changes.append(
                {
                    "type": "game",
                    "old": game_port,
                    "new": new_game,
                    "reason": (
                        "port is already assigned "
                        "to another HostStick server"
                    ),
                }
            )

            server.port = new_game
            game_port = new_game
            changed = True

        elif not port_available(
            game_port
        ):

            new_game = (
                find_port_replacement(
                    game_port,
                    exclude_ports=(
                        reserved |
                        {
                            management_port
                        }
                    )
                )
            )

            changes.append(
                {
                    "type": "game",
                    "old": game_port,
                    "new": new_game,
                    "reason": (
                        "port is occupied by "
                        "another process"
                    ),
                }
            )

            server.port = new_game
            game_port = new_game
            changed = True

        if (
            management_port == game_port
        ):

            new_management = (
                find_management_replacement(
                    management_port,
                    exclude_ports=(
                        reserved |
                        {
                            game_port
                        }
                    )
                )
            )

            changes.append(
                {
                    "type": "management",
                    "old": management_port,
                    "new": new_management,
                    "reason": (
                        "management port conflicts "
                        "with game port"
                    ),
                }
            )

            server.management_port = (
                new_management
            )

            management_port = (
                new_management
            )

            changed = True

        elif management_port in reserved:

            new_management = (
                find_management_replacement(
                    management_port,
                    exclude_ports=(
                        reserved |
                        {
                            game_port
                        }
                    )
                )
            )

            changes.append(
                {
                    "type": "management",
                    "old": management_port,
                    "new": new_management,
                    "reason": (
                        "management port is already "
                        "assigned to another "
                        "HostStick server"
                    ),
                }
            )

            server.management_port = (
                new_management
            )

            management_port = (
                new_management
            )

            changed = True

        elif not port_available(
            management_port
        ):

            new_management = (
                find_management_replacement(
                    management_port,
                    exclude_ports=(
                        reserved |
                        {
                            game_port
                        }
                    )
                )
            )

            changes.append(
                {
                    "type": "management",
                    "old": management_port,
                    "new": new_management,
                    "reason": (
                        "management port is occupied "
                        "by another process"
                    ),
                }
            )

            server.management_port = (
                new_management
            )

            management_port = (
                new_management
            )

            changed = True

        if changed:

            self.server_manager.save_server(
                server
            )

            self._update_server_properties(
                server
            )

        return {
            "changed": changed,
            "server": server,
            "changes": changes,
        }
