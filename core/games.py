"""
HostStick game registry
=======================

HostStick (the Minecraft edition) runs Minecraft: Java Edition servers.
This registry is the single place that describes the supported server
type, so the backend adapters and the panel both read from one source.

Fields
------
label            human name shown in the UI
summary          one-line description
launch           how the server is launched ("minecraft")
versions         whether the Versions/Installations library applies
mods             whether a Mods tab applies
tabs             panel tabs this game shows (order matters)
create_fields    fields the "new server" dialog asks for
settings         config fields shown on the Configuration tab
"""

GAME_TYPES = {

    "minecraft": {
        "label": "Minecraft",
        "summary": "Java Edition servers via Vanilla, Paper or Fabric.",
        "launch": "minecraft",
        "versions": True,
        "mods": True,
        "tabs": ["overview", "console", "files", "configuration",
                 "backups", "players", "logs", "mods"],
        "create_fields": ["software", "version"],
    },

}


def get_game(server_type):
    """Return the registry entry for a server type (or None)."""
    return GAME_TYPES.get(str(server_type or "").lower())


def known_types():
    return sorted(GAME_TYPES.keys())


def tabs_for(server_type):
    entry = get_game(server_type)
    if entry:
        return list(entry.get("tabs") or [])
    return ["overview", "console", "files", "configuration",
            "backups", "players", "logs"]


def label_for(server_type):
    entry = get_game(server_type)
    return entry.get("label") if entry else str(server_type)
