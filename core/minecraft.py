#!/usr/bin/env python3

import json
import os
import secrets
import shutil
import string
import tempfile
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = ROOT / "data"

MINECRAFT_DIR = DATA_DIR / "minecraft"

VERSIONS_DIR = MINECRAFT_DIR / "versions"

MANIFEST_FILE = (
    MINECRAFT_DIR /
    "version_manifest.json"
)

MANIFEST_URL = (
    "https://piston-meta.mojang.com/"
    "mc/game/version_manifest_v2.json"
)


JAVA_ROOT = ROOT / "runtime" / "java"


DEFAULT_MANIFEST_CACHE_SECONDS = 3600


MANAGEMENT_SECRET_LENGTH = 40


class MinecraftManager:

    def __init__(self):

        VERSIONS_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        MINECRAFT_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

    # ---------------------------------------------------------
    # VERSION / JAVA INFORMATION
    # ---------------------------------------------------------

    def required_java(
        self,
        version
    ):

        version = str(version)

        # Minecraft 26.x and newer currently require Java 25.
        if version.startswith("26."):

            return 25

        # Minecraft 1.20.5+ requires Java 21.
        if version.startswith("1."):

            parts = version.split(".")

            try:

                minor = int(
                    parts[1]
                )

            except (
                IndexError,
                ValueError
            ):

                return 21

            if minor >= 20:

                patch = 0

                if len(parts) >= 3:

                    try:

                        patch = int(
                            parts[2]
                        )

                    except ValueError:

                        patch = 0

                if minor > 20 or patch >= 5:

                    return 21

                return 17

            if minor >= 18:

                return 17

            if minor == 17:

                # Java 17 is newer than the Java 16 runtime
                # originally required by 1.17 and is the runtime
                # we ship in HostStick.
                return 17

            return 8

        return 21

    def java_for_version(
        self,
        version,
        platform_name
    ):

        required = self.required_java(
            version
        )

        platform_root = (
            JAVA_ROOT /
            platform_name
        )

        # Prefer the exact required version, but a newer bundled JRE can run
        # older bytecode, so fall back to the closest newer one, then the
        # newest available. This means a drive that shipped (say) Java 25 still
        # runs a server that asks for Java 21.
        available = []

        if platform_root.exists():

            for child in platform_root.iterdir():

                if child.is_dir() and child.name.isdigit():

                    available.append(int(child.name))

        chosen = None

        if required in available:

            chosen = required

        else:

            newer = sorted(
                number
                for number in available
                if number >= required
            )

            if newer:

                chosen = newer[0]

        if chosen is None:

            raise FileNotFoundError(
                f"Java {required} runtime is not installed "
                f"for {platform_name}."
            )

        platform_dir = (
            platform_root /
            str(chosen)
        )

        executable_names = []

        if platform_name.startswith(
            "windows"
        ):

            executable_names = [
                "java.exe",
                "javaw.exe",
                "java",
            ]

        else:

            executable_names = [
                "java",
                "java.exe",
            ]

        for executable_name in executable_names:

            matches = list(
                platform_dir.rglob(
                    executable_name
                )
            )

            for match in matches:

                if match.is_file():

                    return match

        raise FileNotFoundError(
            f"Java {required} executable could not "
            f"be found under {platform_dir}."
        )

    # ---------------------------------------------------------
    # INSTALLED VERSIONS
    # ---------------------------------------------------------

    def version_directory(
        self,
        version
    ):

        return (
            VERSIONS_DIR /
            str(version)
        )

    def server_jar(
        self,
        version
    ):

        return (
            self.version_directory(
                version
            )
            / "server.jar"
        )

    def is_version_installed(
        self,
        version
    ):

        return self.server_jar(
            version
        ).is_file()

    def remove_version(
        self,
        version
    ):

        import shutil

        version = str(
            version
        )

        directory = self.version_directory(
            version
        )

        if directory.exists():

            shutil.rmtree(
                directory,
                ignore_errors=True
            )

        return {
            "version": version,
            "removed": True,
            "path": str(
                directory
            ),
        }

    def installed_versions(
        self
    ):

        versions = []

        if not VERSIONS_DIR.exists():

            return versions

        for directory in (
            VERSIONS_DIR.iterdir()
        ):

            if not directory.is_dir():

                continue

            jar = (
                directory /
                "server.jar"
            )

            if jar.is_file():

                versions.append(
                    directory.name
                )

        return sorted(
            versions,
            key=self.version_sort_key
        )

    # ---------------------------------------------------------
    # MOJANG MANIFEST
    # ---------------------------------------------------------

    def _download_json(
        self,
        url,
        timeout=30
    ):

        request = urllib.request.Request(
            url,
            headers={
                "User-Agent":
                    "HostStick/1.0"
            }
        )

        with urllib.request.urlopen(
            request,
            timeout=timeout
        ) as response:

            raw = response.read()

        return json.loads(
            raw.decode(
                "utf-8"
            )
        )

    def fetch_manifest(
        self,
        force=False
    ):

        if (
            not force
            and MANIFEST_FILE.exists()
        ):

            try:

                data = json.loads(
                    MANIFEST_FILE.read_text(
                        encoding="utf-8"
                    )
                )

                return data

            except Exception:

                pass

        try:

            data = self._download_json(
                MANIFEST_URL
            )

        except (
            urllib.error.URLError,
            TimeoutError,
            OSError,
            json.JSONDecodeError
        ) as error:

            raise RuntimeError(
                "Unable to download the Minecraft "
                f"version manifest: {error}"
            ) from error

        temporary = (
            MANIFEST_FILE.with_suffix(
                ".tmp"
            )
        )

        temporary.write_text(
            json.dumps(
                data,
                indent=2
            ),
            encoding="utf-8"
        )

        temporary.replace(
            MANIFEST_FILE
        )

        return data

    def refresh_manifest(
        self
    ):

        return self.fetch_manifest(
            force=True
        )

    def manifest_versions(
        self,
        include_snapshots=False
    ):

        manifest = self.fetch_manifest()

        results = []

        for item in manifest.get(
            "versions",
            []
        ):

            version = item.get(
                "id"
            )

            version_type = item.get(
                "type"
            )

            url = item.get(
                "url"
            )

            if not version or not url:

                continue

            if (
                not include_snapshots
                and version_type != "release"
            ):

                continue

            results.append({
                "version": version,
                "type": version_type or "",
                "url": url,
                "release_time": item.get(
                    "releaseTime",
                    ""
                ),
                "sha1": item.get(
                    "sha1",
                    ""
                ),
                "installed": (
                    self.is_version_installed(
                        version
                    )
                ),
                "required_java": (
                    self.required_java(
                        version
                    )
                ),
            })

        return results

    def latest_release(
        self
    ):

        manifest = self.fetch_manifest()

        return manifest.get(
            "latest",
            {}
        ).get(
            "release"
        )

    # ---------------------------------------------------------
    # VERSION SORTING
    # ---------------------------------------------------------

    @staticmethod
    def version_sort_key(
        version
    ):

        version = str(
            version
        )

        pieces = []

        for piece in version.replace(
            "-",
            "."
        ).split("."):

            number = ""

            for character in piece:

                if character.isdigit():

                    number += character

                else:

                    break

            if number:

                pieces.append(
                    int(number)
                )

            else:

                pieces.append(
                    -1
                )

        return tuple(
            pieces
        )

    # ---------------------------------------------------------
    # VERSION INFORMATION FOR API / CLI
    # ---------------------------------------------------------

    def list_version_info(
        self,
        include_snapshots=False,
        refresh=False
    ):

        manifest = (
            self.refresh_manifest()
            if refresh
            else self.fetch_manifest()
        )

        latest = manifest.get(
            "latest",
            {}
        )

        latest_release = latest.get(
            "release"
        )

        latest_snapshot = latest.get(
            "snapshot"
        )

        results = []

        for item in manifest.get(
            "versions",
            []
        ):

            version = item.get(
                "id"
            )

            version_type = item.get(
                "type"
            )

            url = item.get(
                "url"
            )

            if not version or not url:

                continue

            if (
                not include_snapshots
                and version_type != "release"
            ):

                continue

            results.append({
                "version": version,
                "type": version_type or "",
                "installed": (
                    self.is_version_installed(
                        version
                    )
                ),
                "required_java": (
                    self.required_java(
                        version
                    )
                ),
                "latest_release": (
                    version == latest_release
                ),
                "latest_snapshot": (
                    version == latest_snapshot
                ),
                "release_time": item.get(
                    "releaseTime",
                    ""
                ),
                "url": url,
            })

        return results

    # ---------------------------------------------------------
    # DOWNLOAD / INSTALL
    # ---------------------------------------------------------

    def get_version_metadata(
        self,
        version
    ):

        for item in self.manifest_versions(
            include_snapshots=True
        ):

            if item["version"] == version:

                return item

        raise ValueError(
            f"Minecraft version '{version}' "
            "was not found in the Mojang manifest."
        )

    def install_version(
        self,
        version,
        overwrite=False,
        progress_callback=None
    ):

        version = str(
            version
        )

        destination = (
            self.server_jar(
                version
            )
        )

        if (
            destination.exists()
            and not overwrite
        ):

            return {
                "version": version,
                "installed": True,
                "already_installed": True,
                "path": str(
                    destination
                ),
                "required_java": (
                    self.required_java(
                        version
                    )
                ),
            }

        metadata = (
            self.get_version_metadata(
                version
            )
        )

        version_json = (
            self._download_json(
                metadata["url"]
            )
        )

        downloads = version_json.get(
            "downloads",
            {}
        )

        server_download = downloads.get(
            "server"
        )

        if not server_download:

            raise RuntimeError(
                f"Minecraft {version} does not "
                "provide a server download."
            )

        download_url = server_download.get(
            "url"
        )

        expected_sha1 = server_download.get(
            "sha1"
        )

        if not download_url:

            raise RuntimeError(
                f"Minecraft {version} has no "
                "server download URL."
            )

        destination.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        temporary = Path(
            tempfile.mktemp(
                prefix="hoststick-",
                suffix=".jar",
                dir=str(
                    destination.parent
                )
            )
        )

        try:

            self._download_file(
                download_url,
                temporary,
                progress_callback
            )

            if expected_sha1:

                actual_sha1 = (
                    self._sha1_file(
                        temporary
                    )
                )

                if actual_sha1.lower() != (
                    expected_sha1.lower()
                ):

                    raise RuntimeError(
                        "Minecraft server JAR "
                        "SHA-1 verification failed."
                    )

            temporary.replace(
                destination
            )

        except Exception:

            try:

                temporary.unlink()

            except OSError:

                pass

            raise

        metadata_file = (
            destination.parent /
            "metadata.json"
        )

        metadata_file.write_text(
            json.dumps(
                {
                    "version": version,
                    "type": metadata.get(
                        "type"
                    ),
                    "release_time": metadata.get(
                        "release_time"
                    ),
                    "required_java": (
                        self.required_java(
                            version
                        )
                    ),
                    "server_url": download_url,
                    "sha1": expected_sha1 or "",
                },
                indent=4
            ),
            encoding="utf-8"
        )

        return {
            "version": version,
            "installed": True,
            "already_installed": False,
            "path": str(
                destination
            ),
            "required_java": (
                self.required_java(
                    version
                )
            ),
            "size": destination.stat().st_size,
        }

    def _download_file(
        self,
        url,
        destination,
        progress_callback=None
    ):

        request = urllib.request.Request(
            url,
            headers={
                "User-Agent":
                    "HostStick/1.0"
            }
        )

        with urllib.request.urlopen(
            request,
            timeout=120
        ) as response:

            try:

                total = int(
                    response.headers.get(
                        "Content-Length"
                    ) or 0
                )

            except (TypeError, ValueError):

                total = 0

            downloaded = 0

            with open(
                destination,
                "wb"
            ) as file:

                while True:

                    chunk = response.read(
                        1024 * 1024
                    )

                    if not chunk:

                        break

                    file.write(
                        chunk
                    )

                    downloaded += len(
                        chunk
                    )

                    if progress_callback:

                        progress_callback(
                            downloaded,
                            total
                        )

    @staticmethod
    def _sha1_file(
        path
    ):

        import hashlib

        digest = hashlib.sha1()

        with open(
            path,
            "rb"
        ) as file:

            while True:

                chunk = file.read(
                    1024 * 1024
                )

                if not chunk:

                    break

                digest.update(
                    chunk
                )

        return digest.hexdigest()

    # ---------------------------------------------------------
    # SERVER MANAGEMENT CONFIGURATION
    # ---------------------------------------------------------

    @staticmethod
    def _generate_management_secret():

        alphabet = (
            string.ascii_letters
            + string.digits
        )

        return "".join(
            secrets.choice(
                alphabet
            )
            for _ in range(
                MANAGEMENT_SECRET_LENGTH
            )
        )

    @staticmethod
    def _read_properties(
        properties_file
    ):

        properties = {}

        path = Path(
            properties_file
        )

        if not path.exists():

            return properties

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

                    properties[
                        key.strip()
                    ] = value.strip()

        except OSError:

            return {}

        return properties

    @staticmethod
    def _write_properties(
        properties_file,
        properties
    ):

        path = Path(
            properties_file
        )

        existing = []

        if path.exists():

            try:

                existing = path.read_text(
                    encoding="utf-8",
                    errors="replace"
                ).splitlines()

            except OSError:

                existing = []

        output = []

        written_keys = set()

        for line in existing:

            stripped = line.strip()

            if (
                not stripped
                or stripped.startswith("#")
                or "=" not in stripped
            ):

                output.append(
                    line
                )

                continue

            key = stripped.split(
                "=",
                1
            )[0].strip()

            if key in properties:

                output.append(
                    f"{key}={properties[key]}"
                )

                written_keys.add(
                    key
                )

            else:

                output.append(
                    line
                )

        for key, value in properties.items():

            if key not in written_keys:

                output.append(
                    f"{key}={value}"
                )

        temporary = path.with_suffix(
            ".tmp"
        )

        temporary.write_text(
            "\n".join(
                output
            )
            + "\n",
            encoding="utf-8"
        )

        temporary.replace(
            path
        )

    def configure_management_protocol(
        self,
        server_directory,
        management_port
    ):

        directory = Path(
            server_directory
        )

        directory.mkdir(
            parents=True,
            exist_ok=True
        )

        properties_file = (
            directory /
            "server.properties"
        )

        properties = self._read_properties(
            properties_file
        )

        secret = properties.get(
            "management-server-secret",
            ""
        ).strip()

        if (
            len(secret)
            != MANAGEMENT_SECRET_LENGTH
            or not secret.isalnum()
        ):

            secret = (
                self._generate_management_secret()
            )

        management_port = int(
            management_port
        )

        if not (
            1 <= management_port <= 65535
        ):

            raise ValueError(
                "Minecraft management port must "
                "be between 1 and 65535."
            )

        management_properties = {
            "management-server-enabled": "true",
            "management-server-host": "127.0.0.1",
            "management-server-port": str(
                management_port
            ),
            "management-server-secret": secret,
            "management-server-tls-enabled": "false",
        }

        self._write_properties(
            properties_file,
            management_properties
        )

        return {
            "enabled": True,
            "host": "127.0.0.1",
            "port": management_port,
            "secret": secret,
            "tls_enabled": False,
            "properties_file": str(
                properties_file
            ),
        }

    # ---------------------------------------------------------
    # SERVER PREPARATION
    # ---------------------------------------------------------

    def prepare_server(
        self,
        name,
        version,
        port,
        ip=None,
        memory_min="1G",
        memory_max="4G",
        management_port=None,
        extra_properties=None,
        source_jar=None,
        source_dir=None
    ):

        version = str(
            version
        )

        server_directory = (
            ROOT /
            "servers" /
            str(name)
        )

        server_directory.mkdir(
            parents=True,
            exist_ok=True
        )

        server_jar = (
            server_directory /
            "server.jar"
        )

        if source_dir is not None:

            source = Path(source_dir)

            if not source.is_dir():
                raise FileNotFoundError(
                    f"Server software directory is missing: {source}"
                )

            # Forge/NeoForge installers create a run script plus a
            # libraries tree. Copy the whole layout, but never overwrite
            # an existing world, logs, properties or EULA.
            shutil.copytree(
                source,
                server_directory,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns(
                    "world", "logs", "server.properties", "eula.txt"
                ),
            )

        else:

            installed_jar = (
                Path(source_jar)
                if source_jar is not None
                else self.server_jar(version)
            )

            if not installed_jar.exists():
                raise FileNotFoundError(
                    f"Minecraft {version} is not installed."
                )

            if (
                source_jar is not None
                or not server_jar.exists()
                or server_jar.stat().st_size != installed_jar.stat().st_size
            ):
                shutil.copy2(
                    installed_jar,
                    server_jar
                )

        properties_file = (
            server_directory /
            "server.properties"
        )

        properties = self._read_properties(
            properties_file
        )

        properties.update({
            "server-port": str(
                port
            ),
        })

        # Bind to the given IP (localhost for a "secure" server) or to all
        # interfaces (empty) for LAN access. Always write it, so turning LAN
        # access ON clears a leftover 127.0.0.1 that would otherwise keep the
        # server on loopback even with LAN enabled.
        properties["server-ip"] = str(ip) if ip else ""

        if extra_properties:
            properties.update({
                str(key): str(value)
                for key, value in extra_properties.items()
            })

        self._write_properties(
            properties_file,
            properties
        )

        eula_file = (
            server_directory /
            "eula.txt"
        )

        if not eula_file.exists():

            # Accept the Minecraft EULA automatically for new servers, so a
            # freshly created server can start without a manual edit.
            eula_file.write_text(
                "eula=true\n",
                encoding="utf-8"
            )

        management = None

        if management_port is not None:

            management = (
                self.configure_management_protocol(
                    server_directory=server_directory,
                    management_port=management_port
                )
            )

        return {
            "name": str(name),
            "version": version,
            "directory": str(
                server_directory
            ),
            "server_jar": str(
                server_jar
            ),
            "properties_file": str(
                properties_file
            ),
            "eula_file": str(
                eula_file
            ),
            "eula_accepted": (
                "eula=true"
                in eula_file.read_text(
                    encoding="utf-8"
                ).lower()
            ),
            "management": management,
        }
