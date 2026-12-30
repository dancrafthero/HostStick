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
    # -- General ----------------------------------------------------------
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
        "key": "hardcore",
        "property": "hardcore",
        "type": "bool",
        "label": "Hardcore mode",
        "description": "Players become spectators when they die.",
        "default": False,
        "min_version": (1, 9, 0),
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
    # -- World ------------------------------------------------------------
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
        "key": "level_type",
        "property": "level-type",
        "type": "choice",
        "label": "World type",
        "description": "Terrain generator for a new world. Only applies when the world is first created.",
        "default": "minecraft:normal",
        "choices": [
            "minecraft:normal",
            "minecraft:flat",
            "minecraft:large_biomes",
            "minecraft:amplified",
            "minecraft:single_biome_surface",
        ],
        "labels": {
            "minecraft:normal": "Default (normal)",
            "minecraft:flat": "Superflat",
            "minecraft:large_biomes": "Large biomes",
            "minecraft:amplified": "Amplified",
            "minecraft:single_biome_surface": "Single biome",
        },
        "group": "World",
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
        "wide": True,
        "group": "World",
    },
    {
        "key": "allow_nether",
        "property": "allow-nether",
        "type": "bool",
        "label": "Allow the Nether",
        "description": "Players can build and use Nether portals. Replaced by a game rule from 1.21.9.",
        "default": True,
        "max_version": (1, 21, 8),
        "group": "World",
    },
    {
        "key": "generate_structures",
        "property": "generate-structures",
        "type": "bool",
        "label": "Generate structures",
        "description": "Villages, temples and other structures appear.",
        "default": True,
        "group": "World",
    },
    # -- Players ----------------------------------------------------------
    {
        "key": "pvp_property",
        "property": "pvp",
        "type": "bool",
        "label": "PvP",
        "description": "Let players damage each other. Replaced by a game rule from 1.21.9.",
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
        "key": "online_mode",
        "property": "online-mode",
        "type": "bool",
        "label": "Online mode",
        "description": "Verify players with Mojang. Turn off only for cracked or proxy setups.",
        "default": True,
        "group": "Players",
    },
    {
        "key": "hide_online_players",
        "property": "hide-online-players",
        "type": "bool",
        "label": "Hide online players",
        "description": "Do not list online players on the multiplayer screen.",
        "default": False,
        "min_version": (1, 19, 0),
        "group": "Players",
    },
    {
        "key": "enforce_secure_profile",
        "property": "enforce-secure-profile",
        "type": "bool",
        "label": "Enforce secure profiles",
        "description": "Require Mojang-signed chat profiles.",
        "default": True,
        "min_version": (1, 19, 0),
        "group": "Players",
    },
    {
        "key": "prevent_proxy_connections",
        "property": "prevent-proxy-connections",
        "type": "bool",
        "label": "Prevent proxy connections",
        "description": "Reject players whose IP does not match their Mojang session.",
        "default": False,
        "group": "Players",
    },
    # -- Network ----------------------------------------------------------
    {
        "key": "network_compression_threshold",
        "property": "network-compression-threshold",
        "type": "int",
        "label": "Compression threshold",
        "description": "Compress packets larger than this many bytes. -1 disables it.",
        "default": 256,
        "min": -1,
        "max": 65535,
        "group": "Network",
    },
    {
        "key": "max_tick_time",
        "property": "max-tick-time",
        "type": "int",
        "label": "Watchdog timeout",
        "description": "Stop the server if a single tick takes longer than this. -1 disables it.",
        "default": 60000,
        "min": -1,
        "max": 2147483647,
        "unit": "ms",
        "min_version": (1, 8, 0),
        "group": "Network",
    },
    {
        "key": "enable_status",
        "property": "enable-status",
        "type": "bool",
        "label": "Show in server list",
        "description": "Answer the multiplayer server-list ping.",
        "default": True,
        "min_version": (1, 16, 0),
        "group": "Network",
    },
    {
        "key": "entity_broadcast_range_percentage",
        "property": "entity-broadcast-range-percentage",
        "type": "int",
        "label": "Entity broadcast range",
        "description": "How far entities are sent to players, as a percentage.",
        "default": 100,
        "min": 10,
        "max": 1000,
        "unit": "%",
        "min_version": (1, 18, 0),
        "group": "Network",
    },
    # -- Advanced ---------------------------------------------------------
    {
        "key": "sync_chunk_writes",
        "property": "sync-chunk-writes",
        "type": "bool",
        "label": "Sync chunk writes",
        "description": "Flush chunks to disk immediately. Turn off for faster saving.",
        "default": True,
        "min_version": (1, 13, 0),
        "group": "Advanced",
    },
    {
        "key": "enable_command_block",
        "property": "enable-command-block",
        "type": "bool",
        "label": "Enable command blocks",
        "description": "Allow command blocks to run. Replaced by a game rule from 1.21.9.",
        "default": False,
        "max_version": (1, 21, 8),
        "group": "Advanced",
    },
    {
        "key": "enable_query",
        "property": "enable-query",
        "type": "bool",
        "label": "Enable query",
        "description": "Answer GameSpy server-info queries.",
        "default": False,
        "group": "Advanced",
    },
]

