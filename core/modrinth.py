#!/usr/bin/env python3
"""Modrinth-backed mod/plugin manager for Minecraft servers.

Modrinth supports the loaders used by every server software HostStick can
install: fabric, forge, neoforge, paper, spigot, bukkit and sponge. Mods are
installed into ``mods/``; plugins into ``plugins/``.
"""

import json
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent.parent
SERVERS = (ROOT / "servers").resolve()
API = "https://api.modrinth.com/v2"
AGENT = "HostStick/1.0 (Minecraft mod/plugin manager)"
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
FILE_RE = re.compile(r"^[A-Za-z0-9_.()+ -]{1,180}\.jar$", re.I)
MAX_FILE = 200 * 1024 * 1024

# software -> (project_type, Modrinth loader, folder, human label)
SUPPORT = {
    "fabric": ("mod", "fabric", "mods", "Fabric"),
    "fabric-bedrock": ("mod", "fabric", "mods", "Fabric (bedrock support)"),
    "forge": ("mod", "forge", "mods", "Forge"),
    "neoforge": ("mod", "neoforge", "mods", "NeoForge"),
    "paper": ("plugin", "paper", "plugins", "Paper"),
    "purpur": ("plugin", "paper", "plugins", "Purpur"),
    "spigot": ("plugin", "spigot", "plugins", "Spigot"),
    "bukkit": ("plugin", "bukkit", "plugins", "Bukkit"),
    "sponge": ("plugin", "sponge", "plugins", "Sponge"),
}


