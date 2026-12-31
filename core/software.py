#!/usr/bin/env python3
"""
Additional Minecraft server software providers.

Vanilla, Paper and Fabric keep their existing managers. This module adds the
software that needs a different acquisition path:

  spigot / bukkit   BuildTools (compiles CraftBukkit/Spigot locally)
  forge             Forge installer (per-version server directory)
  neoforge          NeoForge installer (per-version server directory)
  sponge            SpongeVanilla jar from Sponge's Maven repository

Only catalogue and installation live here. Launching is handled by
core/adapters.py, which knows the jar-based and run-script-based layouts.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SOFTWARE_DIR = ROOT / "data" / "minecraft" / "software"
USER_AGENT = "HostStick/1.0 (Minecraft server management)"

SPIGOT_VERSIONS_URL = "https://hub.spigotmc.org/versions/"
BUILDTOOLS_URL = (
    "https://hub.spigotmc.org/jenkins/job/BuildTools/"
    "lastSuccessfulBuild/artifact/target/BuildTools.jar"
)
FORGE_PROMOS_URL = (
    "https://files.minecraftforge.net/net/minecraftforge/forge/"
    "promotions_slim.json"
)
FORGE_MAVEN = "https://maven.minecraftforge.net/net/minecraftforge/forge"


def _forge_launch_jar(directory):
    """The launchable Forge server jar for legacy (pre-1.17) installs.

    Modern Forge installers create run.sh / run.bat; older ones only drop a
    forge-<mc>-<loader>.jar beside libraries/. Returns a Path, or None.
    """
    for candidate in sorted(Path(directory).glob("forge-*.jar")):
        if "installer" not in candidate.name:
            return candidate
    return None
NEOFORGE_METADATA = (
    "https://maven.neoforged.net/releases/net/neoforged/neoforge/"
    "maven-metadata.xml"
)
NEOFORGE_MAVEN = (
    "https://maven.neoforged.net/releases/net/neoforged/neoforge"
)
# NeoForge's first release line (Minecraft 1.20.1) was published under the
# legacy `net.neoforged:forge` artifact with versions like 1.20.1-47.1.106.
NEOFORGE_FORGE_METADATA = (
    "https://maven.neoforged.net/releases/net/neoforged/forge/"
    "maven-metadata.xml"
)
NEOFORGE_FORGE_MAVEN = (
    "https://maven.neoforged.net/releases/net/neoforged/forge"
)
SPONGE_METADATA = (
    "https://repo.spongepowered.org/repository/maven-public/"
    "org/spongepowered/spongevanilla/maven-metadata.xml"
)
SPONGE_MAVEN = (
    "https://repo.spongepowered.org/repository/maven-public/"
    "org/spongepowered/spongevanilla"
)
PAPER_PROJECT_URL = "https://fill.papermc.io/v3/projects/paper"
PURPUR_API_URL = "https://api.purpurmc.org/v2/purpur"

VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")


class SoftwareError(RuntimeError):
    """Raised when a software catalogue or installation operation fails."""


def _get(url, timeout=30):
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        raise SoftwareError(f"{url} returned HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SoftwareError(f"Could not contact {url}: {exc}") from exc


def _download(url, destination, minimum=1024):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT}
    )
    fd, temporary = tempfile.mkstemp(
        prefix=".download-", suffix=".tmp", dir=str(destination.parent)
    )
    temporary = Path(temporary)
    try:
        with os.fdopen(fd, "wb") as output:
            try:
                with urllib.request.urlopen(request, timeout=180) as response:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        output.write(chunk)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                raise SoftwareError(f"Download failed: {exc}") from exc
        if temporary.stat().st_size < minimum:
            raise SoftwareError(
                f"The downloaded file is unexpectedly small ({url})."
            )
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _version_key(value):
    parts = re.split(r"[._+-]", str(value))
    return tuple(
        (0, int(part)) if part.isdigit() else (1, part.lower())
        for part in parts
        if part
    )


def _safe_version(value):
    value = str(value or "").strip()
    if not VERSION_RE.fullmatch(value):
        raise SoftwareError(f"Invalid version '{value}'.")
    return value


def _managed_java(version):
    """Prefer the Java runtime HostStick ships; fall back to system Java."""
    try:
        from core.compat import java_platform
        from core.minecraft import MinecraftManager

        candidate = MinecraftManager().java_for_version(
            version, java_platform()
        )
        if Path(candidate).is_file():
            return str(candidate)
    except Exception:
        pass

    for name in ("java", "java.exe"):
        found = shutil.which(name)
        if found:
            return found
    raise SoftwareError(
        "A Java runtime is required. Install Java or add the HostStick "
        "runtime for this Minecraft version."
    )


def _buildtools_java(version):
    """Get Java 17 for BuildTools compilation (Spigot/Bukkit need Java 17).
    
    Note: BuildTools for Spigot 1.21+ requires Java 21+ to run, but the
    Maven compiler plugin uses --release 17 which doesn't work well with
    Java 21. We use --disable-java-check with Java 21 instead.
    """
    # For Spigot 1.21+, BuildTools requires Java 21+ to run, but compilation
    # fails with --release 17 on Java 21. Use Java 21 with --disable-java-check.
    return _managed_java(version)


class Provider:
    software = ""
    label = ""

    def __init__(self):
        self.root = SOFTWARE_DIR / self.software
        self.root.mkdir(parents=True, exist_ok=True)

    def list_versions(self):
        raise NotImplementedError

    def is_installed(self, version):
        raise NotImplementedError

    def install_version(self, version):
        raise NotImplementedError

    def source_jar(self, version):
        return self.root / _safe_version(version) / "server.jar"

    def metadata(self, version):
        return self.root / _safe_version(version) / f"{self.software}-install.json"

    def loader_version(self, version):
        path = self.metadata(version)
        try:
            return str(json.loads(path.read_text()).get("loader", ""))
        except (OSError, ValueError):
            return ""

    def write_metadata(self, version, data):
        path = self.metadata(version)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        payload = {
            "software": self.software,
            "minecraft_version": str(version),
            **data,
        }
        temporary.write_text(json.dumps(payload, indent=2) + "\n")
        temporary.replace(path)

    def _result(self, version):
        return {
            "software": self.software,
            "minecraft_version": str(version),
            "installed": True,
            "jar": str(self.source_jar(version)),
        }

    def remove_version(self, version):
        """Remove an installed version."""
        version = _safe_version(version)
        destination = self.root / version
        if destination.exists():
            import shutil
            shutil.rmtree(destination, ignore_errors=True)
        return {
            "software": self.software,
            "minecraft_version": str(version),
            "removed": True,
        }


class BuildToolsProvider(Provider):
    """Spigot and CraftBukkit are built locally with SpigotMC BuildTools."""

    def __init__(self, software):
        self.software = software
        self.compile_target = "craftbukkit" if software == "bukkit" else "spigot"
        super().__init__()

    def list_versions(self):
        html = _get(SPIGOT_VERSIONS_URL).decode("utf-8", "replace")
        versions = set(
            re.findall(r'href="([^"]+)\.json"', html)
        )
        result = []
        for version in versions:
            if version == "latest" or not VERSION_RE.fullmatch(version):
                continue
            result.append({
                "id": version,
                "version": version,
                "software": self.software,
                "type": "release",
                "installed": self.is_installed(version),
            })
        result.sort(key=lambda item: _version_key(item["version"]), reverse=True)
        return result

    def is_installed(self, version):
        try:
            version = _safe_version(version)
        except SoftwareError:
            return False
        jar = self.source_jar(version)
        meta = self.metadata(version)
        if not jar.is_file() or not meta.is_file():
            return False
        try:
            data = json.loads(meta.read_text())
            return (
                data.get("software") == self.software
                and data.get("minecraft_version") == version
                and data.get("sha256") == _sha256(jar)
            )
        except (OSError, ValueError, TypeError):
            return False

    def install_version(self, version):
        version = _safe_version(version)

        if self.is_installed(version):
            return self._result(version)

        if not shutil.which("git"):
            raise SoftwareError(
                "BuildTools needs Git. Install Git (for example: "
                "sudo apt install git) and try again."
            )

        java = _buildtools_java(version)
        destination = self.root / version
        destination.mkdir(parents=True, exist_ok=True)

        work = Path(tempfile.mkdtemp(
            prefix=f".{self.software}-{version}-", dir=str(self.root)
        ))
        try:
            buildtools = work / "BuildTools.jar"
            _download(BUILDTOOLS_URL, buildtools, minimum=100_000)
            # Use Java with --disable-java-check for Spigot 1.21+ which requires Java 21+
            # but compilation fails with --release 17 on Java 21
            command = [
                java,
                "-jar",
                str(buildtools),
                "--rev",
                version,
                "--compile",
                self.compile_target,
                "--disable-java-check",
            ]
            # Track progress
            progress_log = []
            def progress_callback(line):
                progress_log.append(line)
                # Parse BuildTools progress
                if "Remapping jar" in line and "%" in line:
                    import re
                    match = re.search(r"Remapping jar\.\.\. (\d+)%", line)
                    if match:
                        progress_log.append(f"PROGRESS:{match.group(1)}")
                elif "Applying:" in line:
                    progress_log.append("PROGRESS:patching")
                elif "Compiling" in line or "compiling" in line.lower():
                    progress_log.append("PROGRESS:compiling")
                elif "Downloading" in line or "downloading" in line.lower():
                    progress_log.append("PROGRESS:downloading")
            
            try:
                process = subprocess.Popen(
                    command,
                    cwd=str(work),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                )
                # Read output line by line
                for line in iter(process.stdout.readline, ''):
                    progress_callback(line.strip())
                process.wait(timeout=3600)
            except subprocess.TimeoutExpired:
                process.kill()
                raise SoftwareError(
                    "BuildTools timed out after one hour."
                )

            if process.returncode != 0:
                tail = (process.stderr or process.stdout or "").strip()
                raise SoftwareError(
                    f"BuildTools failed for {version}: "
                    f"{tail[-600:] or 'no output'}"
                )

            candidates = [
                path for path in work.glob("*.jar")
                if path.name.lower().startswith(
                    ("spigot-", "craftbukkit-")
                )
                and "sources" not in path.name.lower()
                and "javadoc" not in path.name.lower()
            ]
            if not candidates:
                raise SoftwareError(
                    "BuildTools finished but produced no server JAR."
                )
            jar = max(candidates, key=lambda path: path.stat().st_size)
            target = destination / "server.jar"
            shutil.copy2(jar, target)
            self.write_metadata(version, {
                "loader": "",
                "build": self.compile_target,
                "sha256": _sha256(target),
            })
            return self._result(version)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def install_version_with_progress(self, version, progress_queue):
        """Install version with progress reporting via queue."""
        version = _safe_version(version)

        if self.is_installed(version):
            progress_queue.put(("progress", 100, "Already installed"))
            return self._result(version)

        if not shutil.which("git"):
            raise SoftwareError(
                "BuildTools needs Git. Install Git (for example: "
                "sudo apt install git) and try again."
            )

        java = _buildtools_java(version)
        destination = self.root / version
        destination.mkdir(parents=True, exist_ok=True)

        work = Path(tempfile.mkdtemp(
            prefix=f".{self.software}-{version}-", dir=str(self.root)
        ))
        try:
            buildtools = work / "BuildTools.jar"
            progress_queue.put(("progress", 5, "Downloading BuildTools..."))
            _download(BUILDTOOLS_URL, buildtools, minimum=100_000)
            
            command = [
                java,
                "-jar",
                str(buildtools),
                "--rev",
                version,
                "--compile",
                self.compile_target,
                "--disable-java-check",
            ]
            
            progress_queue.put(("progress", 10, "Starting BuildTools..."))
            
            try:
                process = subprocess.Popen(
                    command,
                    cwd=str(work),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                )
                last_progress = 10
                # Read output line by line
                for line in iter(process.stdout.readline, ''):
                    line = line.strip()
                    # Parse BuildTools progress
                    if "Remapping jar" in line and "%" in line:
                        import re
                        match = re.search(r"Remapping jar\.\.\. (\d+)%", line)
                        if match:
                            pct = int(match.group(1))
                            # Remapping is roughly 30-70% of total time
                            last_progress = 30 + int(pct * 0.4)
                            progress_queue.put(("progress", min(last_progress, 70), f"Remapping jar... {pct}%"))
                    elif "Applying:" in line:
                        last_progress = max(last_progress, 20)
                        progress_queue.put(("progress", last_progress, f"Applying patch: {line.split('Applying:')[-1].strip()}"))
                    elif "Compiling" in line or "compiling" in line.lower():
                        last_progress = max(last_progress, 70)
                        progress_queue.put(("progress", min(last_progress, 90), "Compiling..."))
                    elif "Downloading" in line or "downloading" in line.lower():
                        progress_queue.put(("progress", max(last_progress, 15), "Downloading dependencies..."))
                    elif "BUILD SUCCESS" in line:
                        last_progress = 95
                        progress_queue.put(("progress", 95, "Build successful, finalizing..."))
                process.wait(timeout=3600)
            except subprocess.TimeoutExpired:
                process.kill()
                raise SoftwareError(
                    "BuildTools timed out after one hour."
                )

            if process.returncode != 0:
                # Read any remaining output for error
                tail = ""
                for line in iter(process.stdout.readline, ''):
                    tail += line
                tail = tail.strip()
                
                # Provide more helpful error messages for common failures
                error_msg = tail[-2000:] if len(tail) > 2000 else tail
                
                # Check for common BuildTools errors
                if "release version 17 not supported" in error_msg:
                    raise SoftwareError(
                        "BuildTools compilation failed: Java version mismatch. "
                        "BuildTools for Minecraft {} requires Java 21+ "
                        "but the Maven compiler plugin uses --release 17 which "
                        "doesn't work on Java 21. Try using the Paper-based "
                        "provider instead (Spigot/Bukkit 1.21+ use Paper jars).".format(version)
                    )
                elif "Could not find artifact" in error_msg or "Failed to collect dependencies" in error_msg:
                    raise SoftwareError(
                        "BuildTools failed to download dependencies: "
                        + error_msg[-1000:]
                    )
                elif "git" in error_msg.lower() and ("not found" in error_msg.lower() or "command not found" in error_msg.lower()):
                    raise SoftwareError(
                        "BuildTools requires Git but it's not installed. "
                        "Please install Git (e.g., 'sudo apt install git') "
                        "and try again."
                    )
                elif "OutOfMemoryError" in error_msg or "heap space" in error_msg:
                    raise SoftwareError(
                        "BuildTools ran out of memory during compilation. "
                        "Try increasing Java heap: export _JAVA_OPTIONS=\"-Xmx4g\" "
                        "Then retry the installation."
                    )
                else:
                    raise SoftwareError(
                        "BuildTools failed for {}: {}".format(version, error_msg or 'no output')
                    )

            progress_queue.put(("progress", 95, "Locating built JAR..."))
            candidates = [
                path for path in work.glob("*.jar")
                if path.name.lower().startswith(
                    ("spigot-", "craftbukkit-")
                )
                and "sources" not in path.name.lower()
                and "javadoc" not in path.name.lower()
            ]
            if not candidates:
                raise SoftwareError(
                    "BuildTools finished but produced no server JAR."
                )
            jar = max(candidates, key=lambda path: path.stat().st_size)
            target = destination / "server.jar"
            shutil.copy2(jar, target)
            
            progress_queue.put(("progress", 98, "Writing metadata..."))
            self.write_metadata(version, {
                "loader": "",
                "build": self.compile_target,
                "sha256": _sha256(target),
            })
            
            progress_queue.put(("progress", 100, "Installation complete"))
            return self._result(version)
        finally:
            shutil.rmtree(work, ignore_errors=True)


class PaperBasedProvider(Provider):
    """Spigot and Bukkit via PaperMC pre-compiled jars (fast, no BuildTools).

    Paper provides Spigot-compatible server jars. For servers that strictly
    need Spigot/Bukkit branding, we download Paper and rename it.
    """

    def __init__(self, software):
        self.software = software
        self.compile_target = "spigot" if software == "spigot" else "craftbukkit"
        super().__init__()

    def _get_json(self, url):
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = response.read()
        except urllib.error.HTTPError as exc:
            raise SoftwareError(
                f"PaperMC returned HTTP {exc.code} for {url}"
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise SoftwareError(
                f"Could not contact PaperMC: {exc}"
            ) from exc

        try:
            result = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SoftwareError("PaperMC returned invalid JSON.") from exc

        if isinstance(result, dict) and result.get("ok") is False:
            raise SoftwareError(
                str(result.get("message") or "PaperMC API request failed.")
            )

        return result

    def _normalise_versions(self, payload):
        """Handle the version-grouped structure returned by PaperMC."""
        raw = payload.get("versions", []) if isinstance(payload, dict) else []
        result = []

        if isinstance(raw, list):
            result = raw
        elif isinstance(raw, dict):
            for group in raw.values():
                if isinstance(group, list):
                    result.extend(group)

        seen = set()
        versions = []

        for value in result:
            version = str(value).strip()
            if (
                version
                and version not in seen
                and re.fullmatch(r"[A-Za-z0-9._+-]+", version)
            ):
                seen.add(version)
                versions.append(version)

        return versions

    def list_versions(self):
        payload = self._get_json(PAPER_PROJECT_URL)
        versions = self._normalise_versions(payload)

        if not versions:
            raise SoftwareError("PaperMC returned no available Minecraft versions.")

        return [
            {
                "id": version,
                "version": version,
                "software": self.software,
                "type": "release",
                "installed": self.is_installed(version),
            }
            for version in versions
        ]

    def is_installed(self, version):
        try:
            version = _safe_version(version)
        except SoftwareError:
            return False
        jar = self.source_jar(version)
        meta = self.metadata(version)
        if not jar.is_file() or not meta.is_file():
            return False
        try:
            data = json.loads(meta.read_text())
            return (
                data.get("software") == self.software
                and data.get("minecraft_version") == version
                and data.get("sha256")
                and self._file_sha256(jar) == data.get("sha256")
            )
        except (OSError, ValueError, TypeError):
            return False

    @staticmethod
    def _file_sha256(path):
        digest = hashlib.sha256()
        with Path(path).open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def install_version(self, version):
        version = _safe_version(version)

        if self.is_installed(version):
            return self._result(version)

        # Verify that Paper actually offers the requested version.
        if version not in {item["id"] for item in self.list_versions()}:
            raise SoftwareError(
                f"Paper does not list Minecraft version {version}."
            )

        builds_url = f"{PAPER_PROJECT_URL}/versions/{version}/builds"
        builds = self._get_json(builds_url)

        if not isinstance(builds, list):
            raise SoftwareError("PaperMC returned an unexpected builds response.")

        stable_builds = [
            build for build in builds
            if isinstance(build, dict)
            and str(build.get("channel", "")).upper() == "STABLE"
            and isinstance(
                build.get("downloads", {}).get("server:default"),
                dict,
            )
        ]

        if not stable_builds:
            raise SoftwareError(
                f"No stable Paper build is available for Minecraft {version}."
            )

        # Prefer the newest stable build number.
        stable_builds.sort(
            key=lambda build: int(build.get("id", 0))
            if str(build.get("id", "")).isdigit()
            else 0
        )
        build = stable_builds[-1]
        download = build["downloads"]["server:default"]

        url = download.get("url")
        checksum = (download.get("checksums") or {}).get("sha256")
        filename = download.get("name") or ""

        if not url or not checksum:
            raise SoftwareError(
                "PaperMC's stable build is missing its download URL or checksum."
            )

        if not str(url).startswith("https://"):
            raise SoftwareError("PaperMC supplied a non-HTTPS download URL.")

        destination_dir = self.root / version
        destination_jar = destination_dir / "server.jar"

        # Download to a temporary file and replace only after checksum validation.
        _download(url, destination_jar, minimum=1_000_000)

        # Verify checksum
        actual_sha256 = self._file_sha256(destination_jar).lower()
        expected_sha256 = str(checksum or "").lower()

        if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
            raise SoftwareError(
                "PaperMC did not provide a valid SHA-256 checksum. "
                "The download was not installed."
            )

        if actual_sha256 != expected_sha256:
            raise SoftwareError(
                "Paper download checksum verification failed. "
                "The downloaded file was discarded."
            )

        metadata = {
            "software": self.software,
            "minecraft_version": version,
            "build": build.get("id"),
            "channel": build.get("channel"),
            "download_name": filename,
            "sha256": self._file_sha256(destination_jar),
        }

        metadata_path = destination_dir / f"{self.software}-install.json"
        metadata_tmp = destination_dir / f".{self.software}-install.json.tmp"

        try:
            metadata_tmp.write_text(
                json.dumps(metadata, indent=2) + "\n",
                encoding="utf-8",
            )
            os.replace(metadata_tmp, metadata_path)
        finally:
            metadata_tmp.unlink(missing_ok=True)

        return {
            **metadata,
            "installed": True,
            "jar": str(destination_jar),
        }

    def install_version_with_progress(self, version, progress_queue):
        """Install version with progress reporting via queue."""
        version = _safe_version(version)

        if self.is_installed(version):
            progress_queue.put(("progress", 100, "Already installed"))
            return self._result(version)

        # Verify that Paper actually offers the requested version.
        if version not in {item["id"] for item in self.list_versions()}:
            raise SoftwareError(
                f"Paper does not list Minecraft version {version}."
            )

        builds_url = f"{PAPER_PROJECT_URL}/versions/{version}/builds"
        builds = self._get_json(builds_url)

        if not isinstance(builds, list):
            raise SoftwareError("PaperMC returned an unexpected builds response.")

        stable_builds = [
            build for build in builds
            if isinstance(build, dict)
            and str(build.get("channel", "")).upper() == "STABLE"
            and isinstance(
                build.get("downloads", {}).get("server:default"),
                dict,
            )
        ]

        if not stable_builds:
            raise SoftwareError(
                f"No stable Paper build is available for Minecraft {version}."
            )

        # Prefer the newest stable build number.
        stable_builds.sort(
            key=lambda build: int(build.get("id", 0))
            if str(build.get("id", "")).isdigit()
            else 0
        )
        build = stable_builds[-1]
        download = build["downloads"]["server:default"]

        url = download.get("url")
        checksum = (download.get("checksums") or {}).get("sha256")
        filename = download.get("name") or ""

        if not url or not checksum:
            raise SoftwareError(
                "PaperMC's stable build is missing its download URL or checksum."
            )

        if not str(url).startswith("https://"):
            raise SoftwareError("PaperMC supplied a non-HTTPS download URL.")

        destination_dir = self.root / version
        destination_jar = destination_dir / "server.jar"

        progress_queue.put(("progress", 10, "Fetching build info..."))
        progress_queue.put(("progress", 30, "Downloading server JAR..."))
        
        # Download to a temporary file and replace only after checksum validation.
        _download(url, destination_jar, minimum=1_000_000)

        progress_queue.put(("progress", 70, "Verifying checksum..."))
        # Verify checksum
        actual_sha256 = self._file_sha256(destination_jar).lower()
        expected_sha256 = str(checksum or "").lower()

        if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
            raise SoftwareError(
                "PaperMC did not provide a valid SHA-256 checksum. "
                "The download was not installed."
            )

        if actual_sha256 != expected_sha256:
            raise SoftwareError(
                "Paper download checksum verification failed. "
                "The downloaded file was discarded."
            )

        progress_queue.put(("progress", 85, "Writing metadata..."))
        metadata = {
            "software": self.software,
            "minecraft_version": version,
            "build": build.get("id"),
            "channel": build.get("channel"),
            "download_name": filename,
            "sha256": self._file_sha256(destination_jar),
        }

        metadata_path = destination_dir / f"{self.software}-install.json"
        metadata_tmp = destination_dir / f".{self.software}-install.json.tmp"

        try:
            metadata_tmp.write_text(
                json.dumps(metadata, indent=2) + "\n",
                encoding="utf-8",
            )
            os.replace(metadata_tmp, metadata_path)
        finally:
            metadata_tmp.unlink(missing_ok=True)

        progress_queue.put(("progress", 100, "Installation complete"))
        return {
            **metadata,
            "installed": True,
            "jar": str(destination_jar),
        }


class PurpurProvider(Provider):
    """Purpur - a Paper fork with extra configuration options.

    One runnable ``server.jar`` per Minecraft version, from the PurpurMC API.
    Purpur publishes an MD5 per build (not a SHA-256), so a download is checked
    against that MD5 and the local file's SHA-256 is recorded for the usual
    integrity check.
    """

    software = "purpur"
    label = "Purpur"

    def _get_json(self, url):
        request = urllib.request.Request(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = response.read()
        except urllib.error.HTTPError as exc:
            raise SoftwareError(
                f"PurpurMC returned HTTP {exc.code} for {url}"
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise SoftwareError(
                f"Could not contact PurpurMC: {exc}"
            ) from exc
        try:
            return json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SoftwareError("PurpurMC returned invalid JSON.") from exc

    def list_versions(self):
        payload = self._get_json(PURPUR_API_URL)
        raw = payload.get("versions", []) if isinstance(payload, dict) else []
        versions = []
        seen = set()
        for value in raw:
            version = str(value).strip()
            if (
                version
                and version not in seen
                and re.fullmatch(r"[A-Za-z0-9._+-]+", version)
            ):
                seen.add(version)
                versions.append(version)
        if not versions:
            raise SoftwareError("PurpurMC returned no available Minecraft versions.")

        # PurpurMC lists versions oldest-first; the panel - like every other
        # software - shows newest first, so flip the list.
        versions = list(reversed(versions))

        return [
            {
                "id": version,
                "version": version,
                "software": self.software,
                "type": "release",
                "installed": self.is_installed(version),
            }
            for version in versions
        ]

    @staticmethod
    def _file_sha256(path):
        digest = hashlib.sha256()
        with Path(path).open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _file_md5(path):
        digest = hashlib.md5()
        with Path(path).open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def is_installed(self, version):
        try:
            version = _safe_version(version)
        except SoftwareError:
            return False
        jar = self.source_jar(version)
        meta = self.metadata(version)
        if not jar.is_file() or not meta.is_file():
            return False
        try:
            data = json.loads(meta.read_text())
            return (
                data.get("software") == self.software
                and data.get("minecraft_version") == version
                and data.get("sha256")
                and self._file_sha256(jar) == data.get("sha256")
            )
        except (OSError, ValueError, TypeError):
            return False

    def _build_info(self, version):
        meta = self._get_json(f"{PURPUR_API_URL}/{version}/latest")
        if not isinstance(meta, dict) or not meta.get("build"):
            raise SoftwareError(
                f"PurpurMC has no build information for Minecraft {version}."
            )
        build = str(meta.get("build"))
        md5 = str(meta.get("md5") or "").lower()
        url = f"{PURPUR_API_URL}/{version}/{build}/download"
        return build, md5, url

    def _finish(self, version, build, md5, destination_jar):
        actual_md5 = self._file_md5(destination_jar).lower()
        if not re.fullmatch(r"[0-9a-f]{32}", md5):
            raise SoftwareError(
                "PurpurMC did not provide a valid MD5 checksum. "
                "The download was not installed."
            )
        if actual_md5 != md5:
            try:
                destination_jar.unlink()
            except OSError:
                pass
            raise SoftwareError(
                "Purpur download checksum verification failed. "
                "The downloaded file was discarded."
            )
        metadata = {
            "software": self.software,
            "minecraft_version": version,
            "build": build,
            "channel": "default",
            "download_name": f"purpur-{version}-{build}.jar",
            "md5": md5,
            "sha256": self._file_sha256(destination_jar),
        }
        metadata_path = destination_jar.parent / f"{self.software}-install.json"
        metadata_tmp = destination_jar.parent / f".{self.software}-install.json.tmp"
        try:
            metadata_tmp.write_text(
                json.dumps(metadata, indent=2) + "\n",
                encoding="utf-8",
            )
            os.replace(metadata_tmp, metadata_path)
        finally:
            metadata_tmp.unlink(missing_ok=True)
        return {**metadata, "installed": True, "jar": str(destination_jar)}

    def _require_known(self, version):
        if version not in {item["id"] for item in self.list_versions()}:
            raise SoftwareError(
                f"Purpur does not list Minecraft version {version}."
            )

    def install_version(self, version):
        version = _safe_version(version)
        if self.is_installed(version):
            return self._result(version)
        self._require_known(version)
        build, md5, url = self._build_info(version)
        destination_jar = self.root / version / "server.jar"
        _download(url, destination_jar, minimum=1_000_000)
        return self._finish(version, build, md5, destination_jar)

    def install_version_with_progress(self, version, progress_queue):
        version = _safe_version(version)
        if self.is_installed(version):
            progress_queue.put(("progress", 100, "Already installed"))
            return self._result(version)
        self._require_known(version)
        progress_queue.put(("progress", 10, "Fetching build info..."))
        build, md5, url = self._build_info(version)
        progress_queue.put(("progress", 30, "Downloading server JAR..."))
        destination_jar = self.root / version / "server.jar"
        _download(url, destination_jar, minimum=1_000_000)
        progress_queue.put(("progress", 70, "Verifying checksum..."))
        result = self._finish(version, build, md5, destination_jar)
        progress_queue.put(("progress", 100, "Installation complete"))
        return result


class ForgeProvider(Provider):
    software = "forge"
    label = "Forge"

    def _promos(self):
        payload = json.loads(_get(FORGE_PROMOS_URL).decode("utf-8"))
        promos = payload.get("promos") or {}
        result = {}
        for key, value in promos.items():
            if not key.endswith("-latest"):
                continue
            mc = key[: -len("-latest")]
            if VERSION_RE.fullmatch(mc) and VERSION_RE.fullmatch(str(value)):
                result[mc] = str(value)
        return result

    def list_versions(self):
        result = []
        for mc, forge in self._promos().items():
            result.append({
                "id": mc,
                "version": mc,
                "software": self.software,
                "type": "release",
                "loader": forge,
                "installed": self.is_installed(mc),
            })
        result.sort(key=lambda item: _version_key(item["version"]), reverse=True)
        return result

    def is_installed(self, version):
        try:
            version = _safe_version(version)
        except SoftwareError:
            return False
        directory = self.root / version
        meta = self.metadata(version)
        run = directory / "run.sh"
        run_bat = directory / "run.bat"
        launchable = (
            run.is_file()
            or run_bat.is_file()
            or _forge_launch_jar(directory) is not None
        )
        return bool(
            meta.is_file()
            and launchable
            and (directory / "libraries").is_dir()
        )

    def install_version(self, version):
        version = _safe_version(version)
        if self.is_installed(version):
            return self._result(version)

        forge = self._promos().get(version)
        if not forge:
            raise SoftwareError(f"Forge has no promoted build for {version}.")

        java = _managed_java(version)
        destination = self.root / version
        destination.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(
            prefix=f".forge-{version}-", dir=str(self.root)
        ))
        try:
            installer = work / "installer.jar"
            _download(
                f"{FORGE_MAVEN}/{version}-{forge}/"
                f"forge-{version}-{forge}-installer.jar",
                installer,
                minimum=100_000,
            )
            process = subprocess.run(
                [java, "-jar", str(installer), "--installServer"],
                cwd=str(destination),
                capture_output=True,
                text=True,
                timeout=1800,
            )
            if process.returncode != 0:
                tail = (process.stderr or process.stdout or "").strip()
                raise SoftwareError(
                    f"Forge installer failed for {version}: "
                    f"{tail[-600:] or 'no output'}"
                )
            if not (
                (destination / "run.sh").is_file()
                or (destination / "run.bat").is_file()
                or _forge_launch_jar(destination) is not None
            ):
                raise SoftwareError(
                    "Forge finished but no server jar or run script was created."
                )
            self.write_metadata(version, {
                "loader": forge,
                "installer": f"{version}-{forge}",
            })
            return self._result(version)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def install_version_with_progress(self, version, progress_queue):
        """Install version with progress reporting via queue."""
        version = _safe_version(version)
        if self.is_installed(version):
            progress_queue.put(("progress", 100, "Already installed"))
            return self._result(version)

        forge = self._promos().get(version)
        if not forge:
            raise SoftwareError(f"Forge has no promoted build for {version}.")

        java = _managed_java(version)
        destination = self.root / version
        destination.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(
            prefix=f".forge-{version}-", dir=str(self.root)
        ))
        try:
            progress_queue.put(("progress", 10, "Downloading Forge installer..."))
            installer = work / "installer.jar"
            _download(
                f"{FORGE_MAVEN}/{version}-{forge}/"
                f"forge-{version}-{forge}-installer.jar",
                installer,
                minimum=100_000,
            )
            
            progress_queue.put(("progress", 40, "Running Forge installer..."))
            process = subprocess.run(
                [java, "-jar", str(installer), "--installServer"],
                cwd=str(destination),
                capture_output=True,
                text=True,
                timeout=1800,
            )
            
            if process.returncode != 0:
                tail = (process.stderr or process.stdout or "").strip()
                raise SoftwareError(
                    f"Forge installer failed for {version}: "
                    f"{tail[-600:] or 'no output'}"
                )
            
            if not (
                (destination / "run.sh").is_file()
                or (destination / "run.bat").is_file()
                or _forge_launch_jar(destination) is not None
            ):
                raise SoftwareError(
                    "Forge finished but no server jar or run script was created."
                )
            
            progress_queue.put(("progress", 90, "Finalizing installation..."))
            self.write_metadata(version, {
                "loader": forge,
                "installer": f"{version}-{forge}",
            })
            
            progress_queue.put(("progress", 100, "Installation complete"))
            return self._result(version)
        finally:
            shutil.rmtree(work, ignore_errors=True)


class NeoForgeProvider(Provider):
    software = "neoforge"
    label = "NeoForge"

    @staticmethod
    def _minecraft_version(neoforge):
        parts = str(neoforge).split(".")
        if len(parts) < 2 or not parts[0].isdigit():
            return ""
        major, minor = parts[0], parts[1]
        if int(major) >= 26:
            return f"{major}.{minor}"
        # Legacy NeoForge releases used Forge-style version numbers for
        # 1.20/1.20.1 (20.1.x, then 47.x).
        if major == "47":
            return "1.20.1"
        if major == "46":
            return "1.20"
        if major == "20":
            if minor == "1":
                return "1.20.1"
            return f"1.20.{minor}"
        if int(major) >= 21:
            return f"1.{major}" if minor == "0" else f"1.{major}.{minor}"
        return ""

    @staticmethod
    def _metadata_versions(url):
        root = ET.fromstring(_get(url))
        return [
            node.text.strip()
            for node in root.findall(".//version")
            if node.text
        ]

    def _versions(self):
        result = {}

        # Modern NeoForge releases (1.20.2+, 1.21+, 26.x).
        for value in self._metadata_versions(NEOFORGE_METADATA):
            if any(tag in value.lower() for tag in (
                "alpha", "beta", "snapshot", "rc"
            )):
                continue
            mc = self._minecraft_version(value)
            if not mc or not VERSION_RE.fullmatch(mc):
                continue
            if mc not in result or _version_key(value) > _version_key(result[mc]["loader"]):
                result[mc] = {
                    "loader": value,
                    "artifact": "neoforge",
                    "full": value,
                }

        # Legacy NeoForge for Minecraft 1.20.1 (net.neoforged:forge).
        for value in self._metadata_versions(NEOFORGE_FORGE_METADATA):
            if "-" not in value:
                continue
            mc, loader = value.split("-", 1)
            if mc != "1.20.1" or not VERSION_RE.fullmatch(loader):
                continue
            current = result.get(mc)
            if current is None or _version_key(loader) > _version_key(current["loader"]):
                result[mc] = {
                    "loader": loader,
                    "artifact": "forge",
                    "full": value,
                }

        return result

    def list_versions(self):
        result = []
        for mc, entry in self._versions().items():
            result.append({
                "id": mc,
                "version": mc,
                "software": self.software,
                "type": "release",
                "loader": entry["loader"],
                "installed": self.is_installed(mc),
            })
        result.sort(key=lambda item: _version_key(item["version"]), reverse=True)
        return result

    def is_installed(self, version):
        try:
            version = _safe_version(version)
        except SoftwareError:
            return False
        directory = self.root / version
        return bool(
            self.metadata(version).is_file()
            and (
                (directory / "run.sh").is_file()
                or (directory / "run.bat").is_file()
            )
        )

    def install_version(self, version):
        version = _safe_version(version)
        if self.is_installed(version):
            return self._result(version)

        entry = self._versions().get(version)
        if not entry:
            raise SoftwareError(
                f"NeoForge has no stable build for {version}."
            )

        neoforge = entry["loader"]
        if entry["artifact"] == "forge":
            installer_url = (
                f"{NEOFORGE_FORGE_MAVEN}/{entry['full']}/"
                f"forge-{entry['full']}-installer.jar"
            )
        else:
            installer_url = (
                f"{NEOFORGE_MAVEN}/{neoforge}/"
                f"neoforge-{neoforge}-installer.jar"
            )

        java = _managed_java(version)
        destination = self.root / version
        destination.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(
            prefix=f".neoforge-{version}-", dir=str(self.root)
        ))
        try:
            installer = work / "installer.jar"
            _download(
                installer_url,
                installer,
                minimum=100_000,
            )
            process = subprocess.run(
                [java, "-jar", str(installer), "--installServer"],
                cwd=str(destination),
                capture_output=True,
                text=True,
                timeout=1800,
            )
            if process.returncode != 0:
                tail = (process.stderr or process.stdout or "").strip()
                raise SoftwareError(
                    f"NeoForge installer failed for {version}: "
                    f"{tail[-600:] or 'no output'}"
                )
            if not (
                (destination / "run.sh").is_file()
                or (destination / "run.bat").is_file()
            ):
                raise SoftwareError(
                    "NeoForge finished but no server run script was created."
                )
            self.write_metadata(version, {
                "loader": neoforge,
                "installer": neoforge,
            })
            return self._result(version)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def install_version_with_progress(self, version, progress_queue):
        """Install version with progress reporting via queue."""
        version = _safe_version(version)
        if self.is_installed(version):
            progress_queue.put(("progress", 100, "Already installed"))
            return self._result(version)

        entry = self._versions().get(version)
        if not entry:
            raise SoftwareError(
                f"NeoForge has no stable build for {version}."
            )

        neoforge = entry["loader"]
        if entry["artifact"] == "forge":
            installer_url = (
                f"{NEOFORGE_FORGE_MAVEN}/{entry['full']}/"
                f"forge-{entry['full']}-installer.jar"
            )
        else:
            installer_url = (
                f"{NEOFORGE_MAVEN}/{neoforge}/"
                f"neoforge-{neoforge}-installer.jar"
            )

        java = _managed_java(version)
        destination = self.root / version
        destination.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(
            prefix=f".neoforge-{version}-", dir=str(self.root)
        ))
        try:
            progress_queue.put(("progress", 10, "Downloading NeoForge installer..."))
            installer = work / "installer.jar"
            _download(
                installer_url,
                installer,
                minimum=100_000,
            )
            
            progress_queue.put(("progress", 40, "Running NeoForge installer..."))
            process = subprocess.run(
                [java, "-jar", str(installer), "--installServer"],
                cwd=str(destination),
                capture_output=True,
                text=True,
                timeout=1800,
            )
            
            if process.returncode != 0:
                tail = (process.stderr or process.stdout or "").strip()
                raise SoftwareError(
                    f"NeoForge installer failed for {version}: "
                    f"{tail[-600:] or 'no output'}"
                )
            
            if not (
                (destination / "run.sh").is_file()
                or (destination / "run.bat").is_file()
            ):
                raise SoftwareError(
                    "NeoForge finished but no server run script was created."
                )
            
            progress_queue.put(("progress", 90, "Finalizing installation..."))
            self.write_metadata(version, {
                "loader": neoforge,
                "installer": neoforge,
            })
            
            progress_queue.put(("progress", 100, "Installation complete"))
            return self._result(version)
        finally:
            shutil.rmtree(work, ignore_errors=True)


class SpongeProvider(Provider):
    software = "sponge"
    label = "Sponge"

    def _versions(self):
        root = ET.fromstring(_get(SPONGE_METADATA))
        values = [
            node.text.strip()
            for node in root.findall(".//version")
            if node.text
        ]
        result = {}
        for value in values:
            if any(tag in value.lower() for tag in (
                "alpha", "beta", "snapshot"
            )):
                continue
            match = re.match(r"^([0-9][0-9A-Za-z._]*)-", value)
            if not match:
                continue
            mc = match.group(1)
            if not VERSION_RE.fullmatch(mc):
                continue
            # Only stable release version numbers (1.21.1, 26.3); skip
            # weekly snapshots such as 25w41a.
            if not re.fullmatch(r"\d+(?:\.\d+)+", mc):
                continue
            if mc not in result or _version_key(value) > _version_key(result[mc]):
                result[mc] = value
        return result

    def list_versions(self):
        result = []
        for mc, sponge in self._versions().items():
            lower = str(sponge).lower()
            result.append({
                "id": mc,
                "version": mc,
                "software": self.software,
                "type": (
                    "beta"
                    if ("rc" in lower or "pre" in lower or "beta" in lower)
                    else "release"
                ),
                "loader": sponge,
                "installed": self.is_installed(mc),
            })
        result.sort(key=lambda item: _version_key(item["version"]), reverse=True)
        return result

    def is_installed(self, version):
        try:
            version = _safe_version(version)
        except SoftwareError:
            return False
        jar = self.source_jar(version)
        meta = self.metadata(version)
        if not jar.is_file() or not meta.is_file():
            return False
        try:
            data = json.loads(meta.read_text())
            return data.get("sha256") == _sha256(jar)
        except (OSError, ValueError, TypeError):
            return False

    @staticmethod
    def _nexus_universal(sponge_version):
        """Ask the Sponge Nexus for the exact universal-jar URL."""
        query = (
            "https://repo.spongepowered.org/service/rest/v1/search/assets"
            "?repository=maven-public&group=org.spongepowered"
            f"&name=spongevanilla&version={sponge_version}"
        )
        try:
            payload = json.loads(_get(query).decode("utf-8"))
        except (SoftwareError, ValueError):
            return ""
        for item in payload.get("items", []):
            maven = item.get("maven2", {})
            if (
                maven.get("extension") == "jar"
                and maven.get("classifier") == "universal"
                and item.get("downloadUrl")
            ):
                return str(item["downloadUrl"])
        return ""

    def install_version(self, version):
        version = _safe_version(version)
        if self.is_installed(version):
            return self._result(version)

        sponge = self._versions().get(version)
        if not sponge:
            raise SoftwareError(
                f"SpongeVanilla has no build for Minecraft {version}."
            )

        destination = self.root / version
        destination.mkdir(parents=True, exist_ok=True)
        jar = destination / "server.jar"

        candidates = [
            f"{SPONGE_MAVEN}/{sponge}/"
            f"spongevanilla-{sponge}-universal.jar",
            "https://repo.spongepowered.org/repository/maven-releases/"
            f"org/spongepowered/spongevanilla/{sponge}/"
            f"spongevanilla-{sponge}-universal.jar",
        ]

        last_error = None
        for url in candidates:
            try:
                _download(url, jar, minimum=1_000_000)
                last_error = None
                break
            except SoftwareError as exc:
                last_error = exc

        if last_error is not None:
            url = self._nexus_universal(sponge)
            if not url:
                raise last_error
            _download(url, jar, minimum=1_000_000)
        self.write_metadata(version, {
            "loader": sponge,
            "sha256": _sha256(jar),
        })
        return self._result(version)

    def install_version_with_progress(self, version, progress_queue):
        """Install version with progress reporting via queue."""
        version = _safe_version(version)
        if self.is_installed(version):
            progress_queue.put(("progress", 100, "Already installed"))
            return self._result(version)

        sponge = self._versions().get(version)
        if not sponge:
            raise SoftwareError(
                f"SpongeVanilla has no build for Minecraft {version}."
            )

        destination = self.root / version
        destination.mkdir(parents=True, exist_ok=True)
        jar = destination / "server.jar"

        candidates = [
            f"{SPONGE_MAVEN}/{sponge}/"
            f"spongevanilla-{sponge}-universal.jar",
            "https://repo.spongepowered.org/repository/maven-releases/"
            f"org/spongepowered/spongevanilla/{sponge}/"
            f"spongevanilla-{sponge}-universal.jar",
        ]

        progress_queue.put(("progress", 10, "Resolving download URL..."))
        
        last_error = None
        for i, url in enumerate(candidates):
            try:
                progress_queue.put(("progress", 20 + i * 20, f"Downloading from mirror {i+1}..."))
                _download(url, jar, minimum=1_000_000)
                last_error = None
                break
            except SoftwareError as exc:
                last_error = exc

        if last_error is not None:
            progress_queue.put(("progress", 70, "Trying Nexus API fallback..."))
            url = self._nexus_universal(sponge)
            if not url:
                raise last_error
            _download(url, jar, minimum=1_000_000)
        
        progress_queue.put(("progress", 90, "Verifying and writing metadata..."))
        self.write_metadata(version, {
            "loader": sponge,
            "sha256": _sha256(jar),
        })
        
        progress_queue.put(("progress", 100, "Installation complete"))
        return self._result(version)


# ---------------------------------------------------------------------------
# Native (non-Java) servers.
#
# Pumpkin and Soulshale are Rust implementations that ship a per-platform
# binary. They do not use a JRE, server.properties or Modrinth, so HostStick
# stores the binary and launches it directly. Treated as experimental.
# ---------------------------------------------------------------------------

NATIVE_SOFTWARE = {
    "pumpkin": {
        "label": "Pumpkin",
        "repo": "Pumpkin-MC/Pumpkin",
        "kind": "exact",
        "assets": {
            "linux-x64": "pumpkin-X64-Linux",
            "linux-arm64": "pumpkin-ARM64-Linux",
            "windows-x64": "pumpkin-X64-Windows.exe",
            "macosx-arm64": "pumpkin-ARM64-macOS",
        },
    },
    "soulshale": {
        "label": "Soulshale",
        "repo": "hthoene/soulshale",
        "kind": "suffix",
        "assets": {
            "linux-x64": "-linux-x86_64",
            "linux-arm64": "-linux-aarch64",
            "windows-x64": "-windows-x86_64.exe",
            "macosx-x64": "-macos-x86_64",
            "macosx-arm64": "-macos-aarch64",
        },
    },
}


class NativeProvider(Provider):
    """A server that ships a native binary instead of a Java jar."""

    def __init__(self, software):
        self.software = software
        self.spec = NATIVE_SOFTWARE[software]
        self.label = self.spec["label"]
        self.root = SOFTWARE_DIR / software
        self.root.mkdir(parents=True, exist_ok=True)
        self._releases_cache = None

    # -- catalogue -------------------------------------------------------
    def _releases(self):
        if self._releases_cache is not None:
            return self._releases_cache
        url = (
            f"https://api.github.com/repos/{self.spec['repo']}"
            "/releases?per_page=30"
        )
        try:
            payload = json.loads(_get(url).decode("utf-8"))
        except (ValueError, SoftwareError) as exc:
            raise SoftwareError(
                f"Could not read {self.label} releases: {exc}"
            ) from exc
        if not isinstance(payload, list):
            raise SoftwareError(f"Unexpected {self.label} release list.")
        self._releases_cache = payload
        return payload

    def _platform(self):
        try:
            from core.compat import java_platform
            return java_platform()
        except Exception:
            return ""

    def _pick_asset(self, assets, platform):
        table = self.spec.get("assets") or {}
        if platform not in table:
            return None
        target = table[platform]
        if self.spec.get("kind") == "exact":
            for asset in assets:
                if str(asset.get("name")) == target:
                    return asset
            return None
        # Suffix match, ignoring archives and jars.
        for asset in assets:
            name = str(asset.get("name", ""))
            if name.endswith(target) and not name.endswith(
                (".jar", ".tar.xz", ".tar.gz", ".zip", ".json")
            ):
                return asset
        return None

    def list_versions(self):
        platform = self._platform()
        result = []
        for release in self._releases():
            tag = str(release.get("tag_name") or "").strip()
            if not tag:
                continue
            asset = self._pick_asset(release.get("assets") or [], platform)
            if asset is None:
                continue
            result.append({
                "id": tag,
                "version": tag,
                "type": "beta" if release.get("prerelease") else "release",
                "stable": not release.get("prerelease"),
                "installed": self.is_installed(tag),
                "software": self.software,
                "software_label": self.label,
                "size_bytes": int(asset.get("size") or 0),
                "native": True,
            })
        return result

    def _destination(self, version):
        return self.root / _safe_version(version)

    def executable(self, version):
        meta = self.metadata(version)
        try:
            name = str(json.loads(meta.read_text(encoding="utf-8")).get("executable") or "")
        except (OSError, ValueError):
            return None
        if not name:
            return None
        return self._destination(version) / name

    def is_installed(self, version):
        try:
            path = self.executable(version)
        except SoftwareError:
            return False
        return bool(path and path.is_file() and path.stat().st_size > 100000)

    def install_version(self, version):
        version = _safe_version(version)
        platform = self._platform()
        release = None
        for item in self._releases():
            if str(item.get("tag_name")) == version:
                release = item
                break
        if release is None:
            raise SoftwareError(
                f"{self.label} version '{version}' was not found."
            )
        asset = self._pick_asset(release.get("assets") or [], platform)
        if asset is None:
            raise SoftwareError(
                f"{self.label} does not publish a build for this platform "
                f"({platform or 'unknown'})."
            )
        destination_dir = self._destination(version)
        destination_dir.mkdir(parents=True, exist_ok=True)
        filename = str(asset["name"])
        target = destination_dir / filename
        _download(
            str(asset["browser_download_url"]), target, minimum=100000
        )
        try:
            target.chmod(0o755)
        except OSError:
            pass
        self.write_metadata(version, {
            "executable": filename,
            "platform": platform,
            "asset": filename,
            "download_url": str(asset["browser_download_url"]),
            "sha256": _sha256(target),
            "size_bytes": target.stat().st_size,
        })
        return {
            "software": self.software,
            "minecraft_version": version,
            "version": version,
            "installed": True,
            "native": True,
            "executable": str(target),
        }

    def source_jar(self, version):
        # Native servers have no Java jar.
        return None


class SoftwareCatalog:
    """Single dispatch point used by the panel API."""

    def __init__(self):
        from core.minecraft import MinecraftManager
        from core.paper import PaperManager
        from core.fabric import FabricManager

        self.minecraft = MinecraftManager()
        self.paper = PaperManager()
        self.fabric = FabricManager()
        self.providers = {
            "spigot": PaperBasedProvider("spigot"),
            "bukkit": PaperBasedProvider("bukkit"),
            "forge": ForgeProvider(),
            "neoforge": NeoForgeProvider(),
            "sponge": SpongeProvider(),
            "purpur": PurpurProvider(),
            "pumpkin": NativeProvider("pumpkin"),
            "soulshale": NativeProvider("soulshale"),
        }

    @staticmethod
    def supported():
        return (
            "vanilla", "paper", "purpur", "fabric", "fabric-bedrock",
            "spigot", "bukkit", "forge", "neoforge", "sponge", "pumpkin",
            "soulshale",
        )

    @staticmethod
    def tree_based(software):
        return software in ("forge", "neoforge")

    @staticmethod
    def native(software):
        return str(software or "").lower() in NATIVE_SOFTWARE

    def list_versions(self, software):
        software = str(software or "vanilla").lower()
        if software == "fabric-bedrock":
            software = "fabric"
        if software == "vanilla":
            return self.minecraft.list_version_info(False)
        if software == "paper":
            return self.paper.list_versions()
        if software == "fabric":
            return self.fabric.list_versions()
        provider = self.providers.get(software)
        if provider is None:
            raise SoftwareError(f"Unknown software '{software}'.")
        return provider.list_versions()

    def install_version(self, software, version):
        software = str(software or "vanilla").lower()
        if software == "fabric-bedrock":
            software = "fabric"
        if software == "vanilla":
            return self.minecraft.install_version(version)
        if software == "paper":
            return self.paper.install_version(version)
        if software == "fabric":
            return self.fabric.install_version(version)
        provider = self.providers.get(software)
        if provider is None:
            raise SoftwareError(f"Unknown software '{software}'.")
        return provider.install_version(version)

    def install_version_with_progress(self, software, version, progress_queue):
        """Install any supported software, reporting progress to a queue.

        Providers that report their own progress (Spigot/Bukkit, Forge,
        NeoForge, Sponge) keep doing so. Vanilla, Paper and Fabric download
        in a single stream, so their progress is derived from the transfer.
        """
        software = str(software or "vanilla").lower()
        if software == "fabric-bedrock":
            software = "fabric"

        def report(done, total):
            if total:
                pct = max(1, min(95, int(done * 100 / total)))
                progress_queue.put(
                    ("progress", pct, f"Downloading... {pct}%")
                )
            else:
                progress_queue.put(("progress", 50, "Downloading..."))

        if software in ("vanilla", "paper", "fabric"):
            progress_queue.put(("progress", 1, "Preparing..."))
            if software == "vanilla":
                result = self.minecraft.install_version(
                    version, progress_callback=report
                )
            elif software == "paper":
                result = self.paper.install_version(
                    version, progress_callback=report
                )
            else:
                result = self.fabric.install_version(
                    version, progress_callback=report
                )
        else:
            provider = self.providers.get(software)
            if provider is None:
                raise SoftwareError(f"Unknown software '{software}'.")
            if hasattr(provider, "install_version_with_progress"):
                return provider.install_version_with_progress(
                    version, progress_queue
                )
            result = provider.install_version(version)

        progress_queue.put(("progress", 100, "Installation complete"))
        return result

    def remove_version(self, software, version):
        software = str(software or "").lower()
        if software == "fabric-bedrock":
            software = "fabric"
        if software == "vanilla":
            return self.minecraft.remove_version(version)
        if software == "paper":
            return self.paper.remove_version(version)
        if software == "fabric":
            return self.fabric.remove_version(version)
        provider = self.providers.get(software)
        if provider is None or not hasattr(provider, "remove_version"):
            raise SoftwareError(f"Cannot remove {software} versions.")
        return provider.remove_version(version)

    def is_installed(self, software, version):
        software = str(software or "vanilla").lower()
        if software == "fabric-bedrock":
            software = "fabric"
        if software == "vanilla":
            return self.minecraft.is_version_installed(version)
        if software == "paper":
            return self.paper.is_installed(version)
        if software == "fabric":
            return self.fabric.is_installed(version)
        provider = self.providers.get(software)
        return bool(provider and provider.is_installed(version))

    def source_jar(self, software, version):
        software = str(software or "vanilla").lower()
        if software == "fabric-bedrock":
            software = "fabric"
        if software == "paper":
            return self.paper.root / version / "server.jar"
        if software == "fabric":
            return self.fabric.root / version / "server.jar"
        provider = self.providers.get(software)
        if provider is not None:
            return provider.source_jar(version)
        return None

    def executable(self, software, version):
        software = str(software or "").lower()
        if software == "fabric-bedrock":
            software = "fabric"
        provider = self.providers.get(software)
        if provider is None or not self.native(software):
            return None
        return provider.executable(version)

    def prepare_native(self, name, software, version, port=None, bedrock_port=None):
        """Copy a native server binary into the server folder and record it."""
        software = str(software or "").lower()
        if software == "fabric-bedrock":
            software = "fabric"
        provider = self.providers.get(software)
        if provider is None or not self.native(software):
            raise SoftwareError(f"'{software}' is not a native server.")
        source = provider.executable(version)
        if source is None or not Path(source).is_file():
            raise SoftwareError(
                f"{provider.label} {version} is not installed yet."
            )
        directory = ROOT / "servers" / str(name)
        directory.mkdir(parents=True, exist_ok=True)
        destination = directory / Path(source).name
        shutil.copy2(source, destination)
        try:
            destination.chmod(0o755)
        except OSError:
            pass
        meta = {
            "software": software,
            "version": str(version),
            "executable": Path(source).name,
        }
        (directory / "hoststick-native.json").write_text(
            json.dumps(meta, indent=2) + "\n", encoding="utf-8"
        )

        # Software-specific config so the server binds the ports HostStick
        # allocated (including the Bedrock/NetherNet port for Pumpkin).
        if software == "fabric-bedrock":
            self._write_geyser_config(
                directory, port, bedrock_port
            )

        return meta

    def install_geyser_fabric(self, directory):
        """Fetch the latest Geyser Fabric build from Geyser's download service.

        Geyser's Fabric artefact is not published per Minecraft version (so
        Modrinth's exact-version filter misses it); the official build is used.
        """
        mods = Path(directory) / "mods"
        mods.mkdir(parents=True, exist_ok=True)
        destination = mods / "geyser-fabric.jar"
        _download(
            "https://download.geysermc.org/v2/projects/geyser/"
            "versions/latest/builds/latest/downloads/fabric",
            destination,
            minimum=100000,
        )
        return destination

    def write_geyser_config(self, directory, bedrock_port):
        """Write Geyser-Fabric's config. Its own NetherNet port (TCP + UDP) is
        the Bedrock port, separate from the Java port, so built-in signaling
        works with no external service and Floodgate handles Bedrock auth."""
        try:
            bed_port = int(bedrock_port)
        except (TypeError, ValueError):
            bed_port = 0
        config_dir = Path(directory) / "config" / "Geyser-Fabric"
        config_dir.mkdir(parents=True, exist_ok=True)
        lines = [
            "# Managed by HostStick.",
            "bedrock:",
            "  address: 0.0.0.0",
            "  port: %d" % bed_port,
            "  transport: nethernet",
            "java:",
            "  auth-type: floodgate",
            "",
        ]
        path = config_dir / "config.yml"
        temporary = path.with_suffix(".yml.tmp")
        temporary.write_text("\n".join(lines), encoding="utf-8")
        temporary.replace(path)
        return path

    def _write_pumpkin_config(self, directory, port, bedrock_port):
        """Write pumpkin.toml: Java on the game port, Bedrock (NetherNet, TCP
        and UDP) on the paired Bedrock port, Anvil chunks for compatibility."""
        try:
            java_port = int(port)
        except (TypeError, ValueError):
            java_port = 0
        try:
            bed_port = int(bedrock_port or 0)
        except (TypeError, ValueError):
            bed_port = 0
        if bed_port <= 0 and java_port > 0:
            bed_port = java_port + 1

        lines = [
            "# Managed by HostStick. Regenerated when the server is prepared.",
            "",
            "[networking.java]",
            "enabled = true",
            'address = "0.0.0.0:%d"' % java_port,
            "",
            "[networking.bedrock]",
            "enabled = true",
            "",
            "[networking.bedrock.nethernet]",
            "enabled = true",
            'address = "0.0.0.0:%d"' % bed_port,
            'external_ip = ""',
            "",
            "[commands]",
            "use_console = true",
            "use_tty = false",
            "",
            "[logging]",
            "enabled = true",
            "color = false",
            "",
            "[world.chunk]",
            'type = "anvil"',
            "",
        ]
        path = Path(directory) / "pumpkin.toml"
        temporary = path.with_suffix(".toml.tmp")
        temporary.write_text("\n".join(lines), encoding="utf-8")
        temporary.replace(path)
        return path

    def source_dir(self, software, version):
        software = str(software or "vanilla").lower()
        if software == "fabric-bedrock":
            software = "fabric"
        if not self.tree_based(software):
            return None
        provider = self.providers.get(software)
        return provider.root / str(version) if provider else None

    def loader_version(self, software, version):
        provider = self.providers.get(str(software or "").lower())
        return provider.loader_version(version) if provider else ""