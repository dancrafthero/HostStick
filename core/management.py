#!/usr/bin/env python3

import base64
import hashlib
import json
import os
import socket
import struct
import time
from pathlib import Path


class WebSocketError(RuntimeError):
    pass


class MinecraftManagementError(RuntimeError):
    pass


class WebSocketClient:

    def __init__(
        self,
        host,
        port,
        secret,
        timeout=5
    ):

        self.host = host
        self.port = int(port)
        self.secret = secret
        self.timeout = timeout

        self.socket = None

    def connect(self):

        if self.socket is not None:
            return

        sock = socket.create_connection(
            (
                self.host,
                self.port
            ),
            timeout=self.timeout
        )

        sock.settimeout(
            self.timeout
        )

        key = base64.b64encode(
            os.urandom(16)
        ).decode(
            "ascii"
        )

        request = (
            f"GET / HTTP/1.1\r\n"
            f"Host: {self.host}:{self.port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n"
            f"Sec-WebSocket-Protocol: minecraft-v1\r\n"
            f"Authorization: Bearer {self.secret}\r\n"
            f"\r\n"
        )

        sock.sendall(
            request.encode(
                "ascii"
            )
        )

        response = self._read_http_headers(
            sock
        )

        status_line = response[
            "status_line"
        ]

        if " 101 " not in (
            f" {status_line} "
        ):

            sock.close()

            raise WebSocketError(
                "Minecraft management server "
                f"rejected WebSocket upgrade: "
                f"{status_line}"
            )

        expected_accept = base64.b64encode(
            hashlib.sha1(
                (
                    key
                    + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
                ).encode(
                    "ascii"
                )
            ).digest()
        ).decode(
            "ascii"
        )

        actual_accept = response[
            "headers"
        ].get(
            "sec-websocket-accept",
            ""
        )

        if actual_accept != expected_accept:

            sock.close()

            raise WebSocketError(
                "Invalid WebSocket handshake."
            )

        self.socket = sock

    def _read_http_headers(
        self,
        sock
    ):

        data = b""

        while b"\r\n\r\n" not in data:

            chunk = sock.recv(
                4096
            )

            if not chunk:

                raise WebSocketError(
                    "Connection closed during "
                    "WebSocket handshake."
                )

            data += chunk

            if len(data) > 65536:

                raise WebSocketError(
                    "WebSocket handshake response "
                    "is too large."
                )

        header_data = data.split(
            b"\r\n\r\n",
            1
        )[0]

        lines = header_data.split(
            b"\r\n"
        )

        status_line = lines[0].decode(
            "latin-1"
        )

        headers = {}

        for line in lines[1:]:

            if b":" not in line:
                continue

            key, value = line.split(
                b":",
                1
            )

            headers[
                key.decode(
                    "latin-1"
                ).strip().lower()
            ] = value.decode(
                "latin-1"
            ).strip()

        return {
            "status_line": status_line,
            "headers": headers,
        }

    def _send_frame(
        self,
        opcode,
        payload=b""
    ):

        if self.socket is None:

            raise WebSocketError(
                "WebSocket is not connected."
            )

        if isinstance(
            payload,
            str
        ):

            payload = payload.encode(
                "utf-8"
            )

        first_byte = (
            0x80
            | (opcode & 0x0F)
        )

        length = len(
            payload
        )

        if length < 126:

            header = struct.pack(
                "!BB",
                first_byte,
                0x80 | length
            )

        elif length < 65536:

            header = struct.pack(
                "!BBH",
                first_byte,
                0x80 | 126,
                length
            )

        else:

            header = struct.pack(
                "!BBQ",
                first_byte,
                0x80 | 127,
                length
            )

        mask = os.urandom(
            4
        )

        masked = bytes(
            byte ^ mask[index % 4]
            for index, byte
            in enumerate(payload)
        )

        self.socket.sendall(
            header
            + mask
            + masked
        )

    def _recv_exact(
        self,
        length
    ):

        result = b""

        while len(result) < length:

            chunk = self.socket.recv(
                length - len(result)
            )

            if not chunk:

                raise WebSocketError(
                    "WebSocket connection closed."
                )

            result += chunk

        return result

    def _receive_frame(self):

        if self.socket is None:

            raise WebSocketError(
                "WebSocket is not connected."
            )

        header = self._recv_exact(
            2
        )

        first_byte = header[0]
        second_byte = header[1]

        opcode = first_byte & 0x0F

        masked = (
            second_byte & 0x80
        ) != 0

        length = (
            second_byte & 0x7F
        )

        if length == 126:

            length = struct.unpack(
                "!H",
                self._recv_exact(
                    2
                )
            )[0]

        elif length == 127:

            length = struct.unpack(
                "!Q",
                self._recv_exact(
                    8
                )
            )[0]

        if length > 16 * 1024 * 1024:

            raise WebSocketError(
                "WebSocket frame is too large."
            )

        mask = b""

        if masked:

            mask = self._recv_exact(
                4
            )

        payload = self._recv_exact(
            length
        )

        if masked:

            payload = bytes(
                byte ^ mask[index % 4]
                for index, byte
                in enumerate(payload)
            )

        return opcode, payload

    def receive_message(
        self
    ):

        fragments = []

        while True:

            opcode, payload = (
                self._receive_frame()
            )

            if opcode == 0x8:

                self.close()

                raise WebSocketError(
                    "Minecraft management server "
                    "closed the connection."
                )

            if opcode == 0x9:

                self._send_frame(
                    0xA,
                    payload
                )

                continue

            if opcode == 0xA:

                continue

            if opcode == 0x0:

                fragments.append(
                    payload
                )

                continue

            if opcode == 0x1:

                fragments = [
                    payload
                ]

                return b"".join(
                    fragments
                ).decode(
                    "utf-8"
                )

            if opcode == 0x2:

                fragments = [
                    payload
                ]

                return b"".join(
                    fragments
                )

            raise WebSocketError(
                f"Unsupported WebSocket opcode: "
                f"{opcode}"
            )

    def send_text(
        self,
        text
    ):

        self._send_frame(
            0x1,
            text
        )

    def close(self):

        if self.socket is None:
            return

        try:

            self._send_frame(
                0x8,
                b""
            )

        except Exception:
            pass

        try:

            self.socket.close()

        except Exception:
            pass

        self.socket = None


