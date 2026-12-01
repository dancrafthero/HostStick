"""
Per-game configuration file handling
====================================

Downloaded-game servers keep most of their settings in a config file rather
than on the command line. Each registry entry can describe that file::

    "config": {
        "file": "Pal/Saved/Config/LinuxServer/PalWorldSettings.ini",
        "format": "palworld",
    }

This module reads and writes those files, always **merging** so keys we do
not manage and comments/hand formatting are preserved.

Supported formats
-----------------
ini         [section] + key=value lines
cfg         cvar lines: "key value" and "key \"value\"" (Rust / Source)
xml         7 Days to Die <property name="K" value="V" />
palworld    the single-line OptionSettings=(...) tuple
"""

import re
from pathlib import Path

# ---------------------------------------------------------------- helpers


def _to_text(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    return str(value)


def _parse_bool(text):
    return str(text).strip().lower() in ("1", "true", "yes", "on")


def resolve(path_template, values):
    """Fill {placeholders} in a path template using ``values``."""

    def repl(match):
        return _to_text(values.get(match.group(1), ""))

    return re.sub(r"\{([A-Za-z0-9_.]+)\}", repl, str(path_template or ""))


# ------------------------------------------------------------ ini / cfg

_SECTION_RE = re.compile(r"^\s*\[(.+?)\]\s*$")


def _read_key_values(text, value_sep="="):
    """Return {key: value}; ignores sections/comments."""
    data = {}

    for line in text.splitlines():
        stripped = line.strip()

        if not stripped or stripped.startswith(("#", ";", "//", "[")):
            continue

        if value_sep == "cvar":
            parts = stripped.split(None, 1)
            if len(parts) == 2:
                data[parts[0]] = _strip_quotes(parts[1])
            continue

        if value_sep in stripped:
            key, _, value = stripped.partition(value_sep)
            data[key.strip()] = value.strip()

    return data


def _strip_quotes(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("\"", "'"):
        return value[1:-1]
    return value


def _write_lines(text, fmt, updates, section=None):
    """Merge ``updates`` into existing line-based text, preserving the rest."""
    lines = text.splitlines()
    remaining = dict(updates)
    out = []
    current = None

    in_section = section is None

    for line in lines:
        match = _SECTION_RE.match(line)

        if match:
            current = match.group(1)
            in_section = section is None or current == section
            out.append(line)
            continue

        stripped = line.strip()

        if not stripped or stripped.startswith(("#", ";", "//")):
            out.append(line)
            continue

        if not in_section:
            out.append(line)
            continue

        if fmt == "cfg":
            key = stripped.split(None, 1)[0]
        else:
            key = stripped.split("=", 1)[0].strip()

        if key in remaining:
            out.append(_format_line(fmt, key, remaining.pop(key)))
        else:
            out.append(line)

    # Append anything that was not already present.
    if remaining:
        if section and not any(
            _SECTION_RE.match(l) and _SECTION_RE.match(l).group(1) == section
            for l in lines
        ):
            out.append("")
            out.append("[" + section + "]")

        for key, value in remaining.items():
            out.append(_format_line(fmt, key, value))

    return "\n".join(out) + ("\n" if text.endswith("\n") or out else "")


def _format_line(fmt, key, value):
    text = _to_text(value)

    if fmt == "cfg":
        if text == "" or " " in text:
            return key + " " + '"' + text + '"'
        return key + " " + text

    return key + "=" + text


# ------------------------------------------------------------------- xml

_XML_RE = re.compile(
    r'(<property\s+name="(?P<name>[^"]+)"\s+value=")(?P<value>[^"]*)(")'
)


def _read_xml(text):
    return {m.group("name"): m.group("value") for m in _XML_RE.finditer(text)}


def _write_xml(text, updates):
    remaining = dict(updates)

    def repl(match):
        name = match.group("name")
        if name in remaining:
            value = _to_text(remaining.pop(name))
            return match.group(1) + _xml_escape(value) + match.group(4)
        return match.group(0)

    text = _XML_RE.sub(repl, text)

    if remaining:
        insert = "".join(
            '<property name="%s" value="%s" />\n'
            % (name, _xml_escape(_to_text(value)))
            for name, value in remaining.items()
        )
        if "</ServerSettings>" in text:
            text = text.replace(
                "</ServerSettings>", insert + "</ServerSettings>"
            )
        else:
            text += insert

    return text


def _xml_escape(value):
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


# -------------------------------------------------------------- palworld

_OPT_RE = re.compile(r"OptionSettings=\((.*)\)", re.DOTALL)


def _read_palworld(text):
    match = _OPT_RE.search(text)
    if not match:
        return {}

    body = match.group(1)
    data = {}

    for token in _split_top_level(body):
        if "=" not in token:
            continue
        key, _, value = token.partition("=")
        data[key.strip()] = _strip_quotes(value)

    return data


def _split_top_level(body):
    """Split "a=1,b=\"x,y\"" on commas that are not inside quotes."""

    parts = []
    current = ""
    in_quotes = False

    for char in body:
        if char == '"':
            in_quotes = not in_quotes
            current += char
        elif char == "," and not in_quotes:
            parts.append(current)
            current = ""
        else:
            current += char

    if current:
        parts.append(current)

    return parts


def _write_palworld(text, updates, bare_keys=None):
    match = _OPT_RE.search(text)

    existing = []
    if match:
        existing = _split_top_level(match.group(1))

    tokens = []
    seen = set()

    for token in existing:
        if "=" not in token:
            tokens.append(token)
            continue
        key = token.partition("=")[0].strip()
        seen.add(key)
        if key in updates:
            tokens.append(key + "=" + _pal_value(updates[key], token))
        else:
            tokens.append(token)

    # Preserve raw formatting of values we did not touch.
    for key, value in updates.items():
        if key not in seen:
            tokens.append(
                key + "=" + _pal_quote(value, bare=(key in (bare_keys or ())))
            )

    new_block = "OptionSettings=(" + ",".join(tokens) + ")"

    if match:
        return text[:match.start()] + new_block + text[match.end():]

    if "[/Script/Pal.PalGameWorldSettings]" not in text:
        text = "[/Script/Pal.PalGameWorldSettings]\n" + text

    return text.rstrip("\n") + "\n" + new_block + "\n"


def _pal_quote(value, bare=False):
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, (int, float)):
        return str(value)
    text = _to_text(value)
    if bare:
        return text
    # Leave numbers unquoted so Palworld parses them as numbers.
    if re.fullmatch(r"-?\d+(\.\d+)?", text):
        return text
    return '"' + text.replace('"', '\\"') + '"'


def _pal_value(value, original_token):
    """Keep the same kind (quoted string / number / enum) as the old token."""

    _, _, old = original_token.partition("=")
    old = old.strip()
    if old.startswith('"'):
        return _pal_quote(value)
    return _to_text(value)


# ---------------------------------------------------------------- public

def read_file(path, fmt):
    path = Path(path)
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8", errors="replace")

    if fmt == "xml":
        return _read_xml(text)
    if fmt == "palworld":
        return _read_palworld(text)
    if fmt == "cfg":
        return _read_key_values(text, value_sep="cvar")
    return _read_key_values(text, value_sep="=")


def write_file(path, fmt, updates, template=None, section=None,
               bare_keys=None):
    """Merge ``updates`` into the file (creating it from ``template`` if new")."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.exists():
        text = path.read_text(encoding="utf-8", errors="replace")
    else:
        text = template or ""

    if fmt == "xml":
        text = _write_xml(text, updates)
    elif fmt == "palworld":
        text = _write_palworld(text, updates, bare_keys)
    else:
        text = _write_lines(text, fmt, updates, section=section)

    path.write_text(text, encoding="utf-8")
    return path