# logical key -> (legacy name, new name)
GAMERULE_FIELDS = [
    # -- Time and weather -------------------------------------------------
    {
        "key": "advance_time",
        "names": ("doDaylightCycle", "advance_time"),
        "type": "bool",
        "label": "Day / night cycle",
        "description": "Time of day moves forward.",
        "default": True,
        "group": "Time and weather",
    },
    {
        "key": "advance_weather",
        "names": ("doWeatherCycle", "advance_weather"),
        "type": "bool",
        "label": "Weather cycle",
        "description": "Weather changes on its own.",
        "default": True,
        "group": "Time and weather",
    },
    # -- Mobs -------------------------------------------------------------
    {
        "key": "spawn_mobs",
        "names": ("doMobSpawning", "spawn_mobs"),
        "type": "bool",
        "label": "Mob spawning",
        "description": "Mobs spawn naturally. Spawners and structures still work.",
        "default": True,
        "group": "Mobs",
    },
    {
        "key": "spawn_monsters",
        "names": ("spawnMonsters", "spawn_monsters"),
        "type": "bool",
        "label": "Spawn monsters",
        "description": "Hostile monsters spawn naturally.",
        "default": True,
        "min_version": (1, 21, 9),
        "group": "Mobs",
    },
    {
        "key": "mob_griefing",
        "names": ("mobGriefing", "mob_griefing"),
        "type": "bool",
        "label": "Mob griefing",
        "description": "Creepers, endermen and others can change blocks.",
        "default": True,
        "group": "Mobs",
    },
    {
        "key": "mob_drops",
        "names": ("doMobLoot", "mob_drops"),
        "type": "bool",
        "label": "Mob drops",
        "description": "Mobs drop items and experience.",
        "default": True,
        "group": "Mobs",
    },
    {
        "key": "spawn_phantoms",
        "names": ("doInsomnia", "spawn_phantoms"),
        "type": "bool",
        "label": "Phantoms",
        "description": "Phantoms spawn when players have not slept.",
        "default": True,
        "min_version": (1, 15, 0),
        "group": "Mobs",
    },
    {
        "key": "spawn_wardens",
        "names": ("doWardenSpawning", "spawn_wardens"),
        "type": "bool",
        "label": "Wardens",
        "description": "Wardens can spawn in the deep dark.",
        "default": True,
        "min_version": (1, 19, 0),
        "group": "Mobs",
    },
    {
        "key": "spawn_patrols",
        "names": ("doPatrolSpawning", "spawn_patrols"),
        "type": "bool",
        "label": "Pillager patrols",
        "description": "Pillager patrols spawn in the world.",
        "default": True,
        "min_version": (1, 13, 0),
        "group": "Mobs",
    },
    {
        "key": "spawn_wandering_traders",
        "names": ("doTraderSpawning", "spawn_wandering_traders"),
        "type": "bool",
        "label": "Wandering traders",
        "description": "Wandering traders and their llamas spawn.",
        "default": True,
        "min_version": (1, 14, 0),
        "group": "Mobs",
    },
    {
        "key": "universal_anger",
        "names": ("universalAnger", "universal_anger"),
        "type": "bool",
        "label": "Universal anger",
        "description": "Angered neutral mobs attack any player, not just the one who hit them.",
        "default": False,
        "min_version": (1, 16, 0),
        "group": "Mobs",
    },
    {
        "key": "forgive_dead_players",
        "names": ("forgiveDeadPlayers", "forgive_dead_players"),
        "type": "bool",
        "label": "Forgive dead players",
        "description": "Angered neutral mobs calm down when their target dies.",
        "default": True,
        "min_version": (1, 16, 0),
        "group": "Mobs",
    },
    {
        "key": "max_entity_cramming",
        "names": ("maxEntityCramming", "max_entity_cramming"),
        "type": "int",
        "label": "Entity cramming limit",
        "description": "Mobs sharing one block take damage past this number. 0 turns it off.",
        "default": 24,
        "min": 0,
        "max": 4096,
        "group": "Mobs",
    },
    # -- Player survival --------------------------------------------------
    {
        "key": "keep_inventory",
        "names": ("keepInventory", "keep_inventory"),
        "type": "bool",
        "label": "Keep inventory on death",
        "description": "Players keep their items and XP when they die.",
        "default": False,
        "group": "Player survival",
    },
    {
        "key": "natural_regeneration",
        "names": ("naturalRegeneration", "natural_health_regeneration"),
        "type": "bool",
        "label": "Natural regeneration",
        "description": "Players heal when their hunger bar is full.",
        "default": True,
        "group": "Player survival",
    },
    {
        "key": "immediate_respawn",
        "names": ("doImmediateRespawn", "immediate_respawn"),
        "type": "bool",
        "label": "Immediate respawn",
        "description": "Skip the death screen.",
        "default": False,
        "min_version": (1, 15, 0),
        "group": "Player survival",
    },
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
        "group": "Player survival",
    },
    {
        "key": "respawn_radius",
        "names": ("spawnRadius", "respawn_radius"),
        "type": "int",
        "label": "Respawn radius",
        "description": "How far from world spawn new and respawning players can appear.",
        "default": 10,
        "min": 0,
        "max": 1000,
        "unit": "blocks",
        "group": "Player survival",
    },
    {
        "key": "fall_damage",
        "names": ("fallDamage", "fall_damage"),
        "type": "bool",
        "label": "Fall damage",
        "description": "Players take damage from falling.",
        "default": True,
        "group": "Player survival",
    },
    {
        "key": "fire_damage",
        "names": ("fireDamage", "fire_damage"),
        "type": "bool",
        "label": "Fire damage",
        "description": "Players take damage from fire and lava.",
        "default": True,
        "group": "Player survival",
    },
    {
        "key": "drowning_damage",
        "names": ("drowningDamage", "drowning_damage"),
        "type": "bool",
        "label": "Drowning damage",
        "description": "Players take damage from drowning.",
        "default": True,
        "group": "Player survival",
    },
    {
        "key": "freeze_damage",
        "names": ("freezeDamage", "freeze_damage"),
        "type": "bool",
        "label": "Freeze damage",
        "description": "Players take damage from freezing.",
        "default": True,
        "min_version": (1, 17, 0),
        "group": "Player survival",
    },
    {
        "key": "ender_pearls_vanish_on_death",
        "names": ("enderPearlsVanishOnDeath", "ender_pearls_vanish_on_death"),
        "type": "bool",
        "label": "Ender pearls vanish on death",
        "description": "Thrown ender pearls disappear when the thrower dies.",
        "default": True,
        "min_version": (1, 19, 0),
        "group": "Player survival",
    },
    # -- Blocks and drops -------------------------------------------------
    {
        "key": "block_drops",
        "names": ("doTileDrops", "block_drops"),
        "type": "bool",
        "label": "Block drops",
        "description": "Blocks drop items when broken.",
        "default": True,
        "group": "Blocks and drops",
    },
    {
        "key": "entity_drops",
        "names": ("doEntityDrops", "entity_drops"),
        "type": "bool",
        "label": "Entity drops",
        "description": "Non-mob entities drop their items.",
        "default": True,
        "group": "Blocks and drops",
    },
    {
        "key": "do_fire_tick",
        "names": ("doFireTick", "doFireTick"),
        "type": "bool",
        "label": "Fire spreads",
        "description": "Fire spreads and burns out. Replaced by 'Fire spread radius' from 1.21.11.",
        "default": True,
        "max_version": (1, 21, 10),
        "group": "Blocks and drops",
    },
    {
        "key": "fire_spread_radius_around_player",
        "names": ("fire_spread_radius_around_player", "fire_spread_radius_around_player"),
        "type": "int",
        "label": "Fire spread radius",
        "description": "How far from players fire can spread. 0 turns spread off, -1 removes the limit.",
        "default": 128,
        "min": -1,
        "max": 2048,
        "min_version": (1, 21, 11),
        "group": "Blocks and drops",
    },
    {
        "key": "tnt_explodes",
        "names": ("tntExplodes", "tnt_explodes"),
        "type": "bool",
        "label": "TNT explodes",
        "description": "TNT explodes when lit.",
        "default": True,
        "min_version": (1, 21, 2),
        "group": "Blocks and drops",
    },
    {
        "key": "spread_vines",
        "names": ("doVinesSpread", "spread_vines"),
        "type": "bool",
        "label": "Vines spread",
        "description": "Vines and other spreadable blocks grow.",
        "default": True,
        "min_version": (1, 19, 4),
        "group": "Blocks and drops",
    },
    {
        "key": "lava_source_conversion",
        "names": ("lavaSourceConversion", "lava_source_conversion"),
        "type": "bool",
        "label": "Lava converts to source",
        "description": "Flowing lava can create new lava source blocks.",
        "default": False,
        "min_version": (1, 16, 0),
        "group": "Blocks and drops",
    },
    {
        "key": "water_source_conversion",
        "names": ("waterSourceConversion", "water_source_conversion"),
        "type": "bool",
        "label": "Water converts to source",
        "description": "Flowing water can create new water source blocks.",
        "default": True,
        "min_version": (1, 16, 0),
        "group": "Blocks and drops",
    },
    {
        "key": "mob_explosion_drop_decay",
        "names": ("mobExplosionDropDecay", "mob_explosion_drop_decay"),
        "type": "bool",
        "label": "Mob explosion decay",
        "description": "In mob explosions, some blocks do not drop their loot.",
        "default": True,
        "min_version": (1, 19, 3),
        "group": "Blocks and drops",
    },
    {
        "key": "tnt_explosion_drop_decay",
        "names": ("tntExplosionDropDecay", "tnt_explosion_drop_decay"),
        "type": "bool",
        "label": "TNT explosion decay",
        "description": "In TNT explosions, some blocks do not drop their loot.",
        "default": False,
        "min_version": (1, 19, 3),
        "group": "Blocks and drops",
    },
    {
        "key": "block_explosion_drop_decay",
        "names": ("blockExplosionDropDecay", "block_explosion_drop_decay"),
        "type": "bool",
        "label": "Block explosion decay",
        "description": "In block explosions, some blocks do not drop their loot.",
        "default": True,
        "min_version": (1, 19, 3),
        "group": "Blocks and drops",
    },
    {
        "key": "projectiles_can_break_blocks",
        "names": ("projectilesCanBreakBlocks", "projectiles_can_break_blocks"),
        "type": "bool",
        "label": "Projectiles break blocks",
        "description": "Arrows and other projectiles can break breakable blocks.",
        "default": True,
        "min_version": (1, 20, 2),
        "group": "Blocks and drops",
    },
    {
        "key": "max_snow_accumulation_height",
        "names": ("snowAccumulationHeight", "max_snow_accumulation_height"),
        "type": "int",
        "label": "Snow accumulation height",
        "description": "Maximum layers of snow that build up. 0 turns it off.",
        "default": 1,
        "min": 0,
        "max": 8,
        "min_version": (1, 17, 0),
        "group": "Blocks and drops",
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
        "group": "Blocks and drops",
    },
    # -- Building and commands -------------------------------------------
    {
        "key": "command_blocks_work",
        "names": ("commandBlocksEnabled", "command_blocks_work"),
        "type": "bool",
        "label": "Command blocks work",
        "description": "Command blocks can run. Replaces the old server property from 1.21.9.",
        "default": True,
        "min_version": (1, 21, 9),
        "group": "Building and commands",
    },
    {
        "key": "send_command_feedback",
        "names": ("sendCommandFeedback", "send_command_feedback"),
        "type": "bool",
        "label": "Command feedback",
        "description": "Operators see the result of the commands they run.",
        "default": True,
        "group": "Building and commands",
    },
    {
        "key": "command_block_output",
        "names": ("commandBlockOutput", "command_block_output"),
        "type": "bool",
        "label": "Command block output",
        "description": "Command blocks announce what they run to operators.",
        "default": True,
        "group": "Building and commands",
    },
    {
        "key": "log_admin_commands",
        "names": ("logAdminCommands", "log_admin_commands"),
        "type": "bool",
        "label": "Log admin commands",
        "description": "Broadcast and log commands run by operators.",
        "default": True,
        "group": "Building and commands",
    },
    {
        "key": "limited_crafting",
        "names": ("doLimitedCrafting", "limited_crafting"),
        "type": "bool",
        "label": "Limited crafting",
        "description": "Players may only craft recipes they have unlocked.",
        "default": False,
        "min_version": (1, 20, 2),
        "group": "Building and commands",
    },
    {
        "key": "max_command_sequence_length",
        "names": ("maxCommandChainLength", "max_command_sequence_length"),
        "type": "int",
        "label": "Command chain limit",
        "description": "Maximum number of commands a command-block chain may run.",
        "default": 65536,
        "min": 0,
        "max": 2147483647,
        "min_version": (1, 11, 0),
        "group": "Building and commands",
    },
    {
        "key": "max_block_modifications",
        "names": ("commandModificationBlockLimit", "max_block_modifications"),
        "type": "int",
        "label": "Fill / clone block limit",
        "description": "Maximum blocks a single fill or clone command may change.",
        "default": 32768,
        "min": 0,
        "max": 2147483647,
        "min_version": (1, 20, 3),
        "group": "Building and commands",
    },
    {
        "key": "spectators_generate_chunks",
        "names": ("spectatorsGenerateChunks", "spectators_generate_chunks"),
        "type": "bool",
        "label": "Spectators load chunks",
        "description": "Spectators can load terrain as they move.",
        "default": True,
        "group": "Building and commands",
    },
    # -- Chat and feedback -----------------------------------------------
    {
        "key": "show_death_messages",
        "names": ("showDeathMessages", "show_death_messages"),
        "type": "bool",
        "label": "Death messages",
        "description": "Announce deaths in chat.",
        "default": True,
        "group": "Chat and feedback",
    },
    {
        "key": "announce_advancements",
        "names": ("announceAdvancements", "show_advancement_messages"),
        "type": "bool",
        "label": "Advancement messages",
        "description": "Announce advancements in chat.",
        "default": True,
        "min_version": (1, 12, 0),
        "group": "Chat and feedback",
    },
    {
        "key": "reduced_debug_info",
        "names": ("reducedDebugInfo", "reduced_debug_info"),
        "type": "bool",
        "label": "Reduced debug info",
        "description": "Hide coordinates and most of the debug screen.",
        "default": False,
        "group": "Chat and feedback",
    },
    {
        "key": "global_sound_events",
        "names": ("globalSoundEvents", "global_sound_events"),
        "type": "bool",
        "label": "Global sound events",
        "description": "Play important sound events (raids, bosses) everywhere.",
        "default": True,
        "min_version": (1, 19, 4),
        "group": "Chat and feedback",
    },
    {
        "key": "locator_bar",
        "names": ("locatorBar", "locator_bar"),
        "type": "bool",
        "label": "Locator bar",
        "description": "Show the locator bar that points to other players.",
        "default": True,
        "min_version": (1, 21, 6),
        "group": "Chat and feedback",
    },
    # -- Player combat ----------------------------------------------------
    {
        "key": "pvp",
        "names": ("pvp", "pvp"),
        "type": "bool",
        "label": "PvP",
        "description": "Let players damage each other. Replaces the old server property from 1.21.9.",
        "default": True,
        "min_version": (1, 21, 9),
        "group": "Player combat",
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

        if str(getattr(server, "software", "") or "").lower() in (
            "pumpkin", "soulshale"
        ):
            raise ValueError(
                "Settings are not available for this server software."
            )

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
