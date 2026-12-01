#!/usr/bin/env python3
"""Minecraft server settings: server.properties values and game rules.

The panel shows one generic list of "fields". Each field is either

* a *property*  - stored in server.properties (needs a restart, except a few
                  that can also be changed live through a console command), or
* a *gamerule*  - stored in the world. HostStick remembers the values you set
                  in server.json, applies them immediately when the server is
                  running and re-applies them every time it starts.

Game rule names changed in Minecraft 1.21.11 (doDaylightCycle became
advance_time, ...). Both spellings are mapped here and verified against the
command reports of 1.21.10, 1.21.11 and 26.3.
"""

import re
import threading
import time
from pathlib import Path

try:
    from .minecraft import MinecraftManager
    from .servers import normalize_memory_pair, parse_memory_mb
except ImportError:  # pragma: no cover
    from minecraft import MinecraftManager
    from servers import normalize_memory_pair, parse_memory_mb


# ---------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------

def parse_version(version):
    """Return a comparable tuple for a Minecraft version id."""

    text = str(version or "").strip()

    match = re.match(r"^(\d+)\.(\d+)(?:\.(\d+))?", text)

    if match:
        return (
            int(match.group(1)),
            int(match.group(2)),
            int(match.group(3) or 0),
        )

    # Snapshots such as 25w44a. 25w44a is the first with the new rule names.
    match = re.match(r"^(\d{2})w(\d{2})", text)

    if match:
        year, week = int(match.group(1)), int(match.group(2))

        if (year, week) >= (25, 44):
            return (1, 21, 11)

        if (year, week) >= (25, 37):
            return (1, 21, 9)

        return (1, 21, 0)

    return (9999, 0, 0)  # unknown = assume newest


NEW_RULE_NAMES_FROM = (1, 21, 11)


def uses_new_rule_names(version):
    return parse_version(version) >= NEW_RULE_NAMES_FROM


# ---------------------------------------------------------------------------
# Field definitions
# ---------------------------------------------------------------------------

# kind, key, type, label, description, default, extras
PROPERTY_FIELDS = [
    {
        "key": "motd",
        "property": "motd",
        "type": "text",
        "label": "Server message (MOTD)",
        "description": "Shown under the server name in the multiplayer list.",
        "default": "A Minecraft Server",
        "group": "General",
    },
    {
        "key": "max_players",
        "property": "max-players",
        "type": "int",
        "label": "Max players",
        "description": "How many players can be online at once.",
        "default": 20,
        "min": 1,
        "max": 1000,
        "group": "General",
    },
    {
        "key": "difficulty",
        "property": "difficulty",
        "type": "choice",
        "label": "Difficulty",
        "description": "Applies immediately while the server is running.",
        "default": "easy",
        "choices": ["peaceful", "easy", "normal", "hard"],
        "live_command": "difficulty {value}",
        "group": "General",
    },
    {
        "key": "gamemode",
        "property": "gamemode",
        "type": "choice",
        "label": "Default game mode",
        "description": "Game mode for players joining for the first time.",
        "default": "survival",
        "choices": ["survival", "creative", "adventure", "spectator"],
        "group": "General",
    },
    {
        "key": "force_gamemode",
        "property": "force-gamemode",
        "type": "bool",
        "label": "Force game mode",
        "description": "Reset players to the default game mode every time they join.",
        "default": False,
        "group": "General",
    },
    {
        "key": "view_distance",
        "property": "view-distance",
        "type": "int",
        "label": "Render distance",
        "description": "Chunks sent to each player. Lower is lighter on the server.",
        "default": 10,
        "min": 2,
        "max": 32,
        "unit": "chunks",
        "group": "World",
    },
    {
        "key": "simulation_distance",
        "property": "simulation-distance",
        "type": "int",
        "label": "Simulation distance",
        "description": "Chunks around players where mobs and crops are active.",
        "default": 10,
        "min": 3,
        "max": 32,
        "unit": "chunks",
        "min_version": (1, 18, 0),
        "group": "World",
    },
    {
        "key": "spawn_protection",
        "property": "spawn-protection",
        "type": "int",
        "label": "Spawn protection",
        "description": "Radius around spawn that only operators can edit. 0 turns it off.",
        "default": 0,
        "min": 0,
        "max": 29999984,
        "unit": "blocks",
        "group": "World",
    },
    {
        "key": "allow_flight",
        "property": "allow-flight",
        "type": "bool",
        "label": "Allow flight",
        "description": "Stops flying mods from being kicked for 'flying'.",
        "default": False,
        "group": "World",
    },
    {
        "key": "pvp_property",
        "property": "pvp",
        "type": "bool",
        "label": "PvP",
        "description": "Let players damage each other.",
        "default": True,
        "max_version": (1, 21, 8),
        "group": "Players",
    },
    {
        "key": "white_list",
        "property": "white-list",
        "type": "bool",
        "label": "Whitelist",
        "description": "Only whitelisted players can join. Manage names on the Players tab.",
        "default": False,
        "live_command": "whitelist {value}",
        "group": "Players",
    },
    {
        "key": "enforce_whitelist",
        "property": "enforce-whitelist",
        "type": "bool",
        "label": "Enforce whitelist",
        "description": "Kick players who are not on the whitelist as soon as it changes.",
        "default": False,
        "group": "Players",
    },
    {
        "key": "seed",
        "property": "level-seed",
        "type": "text",
        "label": "World seed",
        "description": "Used when the world is first created. Leave it empty "
                       "to let Minecraft choose one; the chosen seed then "
                       "shows up here.",
        "default": "",
        "group": "World",
    },
]

