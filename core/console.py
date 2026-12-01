#!/usr/bin/env python3

from pathlib import Path
import time

try:
    from .adapters import get_adapter
except ImportError:
    from adapters import get_adapter


class ConsoleManager:

    def __init__(
        self,
        controller
    ):

        self.controller = controller

    def send(
        self,
        name,
        command
    ):

        command = command.strip()

        if not command:

            raise ValueError(
                "Console command cannot be empty."
            )

        server = (
            self.controller.get_server(
                name
            )
        )

        process = (
            self.controller.processes.get(
                name
            )
        )

        if process and process.running:

            process.send(
                command
            )

            return {
                "method": "stdin",
                "command": command,
                "sent": True,
            }

        raise RuntimeError(
            f"Server '{name}' is running, "
            "but HostStick does not currently "
            "have an attached console."
        )

    def management_status(
        self,
        name
    ):

        server = (
            self.controller.get_server(
                name
            )
        )

        adapter = get_adapter(
            server
        )

        client = (
            adapter.management_client()
        )

        try:

            return client.status()

        finally:

            client.close()

    def management_players(
        self,
        name
    ):

        server = (
            self.controller.get_server(
                name
            )
        )

        adapter = get_adapter(
            server
        )

        client = (
            adapter.management_client()
        )

        try:

            return client.players()

        finally:

            client.close()

    def management_save(
        self,
        name,
        flush=True
    ):

        server = (
            self.controller.get_server(
                name
            )
        )

        adapter = get_adapter(
            server
        )

        client = (
            adapter.management_client()
        )

        try:

            return client.save(
                flush=flush
            )

        finally:

            client.close()

    def management_discover(
        self,
        name
    ):

        server = (
            self.controller.get_server(
                name
            )
        )

        adapter = get_adapter(
            server
        )

        client = (
            adapter.management_client()
        )

        try:

            return client.discover()

        finally:

            client.close()

    def management_stop(
        self,
        name
    ):

        server = (
            self.controller.get_server(
                name
            )
        )

        adapter = get_adapter(
            server
        )

        client = (
            adapter.management_client()
        )

        try:

            return client.stop()

        finally:

            client.close()

    def recent_logs(
        self,
        name,
        lines=100
    ):

        server = (
            self.controller.get_server(
                name
            )
        )

        log_file = (
            Path(server.directory)
            / "server.log"
        )

        if not log_file.exists():

            return []

        try:

            with log_file.open(
                "r",
                encoding="utf-8",
                errors="replace"
            ) as file:

                contents = file.readlines()

        except OSError as error:

            raise RuntimeError(
                f"Unable to read server log: "
                f"{error}"
            ) from error

        lines = max(
            1,
            min(
                int(lines),
                5000
            )
        )

        return [
            line.rstrip("\n")
            for line in contents[-lines:]
        ]

    def tail(
        self,
        name,
        lines=100,
        seconds=5
    ):

        initial = self.recent_logs(
            name,
            lines
        )

        time.sleep(
            max(
                0,
                seconds
            )
        )

        latest = self.recent_logs(
            name,
            lines
        )

        if len(latest) <= len(initial):

            return latest

        return latest
