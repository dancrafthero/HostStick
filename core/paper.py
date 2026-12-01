#!/usr/bin/env python3
"""PaperMC stable-build downloads for HostStick.

This module is intentionally independent of the existing Vanilla manager.
It only manages Paper installation files; it does not start or stop servers.
"""

import hashlib
import json
import os
import re
import tempfile
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
PAPER_DIR = ROOT / "data" / "minecraft" / "software" / "paper"

PROJECT_URL = "https://fill.papermc.io/v3/projects/paper"
USER_AGENT = "HostStick/1.0 (Minecraft server management application)"


class PaperError(RuntimeError):
    """Raised when Paper catalogue or installation operations fail."""


class PaperManager:
    def __init__(self):
        self.root = PAPER_DIR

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
            raise PaperError(
                f"PaperMC returned HTTP {exc.code} for {url}"
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise PaperError(
                f"Could not contact PaperMC: {exc}"
            ) from exc

        try:
            result = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PaperError("PaperMC returned invalid JSON.") from exc

        if isinstance(result, dict) and result.get("ok") is False:
            raise PaperError(
                str(result.get("message") or "PaperMC API request failed.")
            )

        return result

    def _download(self, url, destination, expected_sha256, progress_callback=None):
        request = urllib.request.Request(
            url,
            headers={"User-Agent": USER_AGENT},
        )

        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)

        fd, temporary_name = tempfile.mkstemp(
            prefix=".paper-download-",
            suffix=".tmp",
            dir=str(destination.parent),
        )
        temporary_path = Path(temporary_name)

        try:
            digest = hashlib.sha256()

            with os.fdopen(fd, "wb") as output:
                try:
                    with urllib.request.urlopen(request, timeout=120) as response:
                        try:
                            total = int(
                                response.headers.get("Content-Length") or 0
                            )
                        except (TypeError, ValueError):
                            total = 0
                        downloaded = 0
                        while True:
                            chunk = response.read(1024 * 1024)
                            if not chunk:
                                break
                            output.write(chunk)
                            digest.update(chunk)
                            downloaded += len(chunk)
                            if progress_callback:
                                progress_callback(downloaded, total)
                except (urllib.error.URLError, TimeoutError, OSError) as exc:
                    raise PaperError(
                        f"Paper download failed: {exc}"
                    ) from exc

                output.flush()
                os.fsync(output.fileno())

            actual_sha256 = digest.hexdigest().lower()
            expected_sha256 = str(expected_sha256 or "").lower()

            if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
                raise PaperError(
                    "PaperMC did not provide a valid SHA-256 checksum. "
                    "The download was not installed."
                )

            if actual_sha256 != expected_sha256:
                raise PaperError(
                    "Paper download checksum verification failed. "
                    "The downloaded file was discarded."
                )

            if temporary_path.stat().st_size < 1024 * 1024:
                raise PaperError(
                    "The downloaded Paper file is unexpectedly small."
                )

            os.replace(temporary_path, destination)

        finally:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass

    @staticmethod
    def _normalise_versions(payload):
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
        payload = self._get_json(PROJECT_URL)
        versions = self._normalise_versions(payload)

        if not versions:
            raise PaperError("PaperMC returned no available Minecraft versions.")

        return [
            {
                "id": version,
                "version": version,
                "software": "paper",
                "type": "release",
                "installed": self.is_installed(version),
            }
            for version in versions
        ]

    def is_installed(self, version):
        version = str(version).strip()
        if not re.fullmatch(r"[A-Za-z0-9._+-]+", version):
            return False

        jar = self.root / version / "server.jar"
        metadata = self.root / version / "paper-install.json"

        if not jar.is_file() or not metadata.is_file():
            return False

        try:
            data = json.loads(metadata.read_text(encoding="utf-8"))
            return (
                data.get("software") == "paper"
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

    def install_version(self, version, progress_callback=None):
        version = str(version).strip()

        if not re.fullmatch(r"[A-Za-z0-9._+-]+", version):
            raise PaperError("Invalid Minecraft version.")

        # Verify that Paper actually offers the requested version.
        if version not in {item["id"] for item in self.list_versions()}:
            raise PaperError(
                f"Paper does not list Minecraft version {version}."
            )

        builds_url = f"{PROJECT_URL}/versions/{version}/builds"
        builds = self._get_json(builds_url)

        if not isinstance(builds, list):
            raise PaperError("PaperMC returned an unexpected builds response.")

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
            raise PaperError(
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
            raise PaperError(
                "PaperMC's stable build is missing its download URL or checksum."
            )

        if not str(url).startswith("https://"):
            raise PaperError("PaperMC supplied a non-HTTPS download URL.")

        destination_dir = self.root / version
        destination_jar = destination_dir / "server.jar"

        # Download to a temporary file and replace only after checksum validation.
        self._download(url, destination_jar, checksum, progress_callback)

        metadata = {
            "software": "paper",
            "minecraft_version": version,
            "build": build.get("id"),
            "channel": build.get("channel"),
            "download_name": filename,
            "sha256": self._file_sha256(destination_jar),
        }

        metadata_path = destination_dir / "paper-install.json"
        metadata_tmp = destination_dir / ".paper-install.json.tmp"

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

    def remove_version(self, version):
        version = str(version).strip()
        if not re.fullmatch(r"[A-Za-z0-9._+-]+", version):
            raise PaperError("Invalid Minecraft version.")

        import shutil

        destination = self.root / version
        if destination.exists():
            shutil.rmtree(destination, ignore_errors=True)

        return {
            "software": "paper",
            "minecraft_version": version,
            "removed": True,
        }
