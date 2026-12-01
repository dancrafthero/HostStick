"""Fabric server software manager for HostStick."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
FABRIC_DIR = ROOT / "data" / "minecraft" / "software" / "fabric"
META_URL = "https://meta.fabricmc.net/v2"
USER_AGENT = "HostStick/1.0"


class FabricError(RuntimeError):
    """Raised when Fabric metadata or installation fails."""


class FabricManager:
    def __init__(self, root: Path | str | None = None):
        self.root = Path(root) if root else FABRIC_DIR
        self.root.mkdir(parents=True, exist_ok=True)

    def _fetch_json(self, path: str):
        request = urllib.request.Request(
            f"{META_URL}{path}",
            headers={"User-Agent": USER_AGENT},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise FabricError(
                f"Could not retrieve Fabric metadata ({path}): {exc}"
            ) from exc

    @staticmethod
    def _safe_version(version: str) -> str:
        version = str(version or "").strip()
        if (
            not version
            or version in {".", ".."}
            or "/" in version
            or "\\" in version
            or "\x00" in version
        ):
            raise FabricError("Invalid Minecraft version.")
        return version

    def game_versions(self, include_snapshots: bool = False) -> list[dict]:
        """Return Fabric-supported Minecraft versions, newest first."""
        versions = self._fetch_json("/versions/game")
        result = []

        for item in versions:
            version = str(item.get("version", "")).strip()
            stable = item.get("stable") is True
            if not version or (not include_snapshots and not stable):
                continue

            result.append({
                "id": version,
                "version": version,
                "type": "release" if stable else "snapshot",
                "stable": stable,
                "installed": self.is_installed(version),
                "software": "fabric",
                "software_label": "Fabric",
            })

        return result

    def loader_versions(self, game_version: str) -> list[dict]:
        game_version = self._safe_version(game_version)
        encoded = urllib.parse.quote(game_version, safe="")
        return self._fetch_json(f"/versions/loader/{encoded}")

    def installer_versions(self) -> list[dict]:
        return self._fetch_json("/versions/installer")

    def is_installed(self, game_version: str) -> bool:
        try:
            game_version = self._safe_version(game_version)
        except FabricError:
            return False

        folder = self.root / game_version
        jar = folder / "server.jar"
        metadata = folder / "fabric-install.json"

        if not jar.is_file() or jar.stat().st_size < 10_000:
            return False

        try:
            with zipfile.ZipFile(jar, "r") as archive:
                if archive.testzip() is not None:
                    return False
                names = archive.namelist()
                if not any(name.endswith(".class") for name in names):
                    return False
            if not metadata.is_file():
                return False
            data = json.loads(metadata.read_text(encoding="utf-8"))
            return data.get("game_version") == game_version
        except (OSError, ValueError, zipfile.BadZipFile):
            return False

    def installation_info(self, game_version: str) -> dict | None:
        game_version = self._safe_version(game_version)
        path = self.root / game_version / "fabric-install.json"
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def install_version(self, game_version: str, progress_callback=None) -> dict:
        """Install the latest stable Fabric loader and installer for a game version."""
        game_version = self._safe_version(game_version)

        games = self._fetch_json("/versions/game")
        if not any(
            item.get("version") == game_version and item.get("stable") is True
            for item in games
        ):
            raise FabricError(
                f"{game_version} is not listed as a stable Minecraft version "
                "by Fabric. Snapshot installation is not enabled yet."
            )

        loaders = self.loader_versions(game_version)
        loader = next(
            (
                item["loader"]
                for item in loaders
                if item.get("loader", {}).get("stable") is True
            ),
            None,
        )
        if not loader:
            raise FabricError(
                f"No stable Fabric Loader is available for Minecraft {game_version}."
            )

        installers = self.installer_versions()
        installer = next(
            (
                item for item in installers
                if item.get("stable") is True
            ),
            None,
        )
        if not installer:
            raise FabricError("No stable Fabric installer version is available.")

        loader_version = str(loader["version"])
        installer_version = str(installer["version"])

        encoded_game = urllib.parse.quote(game_version, safe="")
        encoded_loader = urllib.parse.quote(loader_version, safe="")
        encoded_installer = urllib.parse.quote(installer_version, safe="")
        download_url = (
            f"{META_URL}/versions/loader/{encoded_game}/"
            f"{encoded_loader}/{encoded_installer}/server/jar"
        )

        destination_dir = self.root / game_version
        destination_dir.mkdir(parents=True, exist_ok=True)
        destination = destination_dir / "server.jar"

        fd, temporary_name = tempfile.mkstemp(
            prefix=".fabric-server-",
            suffix=".jar.part",
            dir=str(destination_dir),
        )
        os.close(fd)
        temporary = Path(temporary_name)

        try:
            request = urllib.request.Request(
                download_url,
                headers={"User-Agent": USER_AGENT},
            )
            digest = hashlib.sha256()
            total = 0

            with urllib.request.urlopen(request, timeout=120) as response:
                try:
                    expected_total = int(
                        response.headers.get("Content-Length") or 0
                    )
                except (TypeError, ValueError):
                    expected_total = 0
                with temporary.open("wb") as output:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        output.write(chunk)
                        digest.update(chunk)
                        total += len(chunk)
                        if progress_callback:
                            progress_callback(total, expected_total)

            if total < 10_000:
                raise FabricError(
                    f"Downloaded launcher is unexpectedly small ({total} bytes)."
                )

            try:
                with zipfile.ZipFile(temporary, "r") as archive:
                    if archive.testzip() is not None:
                        raise FabricError("Downloaded Fabric JAR failed ZIP integrity checks.")
                    if not any(
                        name.endswith(".class")
                        for name in archive.namelist()
                    ):
                        raise FabricError(
                            "Downloaded file does not look like an executable Java JAR."
                        )
            except zipfile.BadZipFile as exc:
                raise FabricError(
                    "Fabric returned a file that is not a valid JAR."
                ) from exc

            # Replace the launcher only after the new download passes validation.
            os.replace(temporary, destination)

            metadata = {
                "software": "fabric",
                "game_version": game_version,
                "loader_version": loader_version,
                "installer_version": installer_version,
                "download_url": download_url,
                "sha256": digest.hexdigest(),
                "size_bytes": total,
                "validation": "JAR/ZIP integrity checked; SHA-256 recorded locally",
            }

            metadata_path = destination_dir / "fabric-install.json"
            metadata_temp = destination_dir / ".fabric-install.json.tmp"
            metadata_temp.write_text(
                json.dumps(metadata, indent=2) + "\n",
                encoding="utf-8",
            )
            os.replace(metadata_temp, metadata_path)

            return {
                "success": True,
                "software": "fabric",
                "version": game_version,
                "loader_version": loader_version,
                "installer_version": installer_version,
                "installed": self.is_installed(game_version),
                "path": str(destination),
                "sha256": digest.hexdigest(),
                "size_bytes": total,
            }

        except Exception:
            temporary.unlink(missing_ok=True)
            raise

    def remove_version(self, game_version: str) -> dict:
        game_version = self._safe_version(game_version)

        import shutil

        destination = self.root / game_version
        if destination.exists():
            shutil.rmtree(destination, ignore_errors=True)

        return {
            "software": "fabric",
            "minecraft_version": game_version,
            "removed": True,
        }

    def list_versions(self, include_snapshots: bool = False) -> list[dict]:
        return self.game_versions(include_snapshots=include_snapshots)
