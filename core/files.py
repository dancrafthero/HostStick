#!/usr/bin/env python3

import mimetypes
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVERS_DIR = ROOT / "servers"


class ServerFileManager:
    MAX_TEXT_BYTES = 4 * 1024 * 1024

    def __init__(self, server_manager):
        self.server_manager = server_manager

    def _server_root(self, name):
        server = self.server_manager.load_server(name)
        root = Path(server.directory).resolve()
        servers_root = SERVERS_DIR.resolve()
        try:
            root.relative_to(servers_root)
        except ValueError as error:
            raise RuntimeError("Server directory is outside HostStick server storage.") from error
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _safe_path(self, name, relative_path=""):
        root = self._server_root(name)
        relative_path = str(relative_path or "").replace("\\", "/")
        if relative_path.startswith("/"):
            raise ValueError("Absolute paths are not allowed.")
        candidate = (root / relative_path).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as error:
            raise ValueError("Path is outside the server directory.") from error
        return candidate

    def _relative(self, root, path):
        return path.relative_to(root).as_posix() if path != root else ""

    def _entry(self, root, path):
        stat = path.stat()
        is_dir = path.is_dir()
        return {
            "name": path.name,
            "path": self._relative(root, path),
            "type": "directory" if is_dir else "file",
            "size_bytes": 0 if is_dir else stat.st_size,
            "modified_at": stat.st_mtime,
            "mime_type": "inode/directory" if is_dir else (mimetypes.guess_type(path.name)[0] or "application/octet-stream"),
        }

    def list_directory(self, name, relative_path=""):
        root = self._server_root(name)
        directory = self._safe_path(name, relative_path)
        if not directory.exists():
            raise FileNotFoundError(f"Directory does not exist: {relative_path or '/'}")
        if not directory.is_dir():
            raise ValueError("Requested path is not a directory.")
        entries = [self._entry(root, item) for item in directory.iterdir() if not item.is_symlink()]
        entries.sort(key=lambda item: (item["type"] != "directory", item["name"].lower()))
        return {"path": self._relative(root, directory), "name": directory.name, "entries": entries}

    def read_text(self, name, relative_path):
        root = self._server_root(name)
        path = self._safe_path(name, relative_path)
        if not path.exists():
            raise FileNotFoundError("File does not exist.")
        if path.is_dir():
            raise ValueError("Cannot read a directory as a file.")
        if path.is_symlink():
            raise ValueError("Symbolic links are not allowed.")
        if path.stat().st_size > self.MAX_TEXT_BYTES:
            raise ValueError(f"File is too large to edit in HostStick (maximum {self.MAX_TEXT_BYTES} bytes).")
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            raise RuntimeError(f"Unable to read file: {error}") from error
        return {"path": self._relative(root, path), "name": path.name, "size_bytes": path.stat().st_size, "content": content, "mime_type": mimetypes.guess_type(path.name)[0] or "text/plain"}

    def write_text(self, name, relative_path, content):
        root = self._server_root(name)
        path = self._safe_path(name, relative_path)
        if path == root:
            raise ValueError("Cannot overwrite the server directory.")
        if path.exists() and path.is_dir():
            raise ValueError("Cannot overwrite a directory with a file.")
        if path.is_symlink():
            raise ValueError("Symbolic links are not allowed.")
        encoded = str(content).encode("utf-8")
        if len(encoded) > self.MAX_TEXT_BYTES:
            raise ValueError(f"Text file is too large (maximum {self.MAX_TEXT_BYTES} bytes).")
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".hoststick-tmp")
        temporary.write_bytes(encoded)
        temporary.replace(path)
        return self._entry(root, path)

    def create_directory(self, name, relative_path):
        root = self._server_root(name)
        path = self._safe_path(name, relative_path)
        if path == root:
            raise ValueError("The server root already exists.")
        if path.exists():
            raise FileExistsError(f"Path already exists: {relative_path}")
        path.mkdir(parents=False)
        return self._entry(root, path)

    def create_file(self, name, relative_path, content=""):
        path = self._safe_path(name, relative_path)
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Path already exists: {relative_path}")
        return self.write_text(name, relative_path, content)

    def rename(self, name, relative_path, new_name):
        root = self._server_root(name)
        source = self._safe_path(name, relative_path)
        if source == root:
            raise ValueError("The server root cannot be renamed.")
        if not source.exists():
            raise FileNotFoundError("Source does not exist.")
        if source.is_symlink():
            raise ValueError("Symbolic links are not allowed.")
        new_name = str(new_name).strip()
        if not new_name or new_name in {".", ".."} or "/" in new_name or "\\" in new_name:
            raise ValueError("New name must contain only a file or directory name.")
        parent_relative = self._relative(root, source.parent)
        target = self._safe_path(name, f"{parent_relative}/{new_name}" if parent_relative else new_name)
        if target.exists():
            raise FileExistsError(f"Target already exists: {new_name}")
        source.rename(target)
        return self._entry(root, target)

    def delete(self, name, relative_path):
        root = self._server_root(name)
        path = self._safe_path(name, relative_path)
        if path == root:
            raise ValueError("The server root cannot be deleted.")
        if not path.exists():
            raise FileNotFoundError("Path does not exist.")
        if path.is_symlink():
            raise ValueError("Symbolic links are not allowed.")
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
        return True

    def upload_bytes(self, name, relative_path, data):
        root = self._server_root(name)
        path = self._safe_path(name, relative_path)
        if path == root or (path.exists() and path.is_dir()):
            raise ValueError("A file path is required.")
        if path.is_symlink():
            raise ValueError("Symbolic links are not allowed.")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return self._entry(root, path)

    def download_path(self, name, relative_path):
        path = self._safe_path(name, relative_path)
        if not path.exists():
            raise FileNotFoundError("Path does not exist.")
        if path.is_dir():
            raise ValueError("Directories must be downloaded as backups.")
        if path.is_symlink():
            raise ValueError("Symbolic links are not allowed.")
        return path
