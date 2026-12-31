#!/usr/bin/env python3
"""Per-server Minecraft player management.

Whitelist, operators, bans, IP bans and kicks.

* Server RUNNING  -> actions are sent to the live server (console command, or
                     the management API for operator levels). Minecraft then
                     updates its own files.
* Server STOPPED  -> HostStick edits the JSON files directly, so the lists
                     can be prepared before the server ever starts.
"""

import hashlib
import ipaddress
import json
import re
import time
import urllib.error
import urllib.request
import uuid as uuid_module
from pathlib import Path

try:
    from .minecraft import MinecraftManager
    from .management import MinecraftManagementError
except ImportError:  # pragma: no cover
    from minecraft import MinecraftManager
    from management import MinecraftManagementError


PLAYER_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_.]{1,16}$")

# Names of Bedrock players joining through Geyser/Floodgate start with '.'
# so they are allowed above. Spaces are never valid.

LIST_FILES = {
    "whitelist": "whitelist.json",
    "ops": "ops.json",
    "banned": "banned-players.json",
    "banned_ips": "banned-ips.json",
    "usercache": "usercache.json",
}

BAN_TIME_FORMAT = "%Y-%m-%d %H:%M:%S %z"
DEFAULT_BAN_REASON = "Banned by an operator."

ACTIONS = {
    "whitelist_add",
    "whitelist_remove",
    "whitelist_enabled",
    "op",
    "deop",
    "ban",
    "pardon",
    "ban_ip",
    "pardon_ip",
    "kick",
}


def offline_uuid(name):
    """UUID a cracked / offline-mode server gives a player."""

    digest = bytearray(
        hashlib.md5(("OfflinePlayer:" + name).encode("utf-8")).digest()
    )
    digest[6] = (digest[6] & 0x0F) | 0x30
    digest[8] = (digest[8] & 0x3F) | 0x80

    return str(uuid_module.UUID(bytes=bytes(digest)))


def _dashed(raw):
    return str(uuid_module.UUID(raw))


