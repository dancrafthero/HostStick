"""
Player lists for downloaded game servers
========================================

Minecraft has a management protocol; most dedicated servers instead keep
their whitelist / admin / ban lists in a plain file. Each registry entry
can describe those files::

    "player_lists": [
        {"key": "whitelist", "label": "Whitelist",
         "file": "DoNotStarveTogether/Cluster_1/whitelist.txt",
         "format": "lines"},
        {"key": "admins", "label": "Admins",
         "file": "server-adminlist.json", "format": "json"},
    ]

Supported formats
-----------------
lines       one entry per line (# comments and blank lines ignored)
json        a JSON array of strings
ini_value   a single key in a config file, stored as a delimited string
            (used for workshop mod lists held inside a game's .ini)

Everything is read/written as-is so we never clobber unrelated content.
"""

import json
from pathlib import Path

from core.gameconfig import read_file, resolve, write_file


def _entry_text(value):
    """Normalise a stored entry (string or object) to a string."""
    if isinstance(value, dict):
        for key in ("name", "value", "id", "steamID"):
            if value.get(key):
                return str(value[key])
        return ""
    return str(value or "")


class PlayerListManager:
    def __init__(self, server_manager, controller,
                 spec_key="player_lists", noun="player lists"):
        self.servers = server_manager
        self.controller = controller
        self.spec_key = spec_key
        self.noun = noun

    # -- helpers -----------------------------------------------------------

    def _server(self, name):
        server = self.servers.load_server(name)
        entry = self._entry(server)
        if not entry.get(self.spec_key):
            raise ValueError(
                f"{self.noun.capitalize()} are not available for "
                f"'{server.server_type}' servers."
            )
        return server, entry

    @staticmethod
    def _entry(server):
        try:
            from core.games import get_game
        except ImportError:
            from games import get_game
        return get_game(server.server_type) or {}

    @staticmethod
    def _specs(entry, spec_key="player_lists"):
        return [
            spec for spec in (entry.get(spec_key) or [])
            if spec.get("file")
        ]

    def _find_spec(self, entry, key):
        for spec in self._specs(entry, self.spec_key):
            if spec.get("key") == key:
                return spec
        return None

    @staticmethod
    def _values(server):
        values = dict(server.extra or {})
        values["port"] = server.port
        values["dir"] = server.directory
        return values

    def _path(self, server, spec):
        rel = resolve(str(spec["file"]), self._values(server))
        return Path(server.directory) / rel

    # -- read / write ------------------------------------------------------

    @staticmethod
    def _read(path, fmt, spec=None):
        spec = spec or {}

        if fmt == "ini_value":
            key = spec.get("ini_key") or spec.get("key")
            sep = spec.get("sep") or ","
            values = read_file(path, "ini")
            raw = values.get(key, "")
            return [e.strip() for e in str(raw).split(sep) if e.strip()]

        if not path.exists():
            return []
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []

        if fmt == "json":
            try:
                data = json.loads(text or "[]")
            except ValueError:
                return []
            if not isinstance(data, list):
                return []
            return [e for e in (_entry_text(x) for x in data) if e]

        entries = []
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            entries.append(line)
        return entries

    @staticmethod
    def _write(path, fmt, entries, spec=None):
        spec = spec or {}

        if fmt == "ini_value":
            key = spec.get("ini_key") or spec.get("key")
            sep = spec.get("sep") or ","
            write_file(
                path,
                "ini",
                {key: sep.join(entries)},
                section=spec.get("section"),
            )
            return

        path.parent.mkdir(parents=True, exist_ok=True)
        if fmt == "json":
            path.write_text(
                json.dumps(entries, indent=2) + "\n", encoding="utf-8"
            )
        else:
            body = "\n".join(entries)
            path.write_text(body + ("\n" if body else ""), encoding="utf-8")

    # -- public ------------------------------------------------------------

    def overview(self, name):
        server, entry = self._server(name)
        state = self.controller.status(name)["state"]

        lists = []
        for spec in self._specs(entry, self.spec_key):
            fmt = spec.get("format") or "lines"
            lists.append({
                "key": spec.get("key"),
                "label": spec.get("label") or spec.get("key"),
                "help": spec.get("help") or "",
                "format": fmt,
                "entries": self._read(self._path(server, spec), fmt, spec),
            })

        return {
            "name": name,
            "state": state,
            "running": state == "RUNNING",
            "lists": lists,
        }

    def act(self, name, data):
        if not isinstance(data, dict):
            raise ValueError("Request body must be a JSON object.")

        server, entry = self._server(name)
        spec = self._find_spec(entry, str(data.get("list", "")).strip())
        if spec is None:
            raise ValueError("Unknown list.")

        action = str(data.get("action", "")).strip().lower()
        value = str(data.get("value", "")).strip()

        if action not in ("add", "remove"):
            raise ValueError("Unknown action.")
        if not value:
            raise ValueError("A name or id is required.")
        if len(value) > 100:
            raise ValueError("Value is too long.")

        fmt = spec.get("format") or "lines"
        path = self._path(server, spec)
        entries = self._read(path, fmt, spec)

        if action == "add":
            if any(e.lower() == value.lower() for e in entries):
                raise ValueError(f"'{value}' is already in this list.")
            entries.append(value)
        else:
            keeper = [e for e in entries if e.lower() != value.lower()]
            if len(keeper) == len(entries):
                raise ValueError(f"'{value}' is not in this list.")
            entries = keeper

        self._write(path, fmt, entries, spec)

        return {
            "success": True,
            "list": spec.get("key"),
            "action": action,
            "entries": entries,
        }
