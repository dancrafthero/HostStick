#!/usr/bin/env python3

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config" / "hoststick.conf"


def parse_value(value):
    value = value.strip()

    if value.lower() == "true":
        return True

    if value.lower() == "false":
        return False

    try:
        return int(value)
    except ValueError:
        pass

    return value


def load_config():
    config = {}
    section = None

    if not CONFIG_FILE.exists():
        raise FileNotFoundError(
            f"HostStick configuration not found: {CONFIG_FILE}"
        )

    with CONFIG_FILE.open("r", encoding="utf-8") as file:

        for raw_line in file:

            line = raw_line.strip()

            # Ignore blank lines
            if not line:
                continue

            # Ignore comments
            if line.startswith("#"):
                continue

            # Section
            if line.startswith("[") and line.endswith("]"):

                section = line[1:-1].strip()

                if section not in config:
                    config[section] = {}

                continue

            # key=value
            if "=" in line and section:

                key, value = line.split("=", 1)

                key = key.strip()
                value = parse_value(value)

                config[section][key] = value

    return config


def get(config, section, key, default=None):

    return config.get(
        section,
        {}
    ).get(
        key,
        default
    )