# logical key -> (legacy name, new name)
GAMERULE_FIELDS = [
    {
        "key": "players_sleeping_percentage",
        "names": ("playersSleepingPercentage", "players_sleeping_percentage"),
        "type": "int",
        "label": "Sleep percentage",
        "description": "Share of players that must sleep to skip the night. 100 = everyone, 0 = one player is enough.",
        "default": 100,
        "min": 0,
        "max": 100,
        "min_version": (1, 17, 0),
        "group": "Game rules",
    },
    {
        "key": "keep_inventory",
        "names": ("keepInventory", "keep_inventory"),
        "type": "bool",
        "label": "Keep inventory on death",
        "description": "Players keep their items and XP when they die.",
        "default": False,
        "group": "Game rules",
    },
    {
        "key": "mob_griefing",
        "names": ("mobGriefing", "mob_griefing"),
        "type": "bool",
        "label": "Mob griefing",
        "description": "Creepers, endermen and others can change blocks.",
        "default": True,
        "group": "Game rules",
    },
    {
        "key": "advance_time",
        "names": ("doDaylightCycle", "advance_time"),
        "type": "bool",
        "label": "Day / night cycle",
        "description": "Time of day moves forward.",
        "default": True,
        "group": "Game rules",
    },
    {
        "key": "advance_weather",
        "names": ("doWeatherCycle", "advance_weather"),
        "type": "bool",
        "label": "Weather cycle",
        "description": "Weather changes on its own.",
        "default": True,
        "group": "Game rules",
    },
    {
        "key": "spawn_mobs",
        "names": ("doMobSpawning", "spawn_mobs"),
        "type": "bool",
        "label": "Mob spawning",
        "description": "Mobs spawn naturally.",
        "default": True,
        "group": "Game rules",
    },
    {
        "key": "spawn_phantoms",
        "names": ("doInsomnia", "spawn_phantoms"),
        "type": "bool",
        "label": "Phantoms",
        "description": "Phantoms spawn when players have not slept.",
        "default": True,
        "min_version": (1, 15, 0),
        "group": "Game rules",
    },
    {
        "key": "natural_regeneration",
        "names": ("naturalRegeneration", "natural_health_regeneration"),
        "type": "bool",
        "label": "Natural regeneration",
        "description": "Players heal when their hunger bar is full.",
        "default": True,
        "group": "Game rules",
    },
    {
        "key": "immediate_respawn",
        "names": ("doImmediateRespawn", "immediate_respawn"),
        "type": "bool",
        "label": "Immediate respawn",
        "description": "Skip the death screen.",
        "default": False,
        "min_version": (1, 15, 0),
        "group": "Game rules",
    },
    {
        "key": "fall_damage",
        "names": ("fallDamage", "fall_damage"),
        "type": "bool",
        "label": "Fall damage",
        "description": "Players take damage from falling.",
        "default": True,
        "group": "Game rules",
    },
    {
        "key": "fire_damage",
        "names": ("fireDamage", "fire_damage"),
        "type": "bool",
        "label": "Fire damage",
        "description": "Players take damage from fire and lava.",
        "default": True,
        "group": "Game rules",
    },
    {
        "key": "show_death_messages",
        "names": ("showDeathMessages", "show_death_messages"),
        "type": "bool",
        "label": "Death messages",
        "description": "Announce deaths in chat.",
        "default": True,
        "group": "Game rules",
    },
    {
        "key": "announce_advancements",
        "names": ("announceAdvancements", "show_advancement_messages"),
        "type": "bool",
        "label": "Advancement messages",
        "description": "Announce advancements in chat.",
        "default": True,
        "min_version": (1, 12, 0),
        "group": "Game rules",
    },
    {
        "key": "random_tick_speed",
        "names": ("randomTickSpeed", "random_tick_speed"),
        "type": "int",
        "label": "Random tick speed",
        "description": "How fast crops grow and leaves decay. Default 3.",
        "default": 3,
        "min": 0,
        "max": 4096,
        "min_version": (1, 8, 0),
        "group": "Game rules",
    },
    {
        "key": "pvp",
        "names": ("pvp", "pvp"),
        "type": "bool",
        "label": "PvP",
        "description": "Let players damage each other.",
        "default": True,
        "min_version": (1, 21, 9),
        "group": "Players",
    },
]