class MinecraftManagementClient:

    def __init__(
        self,
        host,
        port,
        secret,
        timeout=5
    ):

        self.host = host
        self.port = int(port)
        self.secret = secret
        self.timeout = timeout

        self.websocket = WebSocketClient(
            host=host,
            port=port,
            secret=secret,
            timeout=timeout
        )

        self.request_id = 0

    def connect(self):

        self.websocket.connect()

    def close(self):

        self.websocket.close()

    def call(
        self,
        method,
        params=None,
        timeout=None
    ):

        self.connect()

        self.request_id += 1

        request_id = self.request_id

        request = {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
        }

        if params is not None:

            request["params"] = params

        self.websocket.send_text(
            json.dumps(
                request,
                separators=(
                    ",",
                    ":"
                )
            )
        )

        deadline = (
            time.time()
            + (
                timeout
                if timeout is not None
                else self.timeout
            )
        )

        while time.time() < deadline:

            try:

                message = (
                    self.websocket.receive_message()
                )

            except socket.timeout:

                continue

            try:

                data = json.loads(
                    message
                )

            except json.JSONDecodeError:

                continue

            if data.get(
                "id"
            ) != request_id:

                continue

            if "error" in data:

                raise MinecraftManagementError(
                    self._format_error(
                        data["error"]
                    )
                )

            return data.get(
                "result"
            )

        raise MinecraftManagementError(
            f"Timed out waiting for response "
            f"to '{method}'."
        )

    @staticmethod
    def _format_error(
        error
    ):

        if not isinstance(
            error,
            dict
        ):

            return str(
                error
            )

        code = error.get(
            "code"
        )

        message = error.get(
            "message",
            "Unknown Minecraft management error."
        )

        data = error.get(
            "data"
        )

        if data is not None:

            return (
                f"{message} "
                f"(code {code}): "
                f"{data}"
            )

        return (
            f"{message} "
            f"(code {code})"
        )

    def discover(self):

        return self.call(
            "rpc.discover"
        )

    def status(self):

        return self.call(
            "minecraft:server/status"
        )

    def players(self):

        return self.call(
            "minecraft:players"
        )

    def save(
        self,
        flush=True
    ):

        return self.call(
            "minecraft:server/save",
            {
                "flush": bool(flush)
            }
        )

    def stop(self):

        return self.call(
            "minecraft:server/stop"
        )

    def system_message(
        self,
        message
    ):

        return self.call(
            "minecraft:server/system_message",
            {
                "message": {
                    "literal": str(
                        message
                    )
                }
            }
        )


def read_server_property(
    server_directory,
    property_name
):

    path = (
        Path(server_directory)
        / "server.properties"
    )

    if not path.exists():

        return None

    try:

        with path.open(
            "r",
            encoding="utf-8",
            errors="replace"
        ) as file:

            for raw_line in file:

                line = raw_line.strip()

                if not line:
                    continue

                if line.startswith("#"):
                    continue

                if "=" not in line:
                    continue

                key, value = (
                    line.split(
                        "=",
                        1
                    )
                )

                if key.strip() == property_name:

                    return value.strip()

    except OSError:

        return None

    return None


def management_client_for_server(
    server
):

    directory = Path(
        server.directory
    )

    enabled = read_server_property(
        directory,
        "management-server-enabled"
    )

    if str(enabled).lower() != "true":

        raise MinecraftManagementError(
            "Minecraft Server Management Protocol "
            "is not enabled for this server."
        )

    host = (
        read_server_property(
            directory,
            "management-server-host"
        )
        or "127.0.0.1"
    )

    port = read_server_property(
        directory,
        "management-server-port"
    )

    secret = read_server_property(
        directory,
        "management-server-secret"
    )

    try:

        port = int(
            port
        )

    except (
        TypeError,
        ValueError
    ):

        raise MinecraftManagementError(
            "Minecraft management port is "
            "invalid or not configured."
        )

    if not secret:

        raise MinecraftManagementError(
            "Minecraft management secret is "
            "missing."
        )

    return MinecraftManagementClient(
        host=host,
        port=port,
        secret=secret
    )