class ModrinthManager:
    def __init__(self, server_manager, controller):
        self.servers, self.controller = server_manager, controller
        self.cache = {}
        self.project_cache = {}

    def _json(self, url):
        if not url.startswith(API + "/"):
            raise ValueError("Refusing a non-Modrinth API URL.")
        req = urllib.request.Request(
            url,
            headers={"User-Agent": AGENT, "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                raw = response.read(8 * 1024 * 1024 + 1)
            if len(raw) > 8 * 1024 * 1024:
                raise RuntimeError(
                    "Modrinth returned an unexpectedly large response."
                )
            return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise RuntimeError(
                f"Modrinth returned HTTP {exc.code}."
            ) from exc
        except (
            urllib.error.URLError,
            TimeoutError,
            OSError,
            json.JSONDecodeError,
        ) as exc:
            raise RuntimeError(f"Modrinth API is unavailable: {exc}") from exc

    def _project(self, project_id):
        """Title, description and icon for a project (cached, best effort)."""
        project_id = str(project_id or "")
        if not ID_RE.fullmatch(project_id):
            return {}
        cached = self.project_cache.get(project_id)
        if cached is not None:
            return dict(cached)
        try:
            data = self._json(
                f"{API}/project/{urllib.parse.quote(project_id, safe='')}"
            )
        except Exception:
            data = {}
        value = {
            "title": str(data.get("title") or ""),
            "description": str(data.get("description") or ""),
            "icon_url": str(data.get("icon_url") or ""),
        }
        self.project_cache[project_id] = value
        return dict(value)

    def _server(self, name):
        server = self.servers.load_server(name)
        if str(server.server_type).lower() != "minecraft":
            raise ValueError("Mods/plugins are only available for Minecraft.")

        software = str(server.software or "vanilla").lower()
        if software not in SUPPORT:
            raise ValueError(
                "Mods/plugins are not available for "
                f"{software.title() if software else 'this software'} servers."
            )

        kind, loader, folder_name, label = SUPPORT[software]
        version = str(server.version or "").strip()
        if not version or not re.fullmatch(r"[A-Za-z0-9._+-]{1,40}", version):
            raise ValueError(
                "This server does not have a valid Minecraft version configured."
            )

        root = Path(server.directory).resolve()
        try:
            root.relative_to(SERVERS)
        except ValueError as exc:
            raise RuntimeError(
                "Server directory is outside HostStick storage."
            ) from exc

        folder = root / folder_name
        if folder.is_symlink():
            raise ValueError(
                f"The {folder_name} directory cannot be a symbolic link."
            )
        folder.mkdir(parents=True, exist_ok=True)
        folder = folder.resolve()
        try:
            folder.relative_to(root)
        except ValueError as exc:
            raise ValueError(
                f"The {folder_name} directory resolves outside the server folder."
            ) from exc

        return server, root, folder, version, kind, loader, folder_name, label

    def _ensure_stopped(self, name):
        if str(self.controller.status(name).get("state", "")).upper() == "RUNNING":
            raise ValueError(
                "Stop this server before installing or removing files. "
                "Changes are only allowed while stopped."
            )

    def _support(self, version, kind, loader):
        key = (version, kind, loader)
        now = time.time()
        cached = self.cache.get(key)
        if cached and now - cached[0] < 600:
            return dict(cached[1])

        facets = json.dumps(
            [
                [f"project_type:{kind}"],
                [f"versions:{version}"],
                [f"categories:{loader}"],
            ],
            separators=(",", ":"),
        )
        url = API + "/search?" + urllib.parse.urlencode(
            {"facets": facets, "limit": "1", "index": "relevance"}
        )
        result = self._json(url)
        yes = bool(result.get("hits"))
        label = loader.title()
        value = {
            "status": "supported" if yes else "unsupported",
            "supported": yes,
            "loader": loader,
            "kind": kind,
            "game_version": version,
            "message": (
                f"Modrinth has {label} {kind}s for Minecraft {version}."
                if yes
                else f"Modrinth did not return {label} {kind}s for Minecraft {version}."
            ),
        }
        self.cache[key] = (now, value)
        return dict(value)

    def _installed(self, folder):
        return [
            {"filename": path.name, "size_bytes": path.stat().st_size}
            for path in sorted(folder.iterdir(), key=lambda item: item.name.lower())
            if path.is_file() and not path.is_symlink() and path.suffix.lower() == ".jar"
        ]

    def _installed_list(self, folder, meta=None):
        """Installed JARs, each enriched with the Modrinth metadata we kept
        when it was installed (title, description, icon, version)."""
        meta = meta or {}
        items = self._installed(folder)
        for item in items:
            info = meta.get(item["filename"])
            if isinstance(info, dict):
                for key in (
                    "title", "description", "icon_url",
                    "version_number", "project_id",
                ):
                    item[key] = info.get(key) or ""
        return items

    def status(self, name):
        server, root, folder, version, kind, loader, folder_name, label = self._server(name)
        try:
            compatibility = self._support(version, kind, loader)
        except Exception as exc:
            compatibility = {
                "status": "unavailable",
                "supported": None,
                "loader": loader,
                "kind": kind,
                "game_version": version,
                "message": str(exc),
            }
        return {
            "server": server.name,
            "software": server.software,
            "kind": kind,
            "loader": loader,
            "label": label,
            "folder": folder_name,
            "game_version": version,
            "compatibility": compatibility,
            "installed": self._installed_list(
                folder, (server.extra or {}).get("mod_meta")
            ),
            "running": str(self.controller.status(name).get("state", "")).upper() == "RUNNING",
        }

    def search(self, name, query):
        server, root, folder, version, kind, loader, folder_name, label = self._server(name)
        query = str(query or "").strip()
        if len(query) < 2:
            return {"hits": [], "message": "Enter at least two characters to search Modrinth."}
        if len(query) > 120:
            raise ValueError("Search text is too long.")
        if not self._support(version, kind, loader)["supported"]:
            raise ValueError(
                f"Modrinth has no {label} {kind} results for Minecraft {version}."
            )

        facets = json.dumps(
            [
                [f"project_type:{kind}"],
                [f"versions:{version}"],
                [f"categories:{loader}"],
            ],
            separators=(",", ":"),
        )
        url = API + "/search?" + urllib.parse.urlencode(
            {
                "query": query,
                "facets": facets,
                "limit": "20",
                "index": "relevance",
            }
        )
        result = self._json(url)
        hits = []
        for item in result.get("hits", []):
            slug = str(item.get("slug", ""))
            hits.append({
                "project_id": item.get("project_id", ""),
                "slug": slug,
                "title": item.get("title", ""),
                "description": item.get("description", ""),
                "author": item.get("author", ""),
                "downloads": item.get("downloads", 0),
                "icon_url": item.get("icon_url") or "",
                "project_url": (
                    f"https://modrinth.com/{kind}/"
                    + urllib.parse.quote(slug, safe="")
                ),
            })
        return {
            "hits": hits,
            "total_hits": result.get("total_hits", len(hits)),
            "kind": kind,
            "loader": loader,
            "label": label,
            "message": "",
        }

    def _compatible_version(self, project_id, game_version, loader):
        if not ID_RE.fullmatch(str(project_id)):
            raise ValueError("Invalid Modrinth project ID.")
        query = urllib.parse.urlencode({
            "loaders": json.dumps([loader]),
            "game_versions": json.dumps([game_version]),
        })
        versions = self._json(
            f"{API}/project/{urllib.parse.quote(project_id, safe='')}/version?{query}"
        )
        for version in versions if isinstance(versions, list) else []:
            if game_version not in version.get("game_versions", []):
                continue
            if loader not in [str(x).lower() for x in version.get("loaders", [])]:
                continue
            files = version.get("files", [])
            primary = next((x for x in files if x.get("primary")), None)
            fallback = next(
                (
                    x for x in files
                    if str(x.get("filename", "")).lower().endswith(".jar")
                ),
                None,
            )
            if primary or fallback:
                return version
        raise ValueError(
            f"No compatible {loader.title()} version was found for "
            f"Minecraft {game_version}."
        )

    def _version_id(self, version_id):
        if not ID_RE.fullmatch(str(version_id)):
            raise ValueError("Invalid Modrinth dependency version ID.")
        return self._json(
            f"{API}/version/{urllib.parse.quote(version_id, safe='')}"
        )

    def _download(self, info):
        url = str(info.get("url", ""))
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname != "cdn.modrinth.com":
            raise ValueError(
                "Modrinth supplied a download outside its official CDN."
            )
        filename = str(info.get("filename", ""))
        if not FILE_RE.fullmatch(filename) or Path(filename).name != filename:
            raise ValueError(
                "Modrinth supplied an unsafe or non-JAR filename."
            )
        req = urllib.request.Request(url, headers={"User-Agent": AGENT})
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                if urlparse(response.geturl()).hostname != "cdn.modrinth.com":
                    raise ValueError(
                        "Download redirected away from Modrinth CDN."
                    )
                data = response.read(MAX_FILE + 1)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Could not download {filename}: {exc}") from exc
        if len(data) > MAX_FILE:
            raise ValueError(f"{filename} exceeds 200 MiB.")
        if not data.startswith(b"PK"):
            raise ValueError(f"{filename} is not a valid JAR/ZIP archive.")
        return filename, data

    def _plan(self, project_id, game_version, loader, plan, seen, depth=0, version_id=None, meta=None):
        if depth > 20:
            raise ValueError("This project has too many nested required dependencies.")
        key = "v:" + version_id if version_id else "p:" + project_id
        if key in seen:
            return
        seen.add(key)
        version = (
            self._version_id(version_id)
            if version_id
            else self._compatible_version(project_id, game_version, loader)
        )
        if game_version not in version.get("game_versions", []):
            raise ValueError(
                "A required dependency is incompatible with this Minecraft version."
            )
        if loader not in [str(x).lower() for x in version.get("loaders", [])]:
            raise ValueError(
                f"A required dependency is not compatible with {loader.title()}."
            )
        for dependency in version.get("dependencies", []):
            if str(dependency.get("dependency_type", "")).lower() != "required":
                continue
            if dependency.get("version_id"):
                self._plan(
                    "", game_version, loader, plan, seen,
                    depth + 1, str(dependency["version_id"]), meta=meta,
                )
            elif dependency.get("project_id"):
                self._plan(
                    str(dependency["project_id"]), game_version, loader,
                    plan, seen, depth + 1, meta=meta,
                )
            else:
                raise ValueError("A required dependency could not be identified.")
        files = version.get("files", [])
        primary = next((x for x in files if x.get("primary")), None)
        fallback = next(
            (
                x for x in files
                if str(x.get("filename", "")).lower().endswith(".jar")
            ),
            None,
        )
        chosen = primary or fallback
        if not chosen:
            raise ValueError("A compatible version did not include a JAR file.")
        filename, data = self._download(chosen)
        if filename in plan and plan[filename] != data:
            raise ValueError(
                f"Two dependencies use the same filename: {filename}"
            )
        plan[filename] = data

        if meta is not None:
            project = self._project(version.get("project_id"))
            meta[filename] = {
                "project_id": str(version.get("project_id") or ""),
                "title": project.get("title") or "",
                "description": project.get("description") or "",
                "icon_url": project.get("icon_url") or "",
                "version_number": str(version.get("version_number") or ""),
            }

    def _backup(self, name, folder, folder_name):
        stamp = time.strftime("%Y%m%d-%H%M%S")
        suffix = int(time.time() * 1000) % 1000
        dest = (
            ROOT / "backups" / name /
            f"{folder_name}-safety-{stamp}-{suffix:03d}"
        )
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(folder, dest / folder_name, symlinks=False)
        return dest

    def install(self, name, project_id):
        server, root, folder, version, kind, loader, folder_name, label = self._server(name)
        self._ensure_stopped(name)
        if not self._support(version, kind, loader)["supported"]:
            raise ValueError(
                f"Modrinth does not support this {label}/Minecraft combination."
            )
        plan = {}
        meta = {}
        self._plan(str(project_id), version, loader, plan, set(), meta=meta)

        # Remember what each file is so the panel can show its name and icon.
        mod_meta = dict((server.extra or {}).get("mod_meta") or {})
        mod_meta.update(meta)
        server.extra["mod_meta"] = mod_meta
        self.servers.save_server(server)

        existing = {
            path.name for path in folder.iterdir()
            if path.is_file() and not path.is_symlink()
        }
        todo = {n: b for n, b in plan.items() if n not in existing}
        if not todo:
            return {
                "success": True,
                "message": "This project and its required files already appear to be installed.",
                "installed": self._installed_list(folder, mod_meta),
            }
        backup = self._backup(server.name, folder, folder_name)
        try:
            for filename, data in todo.items():
                temporary = folder / (filename + ".hoststick-tmp")
                temporary.write_bytes(data)
                temporary.replace(folder / filename)
        except Exception:
            for path in list(folder.iterdir()):
                if path.is_file() and not path.is_symlink():
                    path.unlink()
                elif path.is_dir() and not path.is_symlink():
                    shutil.rmtree(path)
            shutil.copytree(backup / folder_name, folder, dirs_exist_ok=True)
            raise
        return {
            "success": True,
            "message": (
                f"Installed {len(todo)} JAR file(s), including required "
                "dependencies. Restart the server manually to load them."
            ),
            "backup": str(backup),
            "installed": self._installed_list(folder, mod_meta),
        }

    def remove(self, name, filename):
        server, root, folder, version, kind, loader, folder_name, label = self._server(name)
        self._ensure_stopped(name)
        filename = str(filename or "")
        if not FILE_RE.fullmatch(filename) or Path(filename).name != filename:
            raise ValueError("Choose a valid JAR filename.")
        target = (folder / filename).resolve()
        try:
            target.relative_to(folder.resolve())
        except ValueError as exc:
            raise ValueError("Invalid file path.") from exc
        if target.is_symlink() or not target.is_file() or target.suffix.lower() != ".jar":
            raise FileNotFoundError("That JAR file was not found.")
        backup = self._backup(server.name, folder, folder_name)
        target.unlink()

        mod_meta = dict((server.extra or {}).get("mod_meta") or {})
        mod_meta.pop(filename, None)
        server.extra["mod_meta"] = mod_meta
        self.servers.save_server(server)

        return {
            "success": True,
            "message": (
                f"Removed {filename}. A safety backup was saved; restart "
                "the server manually to unload it."
            ),
            "backup": str(backup),
            "installed": self._installed_list(folder, mod_meta),
        }