def _available(field, version):
    parsed = parse_version(version)

    if "min_version" in field and parsed < field["min_version"]:
        return False

    if "max_version" in field and parsed > field["max_version"]:
        return False

    return True


def gamerule_name(field, version):
    legacy, new = field["names"]
    return new if uses_new_rule_names(version) else legacy


def fields_for_version(version):
    props = [dict(f, kind="property") for f in PROPERTY_FIELDS if _available(f, version)]
    rules = [dict(f, kind="gamerule") for f in GAMERULE_FIELDS if _available(f, version)]
    return props, rules


def find_field(key, version):
    props, rules = fields_for_version(version)

    for field in props + rules:
        if field["key"] == key:
            return field

    return None


# ---------------------------------------------------------------------------
# Value conversion
# ---------------------------------------------------------------------------

def _to_bool(value):
    if isinstance(value, bool):
        return value

    return str(value).strip().lower() in {"true", "1", "yes", "on"}


def coerce(field, value):
    """Validate a value from the panel and return it in its proper type."""

    kind = field["type"]
    label = field["label"]

    if kind == "bool":
        return _to_bool(value)

    if kind == "int":
        try:
            number = int(str(value).strip())
        except (TypeError, ValueError):
            raise ValueError(f"{label} must be a whole number.")

        if number < field.get("min", -(2 ** 31)):
            raise ValueError(f"{label} cannot be lower than {field['min']}.")

        if number > field.get("max", 2 ** 31 - 1):
            raise ValueError(f"{label} cannot be higher than {field['max']}.")

        return number

    if kind == "choice":
        text = str(value).strip().lower()

        if text not in field["choices"]:
            raise ValueError(
                f"{label} must be one of: " + ", ".join(field["choices"]) + "."
            )

        return text

    text = str(value).replace("\r", " ").replace("\n", " ").strip()

    if len(text) > 200:
        raise ValueError(f"{label} is too long (200 characters maximum).")

    return text


def _from_property(field, raw):
    if raw is None or raw == "":
        return field["default"]

    kind = field["type"]

    if kind == "bool":
        return _to_bool(raw)

    if kind == "int":
        try:
            return int(raw)
        except ValueError:
            return field["default"]

    if kind == "choice":
        value = str(raw).strip().lower()
        return value if value in field["choices"] else field["default"]

    return raw


def _to_property(value):
    if isinstance(value, bool):
        return "true" if value else "false"

    return str(value)


def _command_value(value):
    if isinstance(value, bool):
        return "true" if value else "false"

    return str(value)


# ---------------------------------------------------------------------------
# Manager
# ---------------------------------------------------------------------------