class PlayerManager:

    def __init__(self, server_manager, controller):
        self.servers = server_manager
        self.controller = controller

    # -- plumbing ----------------------------------------------------------

    def _server(self, name):
        server = self.servers.load_server(name)

        if server.server_type != "minecraft":
            raise ValueError("Player management is only available for Minecraft servers.")

        return server

    def _path(self, server, key):
        return Path(server.directory) / LIST_FILES[key]

    def _read_list(self, server, key):
        path = self._path(server, key)

        if not path.exists():
            return []

        try:
            data = json.loads(path.read_text(encoding="utf-8") or "[]")
        except (OSError, ValueError):
            return []

        return data if isinstance(data, list) else []

    def _write_list(self, server, key, data):
        path = self._path(server, key)
        path.parent.mkdir(parents=True, exist_ok=True)

        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(data, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(path)

    def _properties(self, server):
        return MinecraftManager._read_properties(
            Path(server.directory) / "server.properties"
        )

    def _set_property(self, server, key, value):
        MinecraftManager._write_properties(
            Path(server.directory) / "server.properties",
            {key: value},
        )

    # -- reading -----------------------------------------------------------

    def overview(self, name):

        server = self._server(name)
        state = self.controller.status(name)["state"]
        properties = self._properties(server)

        ops = []

        for entry in self._read_list(server, "ops"):
            ops.append({
                "name": entry.get("name", ""),
                "uuid": entry.get("uuid", ""),
                "level": entry.get("level", 4),
                "bypasses_player_limit": bool(
                    entry.get("bypassesPlayerLimit", False)
                ),
            })

        banned = []

        for entry in self._read_list(server, "banned"):
            banned.append({
                "name": entry.get("name", ""),
                "uuid": entry.get("uuid", ""),
                "created": entry.get("created", ""),
                "source": entry.get("source", ""),
                "expires": entry.get("expires", "forever"),
                "reason": entry.get("reason", ""),
            })

        banned_ips = []

        for entry in self._read_list(server, "banned_ips"):
            banned_ips.append({
                "ip": entry.get("ip", ""),
                "created": entry.get("created", ""),
                "source": entry.get("source", ""),
                "expires": entry.get("expires", "forever"),
                "reason": entry.get("reason", ""),
            })

        known = []
        seen = set()

        for entry in self._read_list(server, "usercache"):
            player = entry.get("name", "")

            if player and player.lower() not in seen:
                seen.add(player.lower())
                known.append({
                    "name": player,
                    "uuid": entry.get("uuid", ""),
                })

        return {
            "name": name,
            "state": state,
            "running": state == "RUNNING",
            "online_mode": properties.get("online-mode", "true").lower() != "false",
            "whitelist_enabled": properties.get("white-list", "false").lower() == "true",
            "enforce_whitelist": properties.get("enforce-whitelist", "false").lower() == "true",
            "default_op_level": _int(properties.get("op-permission-level"), 4),
            "whitelist": [
                {"name": e.get("name", ""), "uuid": e.get("uuid", "")}
                for e in self._read_list(server, "whitelist")
            ],
            "ops": ops,
            "banned": banned,
            "banned_ips": banned_ips,
            "known": known,
        }

    # -- validation --------------------------------------------------------

    @staticmethod
    def _clean_player(value):
        name = str(value or "").strip()

        if not name:
            raise ValueError("A player name is required.")

        if not PLAYER_NAME_PATTERN.fullmatch(name):
            raise ValueError(
                f"'{name}' is not a valid Minecraft username "
                "(1-16 letters, numbers or underscores)."
            )

        return name

    @staticmethod
    def _clean_ip(value):
        text = str(value or "").strip()

        if not text:
            raise ValueError("An IP address is required.")

        try:
            return str(ipaddress.ip_address(text))
        except ValueError:
            raise ValueError(f"'{text}' is not a valid IP address.")

    @staticmethod
    def _clean_reason(value):
        text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
        return text[:200]

    # -- UUID lookup (used when the server is stopped) ---------------------

    def resolve_player(self, server, name):

        lowered = name.lower()

        for key in ("usercache", "whitelist", "ops", "banned"):
            for entry in self._read_list(server, key):
                if str(entry.get("name", "")).lower() == lowered and entry.get("uuid"):
                    return entry["name"], entry["uuid"]

        online_mode = self._properties(server).get("online-mode", "true").lower() != "false"

        if not online_mode:
            return name, offline_uuid(name)

        url = "https://api.mojang.com/users/profiles/minecraft/" + urllib.request.quote(name)

        try:
            request = urllib.request.Request(
                url,
                headers={"User-Agent": "HostStick/1.0"},
            )

            with urllib.request.urlopen(request, timeout=8) as response:
                data = json.loads(response.read().decode("utf-8"))

            return data["name"], _dashed(data["id"])

        except urllib.error.HTTPError as error:
            if error.code in (204, 404):
                raise ValueError(
                    f"No Minecraft account named '{name}' exists."
                )

            raise ValueError(
                f"Could not look up '{name}' (Mojang returned {error.code}). "
                "Try again in a moment."
            )

        except Exception:
            raise ValueError(
                f"Could not look up '{name}'. Check the spelling and that this "
                "computer is online, or start the server and try again."
            )

    # -- acting ------------------------------------------------------------

    @staticmethod
    def _floodgate_prefix(server):
        """Floodgate prefixes Bedrock players' names (default '.'). A
        'Fabric (bedrock support)' server runs Floodgate, so whitelist/op the
        prefixed form too, or Bedrock players are refused."""
        software = str(getattr(server, "software", "") or "").lower()
        return "." if software == "fabric-bedrock" else ""

    def act(self, name, action, payload):

        if action not in ACTIONS:
            raise ValueError(f"Unknown player action: {action}")

        if not isinstance(payload, dict):
            payload = {}

        server = self._server(name)
        state = self.controller.status(name)["state"]

        if state in {"STARTING", "STOPPING"}:
            raise RuntimeError(
                f"Server is {state.lower()}. Try again in a moment."
            )

        if state == "RUNNING":
            message = self._act_running(server, action, payload)
        else:
            message = self._act_stopped(server, action, payload)

        result = self.overview(name)
        result["message"] = message
        return result

    # -- running server ----------------------------------------------------

    def _console(self, name):
        process = self.controller.processes.get(name)

        if process is None or not process.running:
            raise RuntimeError(
                "This server is running, but HostStick is not attached to its "
                "console (it was started before the panel restarted). Restart "
                "the server from the panel and try again."
            )

        return process

    def _log_size(self, server):
        try:
            return (Path(server.directory) / "server.log").stat().st_size
        except OSError:
            return 0

    def _log_since(self, server, offset, wait=0.8):

        time.sleep(wait)

        try:
            with (Path(server.directory) / "server.log").open(
                "rb"
            ) as handle:
                handle.seek(offset)
                text = handle.read().decode("utf-8", errors="replace")
        except OSError:
            return ""

        lines = []

        for line in text.splitlines():
            cleaned = re.sub(
                r"^\[[0-9:]+\] \[[^\]]+\]: ",
                "",
                line,
            ).strip()

            if cleaned:
                lines.append(cleaned)

        return " ".join(lines[-2:])

    def _act_running(self, server, action, payload):

        process = self._console(server.name)

        if action == "whitelist_enabled":
            enabled = bool(payload.get("enabled"))
            command = "whitelist " + ("on" if enabled else "off")
            player = None

        elif action in {"ban_ip", "pardon_ip"}:
            ip = self._clean_ip(payload.get("ip"))

            if action == "ban_ip":
                reason = self._clean_reason(payload.get("reason"))
                command = f"ban-ip {ip}" + (f" {reason}" if reason else "")
            else:
                command = f"pardon-ip {ip}"

            player = ip

        else:
            player = self._clean_player(payload.get("player"))

            if action == "whitelist_add":
                command = f"whitelist add {player}"
            elif action == "whitelist_remove":
                command = f"whitelist remove {player}"
            elif action == "deop":
                command = f"deop {player}"
            elif action == "pardon":
                command = f"pardon {player}"
            elif action == "kick":
                reason = self._clean_reason(payload.get("reason"))
                command = f"kick {player}" + (f" {reason}" if reason else "")
            elif action == "ban":
                reason = self._clean_reason(payload.get("reason"))
                command = f"ban {player}" + (f" {reason}" if reason else "")
            else:  # op
                level = payload.get("level")

                if level not in (None, ""):
                    return self._op_with_level(server, player, level)

                command = f"op {player}"

        offset = self._log_size(server)
        process.send(command)

        # Floodgate Bedrock players join with a name prefix (default '.'), so
        # whitelist that form too or they are refused.
        if action == "whitelist_add":
            prefix = self._floodgate_prefix(server)
            if prefix and not player.startswith(prefix):
                process.send(f"whitelist add {prefix}{player}")

        reply = self._log_since(server, offset)

        return reply or f"Sent: {command}"

    def _op_with_level(self, server, player, level):
        """Operator with a specific permission level on a running server."""

        level = _int(level, 4)

        if level < 1 or level > 4:
            raise ValueError("Operator level must be between 1 and 4.")

        try:
            client = self.controller._management_client(server.name)

            try:
                client.call(
                    "minecraft:operators/add",
                    {
                        "add": [
                            {
                                "player": {"name": player},
                                "permissionLevel": level,
                                "bypassesPlayerLimit": False,
                            }
                        ]
                    },
                )
            finally:
                client.close()

            return f"Made {player} an operator (level {level})."

        except (MinecraftManagementError, OSError, TimeoutError, RuntimeError):
            # Older servers have no management API: fall back to plain /op
            process = self._console(server.name)
            offset = self._log_size(server)
            process.send(f"op {player}")

            return (
                self._log_since(server, offset)
                or f"Sent: op {player}"
            ) + " (permission level follows the server default on this version)"

    # -- stopped server ----------------------------------------------------

    def _act_stopped(self, server, action, payload):

        if action == "kick":
            raise RuntimeError("Players can only be kicked while the server is running.")

        if action == "whitelist_enabled":
            enabled = bool(payload.get("enabled"))
            self._set_property(server, "white-list", "true" if enabled else "false")
            return "Whitelist " + ("enabled." if enabled else "disabled.")

        if action in {"ban_ip", "pardon_ip"}:
            ip = self._clean_ip(payload.get("ip"))
            entries = self._read_list(server, "banned_ips")
            entries = [e for e in entries if e.get("ip") != ip]

            if action == "ban_ip":
                entries.append({
                    "ip": ip,
                    "created": time.strftime(BAN_TIME_FORMAT),
                    "source": "HostStick",
                    "expires": "forever",
                    "reason": self._clean_reason(payload.get("reason")) or DEFAULT_BAN_REASON,
                })
                self._write_list(server, "banned_ips", entries)
                return f"Banned IP {ip}."

            self._write_list(server, "banned_ips", entries)
            return f"Unbanned IP {ip}."

        player = self._clean_player(payload.get("player"))

        removals = {
            "whitelist_remove": ("whitelist", "Removed {p} from the whitelist."),
            "deop": ("ops", "{p} is no longer an operator."),
            "pardon": ("banned", "Unbanned {p}."),
        }

        if action in removals:
            key, text = removals[action]
            lowered = player.lower()
            entries = self._read_list(server, key)
            kept = [e for e in entries if str(e.get("name", "")).lower() != lowered]

            if len(kept) == len(entries):
                raise ValueError(f"{player} is not in that list.")

            self._write_list(server, key, kept)
            return text.format(p=player)

        canonical, player_uuid = self.resolve_player(server, player)
        lowered = canonical.lower()

        if action == "whitelist_add":
            entries = [
                e for e in self._read_list(server, "whitelist")
                if str(e.get("name", "")).lower() != lowered
            ]
            entries.append({"uuid": player_uuid, "name": canonical})
            # Floodgate prefixes Bedrock names (default '.'); whitelist it too.
            prefix = self._floodgate_prefix(server)
            if prefix and not canonical.startswith(prefix):
                bed = prefix + canonical
                if not any(
                    str(e.get("name", "")).lower() == bed.lower()
                    for e in entries
                ):
                    entries.append({"uuid": offline_uuid(bed), "name": bed})
            self._write_list(server, "whitelist", entries)
            return f"Added {canonical} to the whitelist."

        if action == "ban":
            entries = [
                e for e in self._read_list(server, "banned")
                if str(e.get("name", "")).lower() != lowered
            ]
            entries.append({
                "uuid": player_uuid,
                "name": canonical,
                "created": time.strftime(BAN_TIME_FORMAT),
                "source": "HostStick",
                "expires": "forever",
                "reason": self._clean_reason(payload.get("reason")) or DEFAULT_BAN_REASON,
            })
            self._write_list(server, "banned", entries)
            return f"Banned {canonical}."

        if action == "op":
            default_level = _int(self._properties(server).get("op-permission-level"), 4)
            level = _int(payload.get("level"), default_level)

            if level < 1 or level > 4:
                raise ValueError("Operator level must be between 1 and 4.")

            entries = [
                e for e in self._read_list(server, "ops")
                if str(e.get("name", "")).lower() != lowered
            ]
            entries.append({
                "uuid": player_uuid,
                "name": canonical,
                "level": level,
                "bypassesPlayerLimit": False,
            })
            self._write_list(server, "ops", entries)
            return f"{canonical} is now an operator (level {level})."

        raise ValueError(f"Unsupported action: {action}")


def _int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