def _nbt_payload(tag, data, i):
    """Read one NBT payload starting at ``i``; returns (value, next_index)."""
    import struct

    if tag == 1:
        return struct.unpack_from(">b", data, i)[0], i + 1
    if tag == 2:
        return struct.unpack_from(">h", data, i)[0], i + 2
    if tag == 3:
        return struct.unpack_from(">i", data, i)[0], i + 4
    if tag == 4:
        return struct.unpack_from(">q", data, i)[0], i + 8
    if tag == 5:
        return struct.unpack_from(">f", data, i)[0], i + 4
    if tag == 6:
        return struct.unpack_from(">d", data, i)[0], i + 8
    if tag == 7:
        n = struct.unpack_from(">i", data, i)[0]
        i += 4
        return data[i:i + n], i + n
    if tag == 8:
        n = struct.unpack_from(">H", data, i)[0]
        i += 2
        return data[i:i + n].decode("utf-8", "replace"), i + n
    if tag == 9:
        item_tag = data[i]
        i += 1
        n = struct.unpack_from(">i", data, i)[0]
        i += 4
        items = []
        for _ in range(max(0, n)):
            value, i = _nbt_payload(item_tag, data, i)
            items.append(value)
        return items, i
    if tag == 10:
        result = {}
        while True:
            child = data[i]
            i += 1
            if child == 0:
                break
            n = struct.unpack_from(">H", data, i)[0]
            i += 2
            name = data[i:i + n].decode("utf-8", "replace")
            i += n
            value, i = _nbt_payload(child, data, i)
            result[name] = value
        return result, i
    if tag == 11:
        n = struct.unpack_from(">i", data, i)[0]
        i += 4
        return [
            struct.unpack_from(">i", data, i + 4 * k)[0] for k in range(n)
        ], i + 4 * n
    if tag == 12:
        n = struct.unpack_from(">i", data, i)[0]
        i += 4
        return [
            struct.unpack_from(">q", data, i + 8 * k)[0] for k in range(n)
        ], i + 8 * n

    raise ValueError("Unsupported NBT tag: %s" % tag)


def read_level_seed(directory):
    """Return the world seed stored in ``world/level.dat``, or None.

    Minecraft only writes the seed into level.dat, not into
    server.properties, so this is how we show the seed that was picked
    when the world was first created.
    """
    import gzip
    import struct

    path = Path(directory) / "world" / "level.dat"

    if not path.exists():
        return None

    try:
        raw = gzip.decompress(path.read_bytes())
    except OSError:
        return None

    try:
        tag = raw[0]
        i = 1
        n = struct.unpack_from(">H", raw, i)[0]
        i += 2 + n
        root, _ = _nbt_payload(tag, raw, i)
    except (ValueError, struct.error, IndexError):
        return None

    if not isinstance(root, dict):
        return None

    data = root.get("Data") or {}
    if not isinstance(data, dict):
        return None

    worldgen = data.get("WorldGenSettings")
    if isinstance(worldgen, dict) and "seed" in worldgen:
        return str(worldgen["seed"])

    if "RandomSeed" in data:
        return str(data["RandomSeed"])

    return None


class MinecraftSettings:

    def __init__(self, server_manager, controller):
        self.servers = server_manager
        self.controller = controller

    # -- helpers ---------------------------------------------------------

    def _server(self, name):
        server = self.servers.load_server(name)

        if server.server_type != "minecraft":
            raise ValueError("These settings are only available for Minecraft servers.")

        return server

    def _properties_file(self, server):
        return Path(server.directory) / "server.properties"

    def _send(self, name, command):
        process = self.controller.processes.get(name)

        if process is None or not process.running:
            return False

        process.send(command)
        return True

    # -- reading ---------------------------------------------------------

    def get_settings(self, name):

        server = self._server(name)
        status = self.controller.status(name)
        running = status["state"] == "RUNNING"

        properties = MinecraftManager._read_properties(
            self._properties_file(server)
        )

        prop_fields, rule_fields = fields_for_version(server.version)

        fields = []

        for field in prop_fields:
            item = dict(field)
            item.pop("min_version", None)
            item.pop("max_version", None)
            item["value"] = _from_property(
                field,
                properties.get(field["property"]),
            )
            item["live"] = bool(field.get("live_command"))

            # The world seed lives in level.dat once a world exists.
            # Show it when server.properties has no explicit seed.
            if field["key"] == "seed":
                raw_seed = str(properties.get("level-seed") or "").strip()
                if raw_seed:
                    item["value"] = raw_seed
                else:
                    generated = read_level_seed(server.directory)
                    if generated:
                        item["value"] = generated
                        item["generated"] = True

            fields.append(item)

        for field in rule_fields:
            item = dict(field)
            item.pop("min_version", None)
            item.pop("max_version", None)
            item.pop("names", None)
            item["value"] = server.gamerules.get(field["key"], field["default"])
            item["customised"] = field["key"] in server.gamerules
            item["live"] = True
            fields.append(item)

        return {
            "name": server.name,
            "version": server.version,
            "running": running,
            "state": status["state"],
            "fields": fields,
            "general": {
                "memory_min_mb": _mb(server.memory_min),
                "memory_max_mb": _mb(server.memory_max),
                "include_in_restart": bool(server.include_in_restart),
                "enabled": bool(server.enabled),
            },
        }

    # -- writing ---------------------------------------------------------

    def update_settings(self, name, changes):
        """Apply a dict of {field key: value} plus an optional 'general' dict."""

        if not isinstance(changes, dict):
            raise ValueError("Settings must be a JSON object.")

        server = self._server(name)
        status = self.controller.status(name)
        running = status["state"] == "RUNNING"

        values = changes.get("values", {})
        general = changes.get("general", {})

        if not isinstance(values, dict) or not isinstance(general, dict):
            raise ValueError("Invalid settings payload.")

        # ---- validate everything first (all or nothing) -----------------
        property_changes = {}
        rule_changes = {}
        live_commands = []
        restart_required = []

        for key, raw in values.items():
            field = find_field(key, server.version)

            if field is None:
                raise ValueError(f"Unknown or unsupported setting: {key}")

            value = coerce(field, raw)

            if field["kind"] == "property":
                property_changes[key] = (field, value)
            else:
                rule_changes[key] = (field, value)

        new_min = server.memory_min
        new_max = server.memory_max

        if "memory_min_mb" in general or "memory_max_mb" in general:
            new_min, new_max = normalize_memory_pair(
                general.get("memory_min_mb", server.memory_min),
                general.get("memory_max_mb", server.memory_max),
            )

        # ---- properties --------------------------------------------------
        if property_changes:

            payload = {}

            for key, (field, value) in property_changes.items():
                payload[field["property"]] = _to_property(value)

            MinecraftManager._write_properties(
                self._properties_file(server),
                payload,
            )

            for key, (field, value) in property_changes.items():

                if not running:
                    continue

                template = field.get("live_command")

                if template and field["type"] != "bool":
                    live_commands.append(
                        template.format(value=_command_value(value))
                    )
                elif template and key == "white_list":
                    live_commands.append(
                        template.format(value="on" if value else "off")
                    )
                else:
                    restart_required.append(field["label"])

        # ---- game rules --------------------------------------------------
        dirty = False

        if rule_changes:
            dirty = True

            for key, (field, value) in rule_changes.items():
                server.gamerules[key] = value

                if running:
                    live_commands.append(
                        "gamerule "
                        + gamerule_name(field, server.version)
                        + " "
                        + _command_value(value)
                    )

        # ---- general (stored in server.json) ----------------------------
        if new_min != server.memory_min or new_max != server.memory_max:
            server.memory_min = new_min
            server.memory_max = new_max
            dirty = True

            if running:
                restart_required.append("Memory")

        if "include_in_restart" in general:
            server.include_in_restart = bool(general["include_in_restart"])
            dirty = True

        if dirty:
            self.servers.save_server(server)

        sent = []

        for command in live_commands:
            try:
                if self._send(name, command):
                    sent.append(command)
                else:
                    restart_required.append(command.split()[0])
            except RuntimeError:
                restart_required.append(command.split()[0])

        return {
            "success": True,
            "applied_live": sent,
            "restart_required": sorted(set(restart_required)),
        }

    # -- startup hook ------------------------------------------------------

    def apply_gamerules(self, name, process):
        """Send every stored game rule to a freshly started server."""

        server = self.servers.load_server(name)

        if server.server_type != "minecraft" or not server.gamerules:
            return 0

        count = 0

        for key, value in server.gamerules.items():
            field = find_field(key, server.version)

            if field is None or field["kind"] != "gamerule":
                continue

            try:
                process.send(
                    "gamerule "
                    + gamerule_name(field, server.version)
                    + " "
                    + _command_value(value)
                )
                count += 1
            except RuntimeError:
                break

            time.sleep(0.05)

        return count

    def apply_gamerules_when_ready(self, name, process, log_file, timeout=600):
        """Background helper: wait for 'Done (' in the log, then apply rules."""

        def worker():
            deadline = time.time() + timeout
            log_path = Path(log_file)

            while time.time() < deadline and process.running:
                try:
                    text = log_path.read_text(
                        encoding="utf-8",
                        errors="replace",
                    )
                except OSError:
                    text = ""

                if "Done (" in text:
                    try:
                        self.apply_gamerules(name, process)
                    except Exception:
                        pass
                    return

                time.sleep(1.0)

        thread = threading.Thread(
            target=worker,
            name=f"gamerules-{name}",
            daemon=True,
        )
        thread.start()

        return thread


def _mb(value):
    try:
        return parse_memory_mb(value)
    except Exception:
        return 0
