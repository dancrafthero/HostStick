#!/usr/bin/env python3

import json
import mimetypes
import os
import secrets
import socket
import threading
import time

from collections import deque

from http.server import (
    BaseHTTPRequestHandler,
    ThreadingHTTPServer,
)

from pathlib import Path

from urllib.parse import (
    parse_qs,
    unquote,
    urlparse,
)

import sys
from pathlib import Path

# Add parent directory to path for imports
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from core import launcher
    from core.backups import BackupManager
    from core.files import ServerFileManager
    from core.mcsettings import MinecraftSettings, coerce, find_field
    from core.minecraft import MinecraftManager
    from core.paper import PaperManager
    from core.fabric import FabricManager
    from core.software import SoftwareCatalog, SoftwareError
    from core.modrinth import ModrinthManager
    from core.relay import RelayService, REMOTE_PANEL_PORT, PANEL_PUBLIC_PORT
    from core.panel_auth import PanelAuth, PanelAuthError
    from core import billing
    from core import update
    from core.steamcmd import InstallManager
    from core.players import PlayerManager
    from core.playerlists import PlayerListManager
    from core.scheduler import Scheduler
    from core.storage import list_storage_devices, set_backup_destination
    from core.servers import ServerManager
    from core.controller import ServerController
    from core.system import get_system_info
except ImportError:
    # Fallback for direct execution
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import launcher
    from backups import BackupManager
    from files import ServerFileManager
    from mcsettings import MinecraftSettings, coerce, find_field
    from minecraft import MinecraftManager
    from paper import PaperManager
    from fabric import FabricManager
    from software import SoftwareCatalog, SoftwareError
    from modrinth import ModrinthManager
    from relay import RelayService, REMOTE_PANEL_PORT, PANEL_PUBLIC_PORT
    from panel_auth import PanelAuth, PanelAuthError
    import billing
    import update
    from steamcmd import InstallManager
    from players import PlayerManager
    from scheduler import Scheduler
    from storage import list_storage_devices, set_backup_destination
    from servers import ServerManager
    from controller import ServerController
    from system import get_system_info


API_VERSION = "1"

# Remote-login brute-force protection. Internet traffic reaches the gated
# remote listener from the tunnel agent over loopback, so per-client-IP limits
# are useless there (every remote request looks like 127.0.0.1); throttle
# globally with a sliding failure window plus an exponentially growing lockout.
LOGIN_FAIL_WINDOW = 60.0        # seconds; older failures are forgotten
LOGIN_MAX_ATTEMPTS = 5          # failures allowed inside the window
LOGIN_LOCK_BASE = 30.0          # first lockout, in seconds
LOGIN_LOCK_MAX = 900.0          # lockout ceiling, in seconds

# Content-Security-Policy for every panel page. Inline script/style stay
# allowed (the panel and the two standalone pages use them), but external
# script loads, framing, object embeds and cross-origin fetch/XHR are blocked
# so an injected string cannot load code or ship a token off-box.
PANEL_CSP = (
    "default-src 'self'; base-uri 'self'; form-action 'self'; "
    "frame-ancestors 'none'; object-src 'none'; img-src 'self' data: https:; "
    "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
    "connect-src 'self'; font-src 'self' data:"
)

# Login page shown when the panel is reached through the relay tunnel (the
# password-gated remote listener) without a valid session.
_REMOTE_LOGIN_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>HostStick \u00b7 Remote admin</title>
<style>
:root{color-scheme:dark;--bg:#070908;--panel:#0e130f;--border:#202b22;--text:#edf5ef;--muted:#718077;--accent:#61f28b;}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;padding:24px}
.card{width:100%;max-width:380px;background:var(--panel);border:1px solid var(--border);border-radius:14px;padding:26px}
h1{margin:0 0 4px;font-size:18px;letter-spacing:.14em}
.sub{color:var(--accent);font-size:12px;margin:0 0 16px;letter-spacing:.18em}
p{color:var(--muted);font-size:13px;line-height:1.5;margin:0 0 12px}
input{width:100%;padding:12px 13px;font-size:15px;background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:9px;outline:none}
input:focus{border-color:var(--accent)}
button{width:100%;margin-top:16px;padding:13px;font-size:15px;font-weight:600;cursor:pointer;background:var(--accent);color:#05210f;border:0;border-radius:9px}
.msg{margin-top:12px;font-size:13px;color:#f2c866;min-height:18px}
</style></head><body>
<div class="card">
<h1>HostStick</h1><p class="sub">REMOTE ADMIN ACCESS</p>
<p>This panel is being reached over the internet through your relay. Enter the admin password you set when you configured online networking.</p>
<form id="f"><input id="pw" type="password" autocomplete="current-password" placeholder="Admin password" autofocus>
<button type="submit">Unlock panel</button></form>
<div class="msg" id="msg"></div>
</div>
<script>
var f=document.getElementById("f"),m=document.getElementById("msg");
f.addEventListener("submit",async function(e){e.preventDefault();m.textContent="Checking\u2026";
try{var r=await fetch("/api/remote/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({password:document.getElementById("pw").value})});
var d={};try{d=await r.json()}catch(x){}
if(r.ok&&d.success){window.location.reload();}else{m.textContent=d.error||"Incorrect password.";}}catch(x){m.textContent="Could not reach the panel.";}});
</script></body></html>"""

ROOT = (
    Path(__file__)
    .resolve()
    .parent
    .parent
)

PANEL_DIR = ROOT / "panel"

MAX_UPLOAD_BYTES = 512 * 1024 * 1024

# Modrinth project id for Fabric API. Almost every Fabric mod needs it, so a
# new Fabric server gets it automatically.
FABRIC_API_PROJECT = "P7dR8mSH"

# A Minecraft server-icon.png must be exactly 64x64 and small.
MAX_ICON_BYTES = 1024 * 1024
ICON_SIZE = 64


def _validate_icon_png(data):
    """Return (ok, error): is ``data`` a valid PNG exactly 64x64?"""
    import struct

    if not data or len(data) < 24:
        return False, "Not a PNG image."
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return False, "Not a PNG image."
    if data[12:16] != b"IHDR":
        return False, "Malformed PNG image."
    width, height = struct.unpack(">II", data[16:24])
    if width != ICON_SIZE or height != ICON_SIZE:
        return False, (
            f"Server icon must be exactly {ICON_SIZE}x{ICON_SIZE} "
            f"(got {width}x{height})."
        )
    return True, ""

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 64001


# Panel preferences live on the drive, not in the browser, so "the tutorial
# has been seen" is a once-ever, whole-host fact rather than one per IP the
# panel happens to be opened on.
PANEL_PREFS_FILE = ROOT / "config" / "panel-prefs.json"

DEFAULT_PANEL_PREFS = {
    "tutorial_seen": False,
}


def read_panel_prefs():
    prefs = dict(DEFAULT_PANEL_PREFS)

    try:
        stored = json.loads(
            PANEL_PREFS_FILE.read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        stored = {}

    if isinstance(stored, dict):
        prefs.update(stored)

    return prefs


def write_panel_prefs(updates):
    prefs = read_panel_prefs()

    if isinstance(updates, dict):
        prefs.update(updates)

    try:
        PANEL_PREFS_FILE.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        temporary = PANEL_PREFS_FILE.with_name(
            PANEL_PREFS_FILE.name + ".tmp"
        )
        temporary.write_text(
            json.dumps(prefs, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, PANEL_PREFS_FILE)

    except OSError:
        pass

    return prefs


class HostStickAPI:

    def __init__(self):
        self.server_manager = ServerManager()
        self.controller = ServerController()
        self.minecraft = MinecraftManager()
        self.paper = PaperManager()
        self.fabric = FabricManager()
        self.software = SoftwareCatalog()
        self.software_jobs = {}
        # Progress queues are kept out of the job dict: a queue.Queue
        # (and its internal locks) cannot be JSON-serialised, and the job
        # dict is returned to the panel by software_install_status().
        self._software_queues = {}
        self._software_jobs_lock = threading.Lock()
        self.modrinth = ModrinthManager(self.server_manager, self.controller)
        self.files = ServerFileManager(self.server_manager)
        self.backups = BackupManager(
            self.server_manager,
            self.controller,
        )
        self.settings = MinecraftSettings(
            self.server_manager,
            self.controller,
        )
        self.players = PlayerManager(
            self.server_manager,
            self.controller,
        )
        self.game_players = PlayerListManager(
            self.server_manager,
            self.controller,
        )
        self.game_mods = PlayerListManager(
            self.server_manager,
            self.controller,
            spec_key="mod_lists",
            noun="mod lists",
        )
        self.scheduler = Scheduler(self)
        self.http_server = None
        self.keep_servers = False
        self._shutting_down = False

        # Relay (outbound tunnel) service: manages the Go tunnel agent.
        self.relay = RelayService()
        # Remote-access password for panel access that arrives via the tunnel.
        self.panel_auth = PanelAuth()
        self.remote_http_server = None

        # Remote-login throttle (guards /api/remote/login against brute force).
        self._login_lock = threading.Lock()
        self._login_failures = deque()
        self._login_lock_until = 0.0
        self._login_backoff = 0.0

        # SteamCMD install/update jobs (downloaded game servers).
        self.installs = InstallManager()

        # Re-apply stored game rules whenever a server finishes starting.
        self.controller.post_start_hooks.append(
            self.settings.apply_gamerules_when_ready
        )

    # ---------------------------------------------------------
    # Helpers
    # ---------------------------------------------------------

    def _server(self, name):
        return self.server_manager.load_server(name)

    def _json_safe(self, value):

        if hasattr(value, "__dict__"):
            return {
                key: self._json_safe(item)
                for key, item
                in value.__dict__.items()
            }

        if isinstance(value, dict):
            return {
                str(key): self._json_safe(item)
                for key, item
                in value.items()
            }

        if isinstance(value, (list, tuple)):
            return [
                self._json_safe(item)
                for item in value
            ]

        if isinstance(value, Path):
            return str(value)

        # Handle collections.deque and other iterables
        try:
            import collections.abc
            if isinstance(value, collections.abc.Iterable) and not isinstance(value, (str, bytes)):
                return [self._json_safe(item) for item in value]
        except Exception:
            pass

        return value

    # ---------------------------------------------------------
    # Relay (outbound tunnel)
    # ---------------------------------------------------------

    def _relay_tunnels(self):
        """Tunnels to publish: the panel plus every configured game server.

        Port-preserving: the panel is published on 64001 and each server keeps
        its own port (64005+), so the public relay address matches the local
        scheme. The panel's *local* target is the password-gated listener.
        """
        tunnels = []
        try:
            if self.relay.config().get("panel_tunnel", True):
                tunnels.append({
                    "name": "panel",
                    "local_port": REMOTE_PANEL_PORT,
                    "public_port": PANEL_PUBLIC_PORT,
                })
        except Exception:
            pass
        try:
            for server in self.controller.list_servers():
                name = server.get("name")
                port = server.get("port")
                # Servers with their "Relay" switch off are not published.
                if server.get("relay_enabled", True) is False:
                    continue
                if name and port:
                    tunnels.append({
                        "name": "server-" + str(name),
                        "local_port": int(port),
                        "public_port": int(port),
                    })
                    # A Bedrock server on a separate port adds a second tunnel
                    # that carries both TCP and UDP (NetherNet signaling/media).
                    # An older relay simply ignores it.
                    bedrock = int(server.get("bedrock_port") or 0)
                    if bedrock and bedrock != int(port):
                        tunnels.append({
                            "name": "server-" + str(name) + "-bedrock",
                            "local_port": bedrock,
                            "public_port": bedrock,
                            "transport": "both",
                        })
        except Exception:
            pass
        return tunnels

    # ---------------------------------------------------------
    # Reachability checker (panel + game access points)
    # ---------------------------------------------------------

    def _access_point(self, base_id, label, kind, scope, host, port, url=""):
        return {
            "id": "%s-%s" % (base_id, scope),
            "kind": kind,
            "label": label,
            "scope": scope,
            "host": str(host),
            "port": int(port),
            "address": "%s:%d" % (host, int(port)),
            "url": url,
        }

    def relay_access_points(self):
        """Every address this HostStick can be reached on, for the checker."""
        relay = self.get_relay()
        public_host = str(relay.get("public_host") or "")
        relay_visible = bool(relay.get("configured") or relay.get("connected"))

        try:
            info = get_system_info()
        except Exception:
            info = {}

        def _is_usable_lan(host):
            if host.startswith("127."):
                return False
            if host.startswith("172.") or host.startswith("100."):
                return False
            return True

        lan = ""
        fallback = ""
        for addr in (info.get("addresses") or []):
            text = str(addr)
            host = text.rsplit(":", 1)[0] if ":" in text else text
            if not fallback:
                fallback = host
            if _is_usable_lan(host):
                lan = host
                break
        if not lan:
            lan = fallback

        points = []
        points.append(self._access_point("panel", "Panel", "panel", "local",
            "127.0.0.1", PANEL_PUBLIC_PORT, "http://127.0.0.1:%d" % PANEL_PUBLIC_PORT))
        if lan:
            points.append(self._access_point("panel", "Panel", "panel", "lan",
                lan, PANEL_PUBLIC_PORT, "http://%s:%d" % (lan, PANEL_PUBLIC_PORT)))
        if relay_visible and public_host:
            points.append(self._access_point("panel", "Panel", "panel", "relay",
                public_host, PANEL_PUBLIC_PORT, "http://%s:%d" % (public_host, PANEL_PUBLIC_PORT)))

        try:
            servers = self.controller.list_servers()
        except Exception:
            servers = []
        for server in servers:
            name = server.get("name")
            port = server.get("port")
            if not name or not port:
                continue
            base = "server-" + str(name)
            points.append(self._access_point(base, str(name), "server", "local",
                "127.0.0.1", int(port)))
            if lan:
                points.append(self._access_point(base, str(name), "server", "lan",
                    lan, int(port)))
            if relay_visible and public_host and server.get("relay_enabled", True) is not False:
                points.append(self._access_point(base, str(name), "server", "relay",
                    public_host, int(port)))

        return {
            "points": points,
            "lan": lan,
            "hostname": info.get("hostname", ""),
            "public_host": public_host,
        }

    def _probe(self, host, port, timeout=2.0):
        started = time.time()
        try:
            with socket.create_connection((str(host), int(port)), timeout=timeout):
                return {"reachable": True, "ms": int((time.time() - started) * 1000)}
        except OSError as error:
            return {"reachable": False, "ms": None, "error": str(error)}

    def _diagnose(self, point, reachable):
        """Where the connection stops, as a list of likely reasons."""
        if reachable:
            return []
        scope = point.get("scope")
        kind = point.get("kind")
        port = int(point.get("port") or 0)
        relay = self.get_relay()
        local_open = self._probe("127.0.0.1", port, 1.5).get("reachable", False)

        server_running = None
        server_name = ""
        if kind == "server":
            server_name = point["id"][len("server-"):]
            try:
                for server in self.controller.list_servers():
                    if server.get("name") == server_name:
                        server_running = (str(server.get("state", "")).upper() == "RUNNING")
                        break
            except Exception:
                pass

        reasons = []

        if kind == "server" and server_running is False:
            reasons.append(
                "The server \"%s\" is not running, so nothing is listening for it." % server_name)

        if scope == "local":
            if not local_open:
                reasons.append(
                    "Nothing is listening on 127.0.0.1:%d. %s" % (
                        port, "Start the server." if kind == "server" else "The panel is not running."))
        elif scope == "lan":
            if not local_open:
                reasons.append(
                    "It is not running locally (127.0.0.1:%d refused), so it cannot be reached on the LAN." % port)
            else:
                secure = None
                if kind == "server":
                    try:
                        for server in self.controller.list_servers():
                            if server.get("name") == server_name:
                                secure = bool(server.get("secure_access"))
                                break
                    except Exception:
                        pass
                if secure is False:
                    reasons.append(
                        "The server is running but bound to 127.0.0.1 (its server-ip is localhost), so it is not "
                        "listening on the LAN. Restart the server to re-apply LAN access.")
                else:
                    reasons.append(
                        "It is running but bound to localhost only, so the LAN address is closed. "
                        "Turn the LOCAL (LAN) switch on for this %s." % ("server" if kind == "server" else "panel"))
        elif scope == "relay":
            if not relay.get("agent_running"):
                reasons.append("The relay tunnel agent is not running on this machine.")
            if not relay.get("connected"):
                extra = relay.get("last_error")
                reasons.append("Not connected to the relay" + ((": %s" % extra) if extra else "."))
            if not local_open:
                reasons.append(
                    "Nothing is listening locally on 127.0.0.1:%d, so the relay has nothing to forward." % port)
            if relay.get("connected") and local_open:
                reasons.append(
                    "The tunnel is connected and the service is up locally, but the public address is "
                    "not reachable from here. That usually means the router is not forwarding port %d to "
                    "this machine, or the relay host or a firewall is blocking it." % port)

        if not reasons:
            reasons.append(
                "The address did not respond. The target may be down, firewalled, or not accepting connections yet.")

        return reasons

    def relay_check(self, data):
        point_id = str((data or {}).get("id") or "")
        point = None
        for candidate in self.relay_access_points().get("points", []):
            if candidate.get("id") == point_id:
                point = candidate
                break
        if point is None:
            return {"success": False, "error": "Unknown access point."}
        probe = self._probe(point["host"], point["port"])
        reachable = bool(probe.get("reachable"))
        # A relay's public listener accepts a connection even when the thing
        # behind it is down, so for relay points confirm the local service is
        # actually up before calling it reachable.
        if reachable and point.get("scope") == "relay":
            if not self._probe("127.0.0.1", point["port"], 1.5).get("reachable"):
                reachable = False
        return {
            "success": True,
            "reachable": reachable,
            "ms": probe.get("ms"),
            "error": probe.get("error", ""),
            "target": point,
            "reasons": self._diagnose(point, reachable),
        }

    def get_relay(self):
        """Combined relay + tunnel-agent status for the panel."""
        status = self.relay.status(self._relay_tunnels())
        status["remote_password_set"] = self.panel_auth.has_password()
        status["lan_requires_password"] = self.panel_auth.lan_requires_password()
        status["tunnels"] = status.get("tunnels", [])
        return self._json_safe(status)

    def relay_connect(self, data):
        data = data or {}
        result = self.relay.connect(
            relay_host=data.get("relay_host"),
            relay_port=data.get("relay_port"),
            claim_code=data.get("claim_code"),
            mode=str(data.get("mode") or "self"),
            tls=bool(data.get("tls", True)),
            tls_ca=data.get("tls_ca"),
            insecure=bool(data.get("insecure", False)),
            public_name=data.get("public_name"),
            tunnels=self._relay_tunnels(),
        )
        if result.get("success"):
            result["status"] = self.get_relay()
        return result

    def relay_disconnect(self, data):
        result = self.relay.disconnect(forget=bool((data or {}).get("forget")))
        result["status"] = self.get_relay()
        return result

    def relay_dev_unlock(self, data):
        return self.relay.dev_unlock(str((data or {}).get("code", "")))

    def relay_official(self, data):
        result = self.relay.official_connect(tunnels=self._relay_tunnels())
        if result.get("success"):
            result["status"] = self.get_relay()
        return result

    def relay_log(self):
        return {"log": self.relay.agent_log_tail(80)}

    def _sync_relay_tunnels(self):
        """Push the current tunnel set to a live agent after a server change.

        Called when a server is created or deleted so the relay publishes or
        withdraws its public port without a manual reconnect. Silently no-ops
        when no relay link is active.
        """
        try:
            if not self.relay.agent_running():
                return
            cfg = self.relay.config()
            if not (cfg.get("enabled") and cfg.get("relay_host")):
                return
            self.relay.update_tunnels(self._relay_tunnels())
        except Exception:
            pass

    def set_remote_password(self, data):
        try:
            self.panel_auth.set_password(str((data or {}).get("password", "")))
        except PanelAuthError as error:
            return {"success": False, "error": str(error)}
        return {"success": True}

    def set_lan_password(self, data):
        """Turn the "require the password on the LAN too" switch on or off."""
        data = data or {}
        enabled = bool(data.get("enabled"))
        password = str(data.get("password") or "")

        if enabled and not self.panel_auth.has_password() and len(password) < 6:
            return {
                "success": False,
                "error": (
                    "Set an admin password first (at least 6 characters)."
                ),
            }

        if password:
            try:
                self.panel_auth.set_password(password)
            except PanelAuthError as error:
                return {"success": False, "error": str(error)}

        self.panel_auth.set_lan_requires_password(enabled)
        return {
            "success": True,
            "lan_requires_password": self.panel_auth.lan_requires_password(),
        }

    def remote_status(self, token=None):
        return {
            "has_password": self.panel_auth.has_password(),
            "authenticated": bool(self.panel_auth.verify_token(token)),
        }

    # ---------------------------------------------------------
    # Remote-login brute-force throttle
    # ---------------------------------------------------------

    def login_throttle_seconds(self):
        """Seconds to wait before another login attempt, or 0 if allowed.

        A sliding window of recent failures plus an exponentially growing
        lockout. Called before the PBKDF2 check so a throttled caller is
        refused cheaply.
        """
        now = time.time()
        with self._login_lock:
            if now < self._login_lock_until:
                return self._login_lock_until - now
            cutoff = now - LOGIN_FAIL_WINDOW
            while self._login_failures and self._login_failures[0] < cutoff:
                self._login_failures.popleft()
            if len(self._login_failures) >= LOGIN_MAX_ATTEMPTS:
                self._login_backoff = (
                    LOGIN_LOCK_BASE
                    if self._login_backoff <= 0
                    else min(self._login_backoff * 2, LOGIN_LOCK_MAX)
                )
                self._login_lock_until = now + self._login_backoff
                self._login_failures.clear()
                return self._login_backoff
        return 0.0

    def note_login_failure(self):
        with self._login_lock:
            self._login_failures.append(time.time())

    def note_login_success(self):
        with self._login_lock:
            self._login_failures.clear()
            self._login_backoff = 0.0
            self._login_lock_until = 0.0

    # ---------------------------------------------------------
    # Billing / official relay licensing
    # ---------------------------------------------------------

    def _box_id(self):
        try:
            return (self.relay.status() or {}).get("box_id", "")
        except Exception:
            return ""

    def get_billing(self):
        return self._json_safe({
            "plans": billing.plans(),
            "status": billing.status(),
            "currency": billing.CURRENCY,
            "official_available": bool(self.relay.config().get("dev_unlock")),
        })

    def billing_checkout(self, data):
        data = data or {}
        return billing.start_checkout(
            data.get("plan"), data.get("cycle"), box_id=self._box_id()
        )

    def billing_dev(self, data):
        data = data or {}
        return billing.claim_dev(
            data.get("plan", "basic"), data.get("cycle", "monthly"),
            box_id=self._box_id(),
        )

    def billing_verify(self):
        return billing.verify(box_id=self._box_id())

    def billing_clear(self):
        billing.clear()
        return {"success": True, "status": billing.status()}

    def set_billing_server(self, data):
        try:
            billing.set_server((data or {}).get("url"))
        except ValueError as error:
            return {"success": False, "error": str(error)}
        return {"success": True, "status": billing.status()}

    # ---------------------------------------------------------
    # Self-update
    # ---------------------------------------------------------

    def get_update(self):
        return update.check()

    def apply_update(self):
        return self._json_safe(update.install(self.controller))

    # ---------------------------------------------------------
    # System
    # ---------------------------------------------------------

    def get_system(self):
        return self._json_safe(
            get_system_info()
        )

    # ---------------------------------------------------------
    # Servers
    # ---------------------------------------------------------

    def get_status(self):
        return self._json_safe(
            self.controller.list_servers()
        )

    def get_servers(self):
        return self.get_status()

    def get_server(self, name):
        return self._json_safe(
            self.controller.status(name)
        )

    def _initial_properties(self, data, version):
        """Validate the Minecraft options chosen in the Create Server form."""

        properties = {"spawn-protection": "0"}

        if str(data.get("whitelist", "")).lower() in {"true", "1", "yes", "on"}:
            properties["white-list"] = "true"
            properties["enforce-whitelist"] = "true"

        for key in (
            "max_players",
            "view_distance",
            "simulation_distance",
            "spawn_protection",
        ):
            raw = data.get(key)

            if raw is None or str(raw).strip() == "":
                continue

            field = find_field(key, version)

            if field is None:
                continue  # not supported by this Minecraft version

            properties[field["property"]] = str(coerce(field, raw))

        return properties

    def create_server(self, data):

        if not isinstance(data, dict):
            raise ValueError("Request body must be a JSON object.")

        name = str(data.get("name", "")).strip()

        server_type = str(
            data.get("server_type", "minecraft")
        ).strip().lower()

        version = str(data.get("version", "")).strip()
        software = str(data.get("software", "vanilla") or "vanilla").strip().lower()
        loader = str(data.get("loader", "") or "").strip().lower()

        memory_min = data.get("memory_min_mb", data.get("memory_min", "1G"))
        memory_max = data.get("memory_max_mb", data.get("memory_max", "4G"))

        enabled = data.get("enabled", True)

        include_in_restart = bool(
            data.get("include_in_restart", server_type == "minecraft")
        )

        requested_port = data.get("port")
        requested_management_port = data.get("management_port")

        if not name:
            raise ValueError("Server name is required.")

        try:
            from core.games import get_game
            known = get_game(server_type)
        except ImportError:
            from games import get_game
            known = get_game(server_type)

        if known is None and server_type != "test":
            raise ValueError(
                f"Unknown server type '{server_type}'."
            )

        extra_properties = None

        if server_type == "minecraft":

            if software not in self.software.supported():
                raise ValueError(
                    f"Server software '{software}' is not supported yet."
                )

            if software in ("forge", "neoforge"):
                loader = self.software.loader_version(
                    software, version
                )
            elif loader:
                raise ValueError(
                    f"{software.title()} servers do not accept a loader "
                    "in this implementation."
                )

            if not version:
                raise ValueError("Minecraft version is required.")

            if not self.software.is_installed(software, version):
                raise ValueError(
                    f"{software.title()} {version} is not "
                    "installed. Install it from the Versions page first."
                )

            # Native (non-Java) software has no server.properties to seed.
            if not self.software.native(software):
                extra_properties = self._initial_properties(data, version)

        server = self.server_manager.create_server(
            name=name,
            server_type=server_type,
            version=version,
            software=software,
            loader=loader,
            port=requested_port,
            management_port=requested_management_port,
            memory_min=memory_min,
            memory_max=memory_max,
            enabled=enabled,
            include_in_restart=include_in_restart,
        )

        if server_type == "minecraft":
            try:
                if self.software.native(server.software):
                    # Non-Java server: copy the native binary into the folder
                    # (and write its config so it binds HostStick's ports).
                    self.software.prepare_native(
                        server.name, server.software, server.version,
                        port=int(server.port),
                        bedrock_port=int(
                            getattr(server, "bedrock_port", 0) or 0
                        ),
                    )
                else:
                    self.minecraft.prepare_server(
                        name=server.name,
                        version=server.version,
                        port=server.port,
                        memory_min=server.memory_min,
                        memory_max=server.memory_max,
                        management_port=server.management_port,
                        extra_properties=extra_properties,
                        source_jar=self.software.source_jar(
                            server.software, server.version
                        ),
                        source_dir=self.software.source_dir(
                            server.software, server.version
                        ),
                    )
            except Exception:
                try:
                    self.server_manager.delete_server(server.name)
                except Exception:
                    pass
                raise

            # Fabric servers almost always need Fabric API, so fetch it now
            # and a fresh modded server can start with the core library ready.
            if server.software in ("fabric", "fabric-bedrock"):
                try:
                    self.modrinth.install(
                        server.name, FABRIC_API_PROJECT
                    )
                except Exception:
                    # Best effort: never block creating the server if Modrinth
                    # is unreachable or the version has no Fabric API build.
                    pass

            # "Fabric (bedrock support)": add Geyser + Floodgate so Bedrock
            # clients can join, and point Geyser at the same port number.
            if server.software == "fabric-bedrock":
                try:
                    self.modrinth.install(server.name, "floodgate")
                except Exception:
                    pass
                try:
                    self.software.install_geyser_fabric(server.directory)
                except Exception:
                    pass
                try:
                    self.software.write_geyser_config(
                        Path(server.directory),
                        int(getattr(server, "bedrock_port", 0)
                            or (int(server.port) + 1)),
                    )
                except Exception:
                    pass

        if server_type != "minecraft":
            known = known or {}
            create_keys = list(known.get("create_fields") or [])
            setting_keys = [
                s.get("key") for s in (known.get("settings") or [])
            ]
            launch_keys = (
                "command",
                "working_directory",
                "server_name",
                "world_name",
                "password",
                "admin_password",
                "public",
            )
            settings_store = dict(server.extra.get("settings") or {})

            # Anything the user typed while creating the server is kept, and
            # values that match a Configuration setting seed that setting so
            # the new server starts out configured.
            for key, value in data.items():
                if key in ("name", "server_type") or value in ("", None):
                    continue
                if not isinstance(value, (str, int, float, bool)):
                    continue
                if (
                    key in create_keys
                    or key in setting_keys
                    or key in launch_keys
                ):
                    server.extra[key] = value
                if key in setting_keys:
                    settings_store[key] = value

            if isinstance(data.get("settings"), dict):
                settings_store.update(data["settings"])

            server.extra["settings"] = settings_store
            self.server_manager.save_server(server)

            # Apply seeded settings to the game's real config file so a brand
            # new server is configured from the moment it is created.
            if settings_store:
                try:
                    self.set_type_settings(server.name, settings_store)
                except Exception:
                    pass

        # Publish the new server's relay port without a manual reconnect.
        self._sync_relay_tunnels()

        return self._json_safe(server)

    # ---------------------------------------------------------
    # Game registry + per-type settings
    # ---------------------------------------------------------

    def get_games(self):
        try:
            from core.games import GAME_TYPES
        except ImportError:
            from games import GAME_TYPES
        return {
            "types": [
                dict(id=key, **value)
                for key, value in sorted(GAME_TYPES.items())
            ]
        }

    def get_type_settings(self, name):
        server = self._server(name)
        if server is None:
            raise FileNotFoundError(
                f"Server '{name}' was not found."
            )
        try:
            from core.games import get_game
        except ImportError:
            from games import get_game
        entry = get_game(server.server_type) or {}
        values = dict(entry.get("defaults") or {})
        for key in (entry.get("create_fields") or []):
            if key in server.extra:
                values[key] = server.extra[key]
        values.update(server.extra.get("settings") or {})

        # Overlay whatever is actually on disk in the game's config file.
        settings = entry.get("settings") or []
        config = self._config_file(server, entry, values)
        if config:
            from core.gameconfig import read_file
            on_disk = read_file(config[0], config[1])
            for setting in settings:
                file_key = setting.get("config_key") or setting.get("key")
                if file_key in on_disk:
                    values[setting.get("key")] = on_disk[file_key]

        return {
            "type": server.server_type,
            "settings": settings,
            "values": values,
            "general": {
                "memory_min_mb": self._memory_mb(server.memory_min),
                "memory_max_mb": self._memory_mb(server.memory_max),
                "include_in_restart": bool(server.include_in_restart),
            },
        }

    @staticmethod
    def _memory_mb(value):
        try:
            from core.servers import parse_memory_mb
        except ImportError:
            from servers import parse_memory_mb
        try:
            return int(parse_memory_mb(value))
        except Exception:
            return 0

    def _config_file(self, server, entry, values):
        """Return (path, format, section) for the game's config file, or None."""
        config = entry.get("config")
        if not config or not config.get("file"):
            return None
        from core.gameconfig import resolve
        merged = dict(server.extra or {})
        merged.update(values or {})
        merged.setdefault("port", server.port)
        merged.setdefault("dir", server.directory)
        path = resolve(config["file"], merged)
        directory = Path(server.directory) / path
        return directory, config.get("format") or "ini", config.get("section")

    def set_type_settings(self, name, values):
        server = self._server(name)
        if server is None:
            raise FileNotFoundError(
                f"Server '{name}' was not found."
            )
        if not isinstance(values, dict):
            raise ValueError("settings must be a JSON object.")

        general = values.get("general")
        wrapped = values.get("settings")
        if isinstance(wrapped, dict):
            incoming = dict(wrapped)
        else:
            incoming = {
                k: v for k, v in values.items() if k != "general"
            }
        general = general if isinstance(general, dict) else {}

        # Apply general server resources: memory and restart group.
        if general:
            changes = {}
            raw_min = general.get("memory_min_mb")
            raw_max = general.get("memory_max_mb")
            if raw_min not in (None, ""):
                changes["memory_min"] = f"{int(raw_min)}M"
            if raw_max not in (None, ""):
                changes["memory_max"] = f"{int(raw_max)}M"
            if "include_in_restart" in general:
                changes["include_in_restart"] = bool(
                    general["include_in_restart"]
                )
            if changes:
                self.server_manager.update_server(name, **changes)
                server = self._server(name)

        store = dict(server.extra.get("settings") or {})
        for key, value in incoming.items():
            store[str(key)] = value
        server.extra["settings"] = store
        self.server_manager.save_server(server)

        # Mirror managed settings into the game's real config file.
        try:
            from core.games import get_game
        except ImportError:
            from games import get_game
        entry = get_game(server.server_type) or {}

        resolved = self._config_file(server, entry, store)
        if resolved:
            path, fmt, section = resolved
            schema = {s.get("key"): s for s in (entry.get("settings") or [])}
            updates = {}
            bare_keys = set()
            for key, value in incoming.items():
                setting = schema.get(key)
                if setting is None:
                    continue
                if setting.get("cli_only"):
                    continue
                file_key = setting.get("config_key") or key
                updates[file_key] = value
                if setting.get("bare"):
                    bare_keys.add(file_key)
            if updates:
                from core.gameconfig import write_file
                try:
                    write_file(path, fmt, updates, section=section,
                               bare_keys=bare_keys)
                except OSError as error:
                    self.logger.warning(
                        "Could not write config file %s: %s", path, error
                    )

        return {
            "success": True,
            "values": store,
            "general": {
                "memory_min_mb": self._memory_mb(server.memory_min),
                "memory_max_mb": self._memory_mb(server.memory_max),
                "include_in_restart": bool(server.include_in_restart),
            },
        }

    # ---------------------------------------------------------
    # Downloaded game servers: install / update (SteamCMD)
    # ---------------------------------------------------------

    def _game_entry(self, server_type):
        try:
            from core.games import get_game
        except ImportError:
            from games import get_game
        return get_game(server_type) or {}

    def install_info(self, name):
        """What the Installations page needs for this server type."""
        server = self._server(name)
        if server is None:
            raise FileNotFoundError(
                f"Server '{name}' was not found."
            )
        entry = self._game_entry(server.server_type)
        return {
            "type": server.server_type,
            "label": entry.get("label") or server.server_type,
            "launch": entry.get("launch"),
            "appid": entry.get("appid"),
            "versions": bool(entry.get("versions")),
            "installed": self._has_game_files(server.directory),
            "beta": server.extra.get("install_beta") or "",
            "job": self.installs.status(name),
        }

    METADATA_FILES = {"server.json", "logs", "backups", ".hoststick"}

    @classmethod
    def _has_game_files(cls, directory):
        """True when the folder holds actual game files, not just our metadata."""
        path = Path(directory)
        if not path.exists():
            return False
        try:
            for entry in path.iterdir():
                if entry.name not in cls.METADATA_FILES:
                    return True
        except OSError:
            return False
        return False

    def start_install(self, name, beta=None):
        server = self._server(name)
        if server is None:
            raise FileNotFoundError(
                f"Server '{name}' was not found."
            )
        entry = self._game_entry(server.server_type)
        appid = entry.get("appid")
        if not appid:
            raise ValueError(
                f"'{server.server_type}' is not a SteamCMD game; "
                "install it another way."
            )
        beta = (str(beta).strip() if beta else "") or None
        server.extra["install_beta"] = beta or ""
        self.server_manager.save_server(server)
        self.installs.start(server.name, appid, server.directory, beta=beta)
        return {
            "success": True,
            "appid": appid,
            "beta": beta or "",
            "job": self.installs.status(name),
        }

    def uninstall(self, name):
        """Remove installed game files, keeping HostStick's own metadata."""
        server = self._server(name)
        if server is None:
            raise FileNotFoundError(
                f"Server '{name}' was not found."
            )
        if self.installs.is_running(name):
            raise ValueError(
                "An install/update is running for this server."
            )
        status = self.controller.status(name)
        if str(status.get("state")).upper() == "RUNNING":
            raise ValueError(
                "Stop the server before uninstalling its files."
            )

        import shutil

        directory = Path(server.directory)
        removed = 0
        if directory.exists():
            for entry in sorted(directory.iterdir()):
                if entry.name in self.METADATA_FILES:
                    continue
                try:
                    if entry.is_dir() and not entry.is_symlink():
                        shutil.rmtree(entry)
                    else:
                        entry.unlink()
                    removed += 1
                except OSError:
                    continue
        return {
            "success": True,
            "name": name,
            "removed": removed,
            "installed": self._has_game_files(server.directory),
        }

    # ---------------------------------------------------------
    # Lifecycle
    # ---------------------------------------------------------

    def start_server(self, name):
        # Secure access is enforced by the launcher: a "secure" server binds
        # to 127.0.0.1 only (see core/adapters.py), so just the host and the
        # future relay tunnel agent can reach it. No local gate is needed.
        result = self.controller.start(name)
        return self._json_safe(result)

    def stop_server(self, name):
        return self._json_safe(self.controller.stop(name))

    def restart_server(self, name):
        return self._json_safe(self.controller.restart(name))

    def set_secure_access(self, name, enabled):
        server = self._server(name)
        if server is None:
            raise FileNotFoundError(
                f"Server '{name}' was not found."
            )
        server.secure_access = bool(enabled)
        self.server_manager.save_server(server)
        return {
            "success": True,
            "name": name,
            "secure_access": server.secure_access,
        }

    def set_access(self, name, local=None, relay=None):
        """Set the Local (LAN) and/or Relay access switches for one server.

        local: True  -> reachable on the LAN   (secure_access = False)
               False -> localhost only         (secure_access = True)
        relay: True  -> published through the relay tunnel (relay_enabled)
        """
        server = self._server(name)
        if server is None:
            raise FileNotFoundError(
                f"Server '{name}' was not found."
            )
        if local is not None:
            server.secure_access = not bool(local)
        if relay is not None:
            server.relay_enabled = bool(relay)
        self.server_manager.save_server(server)
        # Publish or withdraw the relay port straight away.
        self._sync_relay_tunnels()
        return {
            "success": True,
            "name": name,
            "secure_access": bool(server.secure_access),
            "relay_enabled": bool(getattr(server, "relay_enabled", True)),
        }

    # ---------------------------------------------------------
    # Server icon (server-icon.png, exactly 64x64)
    # ---------------------------------------------------------

    def _icon_path(self, name):
        server = self._server(name)
        if server is None:
            raise FileNotFoundError(f"Server '{name}' was not found.")
        return Path(server.directory) / "server-icon.png"

    def get_server_icon(self, name):
        """Return the raw server-icon.png bytes (raises if unset)."""
        path = self._icon_path(name)
        if not path.is_file():
            raise FileNotFoundError("No server icon has been set.")
        return path.read_bytes()

    def set_server_icon(self, name, data):
        """Validate and store a 64x64 PNG as the server's icon."""
        path = self._icon_path(name)
        data = bytes(data or b"")

        if len(data) > MAX_ICON_BYTES:
            raise ValueError("Server icon is too large (maximum 1 MiB).")

        ok, error = _validate_icon_png(data)
        if not ok:
            raise ValueError(error)

        tmp = path.with_name("server-icon.png.tmp")
        with tmp.open("wb") as handle:
            handle.write(data)
        tmp.replace(path)

        return {
            "success": True,
            "icon": "server-icon.png",
            "size": len(data),
        }

    def remove_server_icon(self, name):
        """Delete the server's icon, if any."""
        path = self._icon_path(name)
        try:
            path.unlink()
        except FileNotFoundError:
            return {"success": True, "removed": False}
        return {"success": True, "removed": True}

    def delete_server(self, name):
        result = self._json_safe(
            self.controller.delete(name)
        )
        # Withdraw the deleted server's relay port without a manual reconnect.
        self._sync_relay_tunnels()
        return result

    def rename_server(self, name, new_name):
        result = self._json_safe(
            self.controller.rename(name, new_name)
        )
        # Keep the relay's published tunnel names in step with the rename.
        self._sync_relay_tunnels()
        return result

    # ---------------------------------------------------------
    # Panel preferences (tutorial seen, etc.)
    # ---------------------------------------------------------

    def get_panel_prefs(self):
        prefs = read_panel_prefs()

        return {
            "tutorial_seen": bool(prefs.get("tutorial_seen", False)),
        }

    def set_panel_prefs(self, data):
        data = data or {}
        updates = {}

        if "tutorial_seen" in data:
            updates["tutorial_seen"] = bool(data.get("tutorial_seen"))

        prefs = write_panel_prefs(updates)

        return {
            "tutorial_seen": bool(prefs.get("tutorial_seen", False)),
        }

    # ---------------------------------------------------------
    # Console
    # ---------------------------------------------------------

    def console_command(self, name, command):

        process = self.controller.processes.get(name)

        if process is None:
            raise RuntimeError(
                f"Server '{name}' is running, but HostStick "
                "does not currently have an attached console."
            )

        if not process.running:
            raise RuntimeError(
                f"Server '{name}' is not currently running."
            )

        command = str(command).strip()

        if not command:
            raise ValueError(
                "Console command is required."
            )

        process.send(command)

        return {
            "success": True,
            "name": name,
            "command": command,
        }

    # ---------------------------------------------------------
    # Logs
    # ---------------------------------------------------------

    def get_logs(self, name, lines=500):

        try:
            lines = int(lines)
        except (
            TypeError,
            ValueError,
        ):
            lines = 500

        lines = max(
            1,
            min(lines, 5000),
        )

        server = self._server(name)

        if server is None:
            raise FileNotFoundError(
                f"Server '{name}' was not found."
            )

        log_file = (
            Path(server.directory)
            / "server.log"
        )

        if not log_file.exists():
            return {
                "name": name,
                "lines": [],
                "log_file": str(log_file),
            }

        try:
            content = log_file.read_text(
                encoding="utf-8",
                errors="replace",
            )
        except OSError as error:
            raise RuntimeError(
                f"Unable to read server log: {error}"
            )

        result = content.splitlines()

        return {
            "name": name,
            "lines": result[-lines:],
            "log_file": str(log_file),
        }

    # ---------------------------------------------------------
    # Minecraft versions
    # ---------------------------------------------------------

    def get_versions(
        self,
        include_snapshots=False,
    ):
        return self._json_safe(
            self.minecraft.list_version_info(
                include_snapshots=(
                    include_snapshots
                )
            )
        )

    def install_version(self, version):

        version = str(version).strip()

        if not version:
            raise ValueError(
                "Minecraft version is required."
            )

        return self._json_safe(
            self.minecraft.install_version(version)
        )

    def refresh_versions(self):
        return self._json_safe(
            self.minecraft.refresh_manifest()
        )

    def get_software_versions(self, software):
        software = str(software or "").strip().lower()
        if software not in self.software.supported():
            raise ValueError(
                f"Unsupported Minecraft software: {software}"
            )
        return self._json_safe(
            self.software.list_versions(software)
        )

    def install_software_version(self, software, version):
        software = str(software or "").strip().lower()
        if software not in self.software.supported():
            raise ValueError(
                f"Unsupported Minecraft software: {software}"
            )
        return self._json_safe(
            self.software.install_version(software, version)
        )

    def remove_software_version(self, software, version):
        software = str(software or "").strip().lower()
        if software not in self.software.supported():
            raise ValueError(
                f"Unsupported Minecraft software: {software}"
            )
        if not version:
            raise ValueError("A version is required.")
        return self._json_safe(
            self.software.remove_version(software, version)
        )

    def start_software_install(self, software, version):
        """Start a software install in the background.

        BuildTools and the Forge/NeoForge installers can run for minutes,
        which is longer than a browser request should wait. The panel starts
        a job and polls /api/minecraft/software/install/status.
        """
        software = str(software or "").strip().lower()
        version = str(version or "").strip()

        if software not in self.software.supported():
            raise ValueError(f"Unsupported Minecraft software: {software}")
        if not version:
            raise ValueError("A version is required.")

        job_id = secrets.token_hex(8)
        now = time.time()
        job = {
            "id": job_id,
            "software": software,
            "version": version,
            "status": "running",
            "message": f"Installing {software} {version}…",
            "started": now,
            "finished": None,
            "installed": False,
            "error": "",
        }

        with self._software_jobs_lock:
            for key in [
                key for key, value in self.software_jobs.items()
                if value.get("finished")
                and now - float(value["finished"]) > 3600
            ]:
                self.software_jobs.pop(key, None)
                self._software_queues.pop(key, None)
            self.software_jobs[job_id] = job

        threading.Thread(
            target=self._run_software_install,
            args=(job_id, software, version),
            daemon=True,
        ).start()

        return {
            "success": True,
            "job": job_id,
            "status": "running",
            "software": software,
            "version": version,
        }

    def _run_software_install(self, job_id, software, version):
        try:
            import queue
            progress_queue = queue.Queue()
            
            with self._software_jobs_lock:
                self._software_queues[job_id] = progress_queue
            
            def run_with_progress():
                try:
                    result = self.software.install_version_with_progress(
                        software, version, progress_queue
                    )
                    
                    with self._software_jobs_lock:
                        job = self.software_jobs.get(job_id)
                        if job is not None:
                            job.update({
                                "status": "done",
                                "message": f"{software.title()} {version} installed.",
                                "finished": time.time(),
                                "installed": True,
                                "result": self._json_safe(result),
                            })
                except Exception as error:
                    with self._software_jobs_lock:
                        job = self.software_jobs.get(job_id)
                        if job is not None:
                            job.update({
                                "status": "error",
                                "message": str(error),
                                "error": str(error),
                                "finished": time.time(),
                                "installed": False,
                            })
                finally:
                    progress_queue.put("DONE")
            
            threading.Thread(target=run_with_progress, daemon=True).start()
            
        except Exception as error:
            with self._software_jobs_lock:
                job = self.software_jobs.get(job_id)
                if job is not None:
                    job.update({
                        "status": "error",
                        "message": str(error),
                        "error": str(error),
                        "finished": time.time(),
                        "installed": False,
                    })

    def software_install_status(self, job_id):
        with self._software_jobs_lock:
            job = self.software_jobs.get(str(job_id or ""))
            if job is None:
                return {"error": "Unknown install job."}
            
            # Drain progress queue and add latest progress to job
            progress_queue = self._software_queues.get(str(job_id or ""))
            if progress_queue:
                latest_progress = None
                try:
                    while True:
                        item = progress_queue.get_nowait()
                        if item == "DONE":
                            break
                        latest_progress = item
                except:
                    pass
                
                if latest_progress:
                    if isinstance(latest_progress, tuple) and len(latest_progress) >= 3:
                        _, pct, msg = latest_progress
                        job["progress"] = pct
                        job["progress_message"] = msg
                    elif isinstance(latest_progress, str) and latest_progress.startswith("PROGRESS:"):
                        # Legacy format
                        parts = latest_progress.split(":", 1)
                        if len(parts) == 2:
                            try:
                                pct = int(parts[1])
                                job["progress"] = pct
                                job["progress_message"] = f"Progress: {pct}%"
                            except ValueError:
                                job["progress"] = 0
                                job["progress_message"] = parts[1]
            
            return self._json_safe(dict(job))

    # ---------------------------------------------------------
    # Minecraft management
    # ---------------------------------------------------------

    def management_status(self, name):
        return self._json_safe(
            self.controller.management_status(name)
        )

    def management_discover(self, name):
        return self._json_safe(
            self.controller.management_discover(name)
        )

    def management_players(self, name):
        return self._json_safe(
            self.controller.management_players(name)
        )

    def management_save(self, name):
        return self._json_safe(
            self.controller.management_save(name)
        )

    def management_stop(self, name):
        return self._json_safe(
            self.controller.management_stop(name)
        )

    # ---------------------------------------------------------
    # Files
    # ---------------------------------------------------------

    def list_files(self, name, path=""):
        return self._json_safe(
            self.files.list_directory(name, path)
        )

    def read_file(self, name, path):
        return self._json_safe(
            self.files.read_text(name, path)
        )

    def write_file(self, name, path, content):
        return self._json_safe(
            self.files.write_text(name, path, content)
        )

    def create_file(self, name, path, content=""):
        return self._json_safe(
            self.files.create_file(name, path, content)
        )

    def create_directory(self, name, path):
        return self._json_safe(
            self.files.create_directory(name, path)
        )

    def rename_file(self, name, path, new_name):
        return self._json_safe(
            self.files.rename(name, path, new_name)
        )

    def delete_file(self, name, path):
        self.files.delete(name, path)
        return {
            "success": True,
            "name": name,
            "path": path,
            "deleted": True,
        }

    def upload_file(self, name, path, data):
        return self._json_safe(
            self.files.upload_bytes(name, path, data)
        )

    def download_file(self, name, path):
        return self.files.download_path(name, path)

    # ---------------------------------------------------------
    # Backups
    # ---------------------------------------------------------

    def list_backups(self, name=None):
        return self._json_safe(
            self.backups.list_backups(name)
        )

    def create_backup(
        self,
        name,
        description="",
        stop_running=False,
    ):
        return self._json_safe(
            self.backups.create_backup(
                name=name,
                description=description,
                stop_running=stop_running,
            )
        )

    def restore_backup(self, name, backup_id):
        return self._json_safe(
            self.backups.restore_backup(name, backup_id)
        )

    def delete_backup(self, name, backup_id):
        return self._json_safe(
            self.backups.delete_backup(name, backup_id)
        )

    # ---------------------------------------------------------
    # Minecraft settings / players
    # ---------------------------------------------------------

    def get_settings(self, name):
        return self._json_safe(self.settings.get_settings(name))

    def update_settings(self, name, data):
        return self._json_safe(self.settings.update_settings(name, data))

    def get_player_lists(self, name):
        return self._json_safe(self.players.overview(name))

    def get_game_players(self, name):
        """Player lists for downloaded (non-Minecraft) game servers."""
        return self._json_safe(self.game_players.overview(name))

    def game_player_action(self, name, data):
        return self._json_safe(self.game_players.act(name, data))

    def get_game_mods(self, name):
        """Workshop mod lists stored in a game's config file."""
        return self._json_safe(self.game_mods.overview(name))

    def game_mod_action(self, name, data):
        return self._json_safe(self.game_mods.act(name, data))

    def player_action(self, name, data):

        if not isinstance(data, dict):
            raise ValueError("Request body must be a JSON object.")

        action = str(data.get("action", "")).strip()

        return self._json_safe(self.players.act(name, action, data))

    # ---------------------------------------------------------
    # Storage / HostStick
    # ---------------------------------------------------------

    def set_backup_drive(self, data):
        return set_backup_destination(str((data or {}).get("mount", "")))

    def get_storage(self):
        return self._json_safe(list_storage_devices())

    def get_hoststick(self):

        state = launcher.read_panel_state() or {}

        return {
            "name": "HostStick",
            "version": API_VERSION,
            "pid": os.getpid(),
            "host": state.get("host"),
            "port": state.get("port"),
            "started_at": state.get("started_at"),
            "shutting_down": self._shutting_down,
        }

    def request_shutdown(self):
        """Stop all servers and then the panel itself (used by 'hoststick stop')."""

        if self._shutting_down:
            return {"success": True, "already": True}

        self._shutting_down = True

        # Stop the tunnel agent as the panel goes down.
        try:
            self.relay.stop_agent()
        except Exception:
            pass

        for server in (self.http_server, self.remote_http_server):
            if server is not None:
                threading.Thread(
                    target=server.shutdown,
                    name="hoststick-shutdown",
                    daemon=True,
                ).start()

        return {"success": True, "shutting_down": True}

    def start_enabled_async(self):
        """Start every enabled server in the background."""

        def worker():
            try:
                self.controller.start_enabled()
            except Exception as error:
                print("[HostStick] Autostart failed:", repr(error))

        threading.Thread(
            target=worker,
            name="hoststick-autostart",
            daemon=True,
        ).start()

        return {"success": True, "starting": True}

    # ---------------------------------------------------------
    # HTTP handler
    # ---------------------------------------------------------

    def create_handler(self, remote=False):

        api = self

        class Handler(BaseHTTPRequestHandler):

            # HTTP/1.1 enables keep-alive, so a browser talking to the panel
            # (including *through the relay*) reuses one connection instead of
            # opening a fresh tunnel stream for every request.
            protocol_version = "HTTP/1.1"

            server_version = "HostStick/1"

            def handle_one_request(self):
                # A browser that closes/reuses a keep-alive connection can
                # raise BrokenPipeError / ConnectionResetError (POSIX) or
                # ConnectionAbortedError [WinError 10053] (Windows) mid-
                # response; that is normal, so swallow it rather than logging
                # a traceback (it used to spam the Windows console).
                try:
                    BaseHTTPRequestHandler.handle_one_request(self)
                except (
                    BrokenPipeError,
                    ConnectionResetError,
                    ConnectionAbortedError,
                ):
                    self.close_connection = True

            def log_message(self, format, *args):
                line = (
                    "[HostStick HTTP] "
                    + (format % args)
                )

                try:
                    print(line)

                except (UnicodeEncodeError, ValueError):
                    # Windows consoles default to cp1252, which cannot encode
                    # some characters that turn up in request lines. Logging
                    # must never take the response down with it: this used to
                    # raise inside send_error and cascade into a wall of
                    # tracebacks (and a panel that looked crashed).
                    try:
                        print(
                            line.encode(
                                "ascii",
                                "replace",
                            ).decode("ascii")
                        )

                    except Exception:
                        pass

                except Exception:
                    pass

            # -------------------------------------------------
            # Response helpers
            # -------------------------------------------------

            def send_json(self, data, status=200, extra_headers=None):

                body = json.dumps(
                    api._json_safe(data),
                    indent=2,
                ).encode("utf-8")

                self.send_response(status)

                self.send_header(
                    "Content-Type",
                    "application/json; charset=utf-8",
                )

                self.send_header(
                    "X-Content-Type-Options",
                    "nosniff",
                )

                self.send_header(
                    "Content-Security-Policy",
                    PANEL_CSP,
                )

                self.send_header(
                    "X-Frame-Options",
                    "DENY",
                )

                self.send_header(
                    "Referrer-Policy",
                    "no-referrer",
                )

                self.send_header(
                    "Content-Length",
                    str(len(body)),
                )

                self.send_header(
                    "Cache-Control",
                    "no-store",
                )

                for name, value in (extra_headers or {}).items():
                    self.send_header(str(name), str(value))

                self.end_headers()

                self.wfile.write(body)

            def send_error_json(
                self,
                message,
                status=400,
            ):
                self.send_json(
                    {
                        "error": str(message),
                        "api_version": API_VERSION,
                    },
                    status=status,
                )

            def send_download(self, file_path):

                size = file_path.stat().st_size

                safe_name = file_path.name.replace(
                    '"',
                    "_",
                )

                self.send_response(200)

                self.send_header(
                    "Content-Type",
                    mimetypes.guess_type(
                        str(file_path)
                    )[0]
                    or "application/octet-stream",
                )

                self.send_header(
                    "Content-Length",
                    str(size),
                )

                self.send_header(
                    "Content-Disposition",
                    f'attachment; filename="{safe_name}"',
                )

                self.send_header(
                    "Cache-Control",
                    "no-store",
                )

                self.end_headers()

                with file_path.open("rb") as handle:
                    while True:
                        chunk = handle.read(1024 * 1024)
                        if not chunk:
                            break
                        self.wfile.write(chunk)

            def send_icon(self, data):
                """Serve a server-icon.png image."""

                body = bytes(data)

                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def read_json(self):

                try:
                    length = int(
                        self.headers.get(
                            "Content-Length",
                            "0",
                        )
                    )
                except ValueError:
                    length = 0

                if length <= 0:
                    return {}

                raw = self.rfile.read(length)

                try:
                    return json.loads(
                        raw.decode("utf-8")
                    )
                except (
                    json.JSONDecodeError,
                    UnicodeDecodeError,
                ) as error:
                    raise ValueError(
                        f"Invalid JSON body: {error}"
                    )

            # -------------------------------------------------
            # Access control
            # -------------------------------------------------

            def _remote_token(self):
                # Per-tab auth: the SPA keeps its session token in
                # sessionStorage and sends it as a header. A cookie is still
                # accepted for backwards compatibility.
                header = self.headers.get("X-HostStick-Token", "")
                if header.strip():
                    return header.strip()
                cookie = self.headers.get("Cookie", "")
                for part in cookie.split(";"):
                    part = part.strip()
                    if part.startswith("hoststick_remote="):
                        return part[len("hoststick_remote="):].strip()
                return None

            def _remote_authed(self):
                return api.panel_auth.verify_token(self._remote_token())

            def _is_loopback(self):
                try:
                    host = self.client_address[0]
                except (IndexError, TypeError):
                    host = ""
                return host in ("", "127.0.0.1", "::1", "localhost")

            def _lan_gated(self):
                # LAN (non-loopback) access needs the password only while the
                # owner has that switch on.
                return (
                    api.panel_auth.lan_requires_password()
                    and not self._is_loopback()
                )

            def require_auth(self):
                """Panel API access control.

                Local (loopback) stays open. The relay entry (loopback port
                64003) always needs the password. The LAN (any non-loopback
                client) also needs it when "require the password on this
                network" is on.
                """
                if not remote and not self._lan_gated():
                    return True
                if self._remote_authed():
                    return True
                self.send_error_json(
                    "Panel access requires the password on this network.", 401
                )
                return False

            def send_json_cookie(self, data, cookie=None, status=200):
                body = json.dumps(api._json_safe(data)).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "no-store")
                if cookie:
                    self.send_header("Set-Cookie", cookie)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def serve_remote_login(self):
                body = _REMOTE_LOGIN_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            # -------------------------------------------------
            # Panel / SPA
            def serve_panel_file(
                self,
                requested_path,
            ):

                decoded = unquote(
                    requested_path
                )

                spa_routes = {
                    "/",
                    "/servers",
                    "/plans",
                    "/minecraft",
                    "/backups",
                    "/network",
                    "/resources",
                    "/schedule",
                    "/settings",
                }

                if (
                    decoded in spa_routes
                    or decoded.startswith("/servers/")
                ):
                    target = PANEL_DIR / "index.html"

                else:
                    relative = decoded.lstrip("/")
                    target = PANEL_DIR / relative

                try:
                    target = target.resolve()
                    panel_root = PANEL_DIR.resolve()

                    target.relative_to(panel_root)

                except ValueError:
                    self.send_error(
                        403,
                        "Forbidden",
                    )
                    return

                if not target.is_file():
                    self.send_error(
                        404,
                        "File not found",
                    )
                    return

                try:
                    body = target.read_bytes()
                except OSError:
                    self.send_error(
                        500,
                        "Unable to read file",
                    )
                    return

                content_type = (
                    mimetypes.guess_type(
                        str(target)
                    )[0]
                    or "application/octet-stream"
                )

                # Mark HTML so the SPA knows to require a per-tab session
                # token: on the relay listener, or on a LAN-gated request.
                if (
                    remote
                    or (
                        api.panel_auth.lan_requires_password()
                        and not self._is_loopback()
                    )
                ) and "text/html" in content_type:
                    body = body.replace(
                        b"</head>",
                        b"<script>window.__SBX_REMOTE__=true;</script></head>",
                        1,
                    )

                self.send_response(200)

                self.send_header(
                    "Content-Type",
                    content_type,
                )

                self.send_header(
                    "X-Content-Type-Options",
                    "nosniff",
                )

                self.send_header(
                    "Content-Security-Policy",
                    PANEL_CSP,
                )

                self.send_header(
                    "X-Frame-Options",
                    "DENY",
                )

                self.send_header(
                    "Referrer-Policy",
                    "no-referrer",
                )

                self.send_header(
                    "Content-Length",
                    str(len(body)),
                )

                self.send_header(
                    "Cache-Control",
                    "no-cache",
                )

                self.end_headers()

                self.wfile.write(body)

            # -------------------------------------------------
            # Parse server route
            # -------------------------------------------------

            def server_route(self, path):

                prefix = "/api/servers/"

                if not path.startswith(prefix):
                    return None

                remainder = path[len(prefix):]

                parts = [
                    unquote(part)
                    for part in remainder.split("/")
                    if part
                ]

                return parts

            # -------------------------------------------------
            # GET
            # -------------------------------------------------

            def do_GET(self):

                parsed = urlparse(self.path)

                path = parsed.path

                query = parse_qs(
                    parsed.query
                )

                try:

                    # Panel routes (SPA). The HTML shell is served to anyone;
                    # the data API is what is gated (via a per-tab token).
                    if not path.startswith("/api"):
                        self.serve_panel_file(path)
                        return

                    # Public API endpoints (no auth required)
                    if path == "/api":
                        self.send_json({
                            "name": "HostStick",
                            "version": API_VERSION,
                            "status": "online",
                        })
                        return

                    if path == "/api/remote/status":
                        self.send_json(
                            api.remote_status(self._remote_token())
                        )
                        return

                    # Access-control hook (open on LAN in this build).
                    if not self.require_auth():
                        return

                    if path == "/api/relay":
                        self.send_json(api.get_relay())
                        return

                    if path == "/api/relay/access":
                        self.send_json(api.relay_access_points())
                        return

                    if path == "/api/billing":
                        self.send_json(api.get_billing())
                        return

                    if path == "/api/update/check":
                        self.send_json(api.get_update())
                        return

                    if path == "/api/relay/log":
                        self.send_json(api.relay_log())
                        return

                    if path == "/api/system":
                        self.send_json(
                            api.get_system()
                        )
                        return

                    if path == "/api/status":
                        self.send_json(
                            api.get_status()
                        )
                        return

                    if path == "/api/servers":
                        self.send_json(
                            api.get_servers()
                        )
                        return

                    if path == "/api/backups":
                        self.send_json(
                            api.list_backups()
                        )
                        return

                    if path == "/api/storage":
                        self.send_json(api.get_storage())
                        return

                    if path == "/api/schedules":
                        self.send_json(api.scheduler.snapshot())
                        return

                    if path == "/api/hoststick":
                        self.send_json(api.get_hoststick())
                        return

                    if path == "/api/games":
                        self.send_json(api.get_games())
                        return

                    if path == "/api/prefs":
                        self.send_json(api.get_panel_prefs())
                        return

                    parts = self.server_route(path)

                    if parts is not None:

                        if not parts:
                            self.send_error_json(
                                "Server name is required.",
                                400,
                            )
                            return

                        name = parts[0]

                        if len(parts) == 1:
                            self.send_json(
                                api.get_server(name)
                            )
                            return

                        action = parts[1]

                        if action == "icon":
                            self.send_icon(api.get_server_icon(name))
                            return

                        if action == "mods":
                            if len(parts) == 2:
                                self.send_json(api.modrinth.status(name))
                                return
                            if len(parts) == 3 and parts[2] == "search":
                                self.send_json(api.modrinth.search(name, query.get("q", [""])[0]))
                                return

                        if action == "type-settings":
                            self.send_json(
                                api.get_type_settings(name)
                            )
                            return

                        if action == "install":
                            self.send_json(
                                api.install_info(name)
                            )
                            return

                        if action == "game-players":
                            self.send_json(
                                api.get_game_players(name)
                            )
                            return

                        if action == "game-mods":
                            self.send_json(
                                api.get_game_mods(name)
                            )
                            return

                        if action == "logs":
                            lines = query.get(
                                "lines",
                                ["500"],
                            )[0]

                            self.send_json(
                                api.get_logs(
                                    name,
                                    lines,
                                )
                            )
                            return

                        if action == "files":
                            self.send_json(
                                api.list_files(
                                    name,
                                    query.get("path", [""])[0],
                                )
                            )
                            return

                        if action == "file":
                            self.send_json(
                                api.read_file(
                                    name,
                                    query.get("path", [""])[0],
                                )
                            )
                            return

                        if action == "download":
                            self.send_download(
                                api.download_file(
                                    name,
                                    query.get("path", [""])[0],
                                )
                            )
                            return

                        if action == "settings":
                            self.send_json(api.get_settings(name))
                            return

                        if action == "player-lists":
                            self.send_json(api.get_player_lists(name))
                            return

                        if action == "backups":
                            self.send_json(
                                api.list_backups(name)
                            )
                            return

                        if action == "management":

                            if len(parts) < 3:
                                self.send_error_json(
                                    "Management action is required.",
                                    400,
                                )
                                return

                            management_action = parts[2]

                            if management_action == "status":
                                self.send_json(
                                    api.management_status(name)
                                )
                                return

                            if management_action == "players":
                                self.send_json(
                                    api.management_players(name)
                                )
                                return

                            if management_action == "discover":
                                self.send_json(
                                    api.management_discover(name)
                                )
                                return

                        self.send_error_json(
                            "Unknown server endpoint.",
                            404,
                        )
                        return

                    if path == "/api/minecraft/software/versions":
                        software = query.get("software", [""])[0]
                        self.send_json(
                            api.get_software_versions(software)
                        )
                        return

                    if path == "/api/minecraft/software/install/status":
                        job = query.get("job", [""])[0]
                        self.send_json(
                            api.software_install_status(job)
                        )
                        return

                    if path == "/api/minecraft/versions":

                        include_snapshots = (
                            query.get(
                                "snapshots",
                                ["false"],
                            )[0].lower()
                            == "true"
                        )

                        self.send_json(
                            api.get_versions(
                                include_snapshots
                            )
                        )
                        return

                    self.send_error_json(
                        "API endpoint not found.",
                        404,
                    )

                except ValueError as error:
                    self.send_error_json(
                        str(error),
                        400,
                    )

                except FileNotFoundError as error:
                    self.send_error_json(
                        str(error),
                        404,
                    )

                except FileExistsError as error:
                    self.send_error_json(
                        str(error),
                        409,
                    )

                except Exception as error:
                    print(
                        "[HostStick API ERROR]",
                        repr(error),
                    )

                    self.send_error_json(
                        str(error),
                        500,
                    )

            # -------------------------------------------------
            # DELETE
            # -------------------------------------------------

            def do_DELETE(self):

                parsed = urlparse(self.path)

                path = parsed.path

                query = parse_qs(
                    parsed.query
                )

                try:

                    # Require authentication for all DELETE endpoints
                    if not self.require_auth():
                        return

                    if path.startswith("/api/schedules/"):
                        task_id = unquote(
                            path[len("/api/schedules/"):].strip("/")
                        )
                        self.send_json(api.scheduler.delete(task_id))
                        return

                    parts = self.server_route(path)

                    if parts is None:
                        self.send_error_json(
                            "API endpoint not found.",
                            404,
                        )
                        return

                    if len(parts) == 2 and parts[1] == "icon":
                        self.send_json(
                            api.remove_server_icon(parts[0])
                        )
                        return

                    if len(parts) == 2 and parts[1] == "file":
                        self.send_json(
                            api.delete_file(
                                parts[0],
                                query.get("path", [""])[0],
                            )
                        )
                        return

                    if len(parts) == 2 and parts[1] == "install":
                        self.send_json(
                            api.uninstall(parts[0])
                        )
                        return

                    if len(parts) == 3 and parts[1] == "backups":
                        self.send_json(
                            api.delete_backup(
                                parts[0],
                                parts[2],
                            )
                        )
                        return

                    if len(parts) != 1:
                        self.send_error_json(
                            "Server name is required.",
                            400,
                        )
                        return

                    result = api.delete_server(
                        parts[0]
                    )

                    self.send_json(result)

                except ValueError as error:
                    self.send_error_json(
                        str(error),
                        400,
                    )

                except FileNotFoundError as error:
                    self.send_error_json(
                        str(error),
                        404,
                    )

                except FileExistsError as error:
                    self.send_error_json(
                        str(error),
                        409,
                    )

                except Exception as error:
                    print(
                        "[HostStick API ERROR]",
                        repr(error),
                    )

                    self.send_error_json(
                        str(error),
                        500,
                    )

            # -------------------------------------------------
            # POST
            # -------------------------------------------------

            def do_POST(self):

                parsed = urlparse(self.path)

                path = parsed.path

                query = parse_qs(
                    parsed.query
                )

                try:

                    # Remote panel login/logout are reachable before auth.
                    if path == "/api/remote/login":
                        wait = api.login_throttle_seconds()
                        if wait > 0:
                            retry = int(wait) + 1
                            self.send_json(
                                {
                                    "success": False,
                                    "error": (
                                        "Too many failed attempts. "
                                        "Try again in %d second%s."
                                        % (retry, "" if retry == 1 else "s")
                                    ),
                                },
                                status=429,
                                extra_headers={"Retry-After": str(retry)},
                            )
                            return
                        login_data = self.read_json()
                        if api.panel_auth.verify(str(login_data.get("password", ""))):
                            api.note_login_success()
                            token = api.panel_auth.mint_token()
                            # Also set a cookie: <img> requests (server icons)
                            # cannot carry the X-HostStick-Token header, so the
                            # cookie is what lets them load over a relay.
                            self.send_json_cookie(
                                {"success": True, "token": token},
                                cookie=(
                                    "hoststick_remote=" + token
                                    + "; Path=/; Max-Age=43200; SameSite=Lax"
                                ),
                            )
                        else:
                            api.note_login_failure()
                            self.send_json(
                                {"success": False, "error": "Incorrect password."},
                                status=401,
                            )
                        return

                    if path == "/api/remote/logout":
                        self.send_json_cookie(
                            {"success": True},
                            cookie="hoststick_remote=; Path=/; Max-Age=0",
                        )
                        return

                    if not self.require_auth():
                        return

                    if path == "/api/remote/require-lan":
                        self.send_json(api.set_lan_password(self.read_json()))
                        return

                    if path == "/api/relay/connect":
                        self.send_json(api.relay_connect(self.read_json()))
                        return

                    if path == "/api/relay/check":
                        self.send_json(api.relay_check(self.read_json()))
                        return

                    if path == "/api/relay/disconnect":
                        self.send_json(api.relay_disconnect(self.read_json()))
                        return

                    if path == "/api/relay/dev-unlock":
                        self.send_json(api.relay_dev_unlock(self.read_json()))
                        return

                    if path == "/api/relay/official":
                        self.send_json(api.relay_official(self.read_json()))
                        return

                    if path == "/api/relay/password":
                        self.send_json(api.set_remote_password(self.read_json()))
                        return

                    if path == "/api/billing/checkout":
                        self.send_json(api.billing_checkout(self.read_json()))
                        return

                    if path == "/api/billing/dev":
                        self.send_json(api.billing_dev(self.read_json()))
                        return

                    if path == "/api/billing/verify":
                        self.send_json(api.billing_verify())
                        return

                    if path == "/api/billing/clear":
                        self.send_json(api.billing_clear())
                        return

                    if path == "/api/prefs":
                        self.send_json(api.set_panel_prefs(self.read_json()))
                        return

                    if path == "/api/billing/server":
                        self.send_json(api.set_billing_server(self.read_json()))
                        return

                    if path == "/api/update/apply":
                        self.send_json(api.apply_update())
                        return

                    upload_parts = self.server_route(path)

                    if (
                        upload_parts is not None
                        and len(upload_parts) == 2
                        and upload_parts[1] == "icon"
                    ):
                        try:
                            length = int(
                                self.headers.get(
                                    "Content-Length",
                                    "0",
                                )
                            )
                        except ValueError:
                            length = 0

                        if length <= 0:
                            raise ValueError("Image body is empty.")

                        if length > MAX_ICON_BYTES:
                            raise ValueError(
                                "Server icon is too large "
                                "(maximum 1 MiB)."
                            )

                        body = self.rfile.read(length)

                        self.send_json(
                            api.set_server_icon(
                                upload_parts[0],
                                body,
                            )
                        )
                        return

                    if (
                        upload_parts is not None
                        and len(upload_parts) == 2
                        and upload_parts[1] == "upload"
                    ):
                        try:
                            length = int(
                                self.headers.get(
                                    "Content-Length",
                                    "0",
                                )
                            )
                        except ValueError:
                            length = 0

                        if length <= 0:
                            raise ValueError(
                                "Upload body is empty."
                            )

                        if length > MAX_UPLOAD_BYTES:
                            raise ValueError(
                                "Uploaded file is too large "
                                "(maximum 512 MiB)."
                            )

                        body = self.rfile.read(length)

                        self.send_json(
                            api.upload_file(
                                upload_parts[0],
                                query.get("path", [""])[0],
                                body,
                            ),
                            status=201,
                        )
                        return

                    if (
                        upload_parts is not None
                        and len(upload_parts) == 2
                        and upload_parts[1] == "rename"
                    ):
                        rename_data = self.read_json()
                        self.send_json(
                            api.rename_server(
                                upload_parts[0],
                                rename_data.get("name"),
                            )
                        )
                        return

                    data = self.read_json()

                    if path == "/api/servers":

                        result = api.create_server(data)

                        self.send_json(
                            result,
                            status=201,
                        )
                        return

                    if path == "/api/minecraft/software/install":
                        software = str(data.get("software", "")).strip()
                        version = str(data.get("version", "")).strip()
                        self.send_json(
                            api.start_software_install(software, version)
                        )
                        return

                    if path == "/api/minecraft/software/remove":
                        software = str(data.get("software", "")).strip()
                        version = str(data.get("version", "")).strip()
                        self.send_json(
                            api.remove_software_version(software, version)
                        )
                        return

                    if path == "/api/minecraft/versions/install":

                        version = str(
                            data.get(
                                "version",
                                "",
                            )
                        ).strip()

                        self.send_json(
                            api.install_version(version)
                        )
                        return

                    if path == "/api/minecraft/versions/refresh":

                        self.send_json(
                            api.refresh_versions()
                        )
                        return

                    if path == "/api/schedules":
                        self.send_json(
                            api.scheduler.create(data),
                            status=201,
                        )
                        return

                    if path.startswith("/api/schedules/"):
                        rest = [
                            unquote(part)
                            for part in path[len("/api/schedules/"):].split("/")
                            if part
                        ]

                        if len(rest) == 1:
                            self.send_json(
                                api.scheduler.update(rest[0], data)
                            )
                            return

                        if len(rest) == 2 and rest[1] == "run":
                            self.send_json(
                                api.scheduler.run_now(rest[0])
                            )
                            return

                    if path == "/api/storage/backup-destination":
                        self.send_json(api.set_backup_drive(data))
                        return

                    if path == "/api/hoststick/shutdown":
                        self.send_json(api.request_shutdown())
                        return

                    if path == "/api/hoststick/start-servers":
                        self.send_json(api.start_enabled_async())
                        return

                    parts = self.server_route(path)

                    if parts is not None:

                        if len(parts) < 2:
                            self.send_error_json(
                                "Server action is required.",
                                400,
                            )
                            return

                        name = parts[0]
                        action = parts[1]

                        if action == "mods":
                            if len(parts) != 3:
                                raise ValueError("Mod action is required.")
                            if parts[2] == "install":
                                self.send_json(api.modrinth.install(name, data.get("project_id", "")))
                                return
                            if parts[2] == "remove":
                                self.send_json(api.modrinth.remove(name, data.get("filename", "")))
                                return

                        if action == "start":
                            self.send_json(
                                api.start_server(name)
                            )
                            return

                        if action == "stop":
                            self.send_json(
                                api.stop_server(name)
                            )
                            return

                        if action == "restart":
                            self.send_json(
                                api.restart_server(name)
                            )
                            return

                        if action == "console":

                            command = str(
                                data.get(
                                    "command",
                                    "",
                                )
                            ).strip()

                            if not command:
                                raise ValueError(
                                    "Console command is required."
                                )

                            self.send_json(
                                api.console_command(
                                    name,
                                    command,
                                )
                            )
                            return

                        if action == "file":
                            self.send_json(
                                api.write_file(
                                    name,
                                    data.get("path", ""),
                                    data.get("content", ""),
                                )
                            )
                            return

                        if action == "create-file":
                            self.send_json(
                                api.create_file(
                                    name,
                                    data.get("path", ""),
                                    data.get("content", ""),
                                ),
                                status=201,
                            )
                            return

                        if action == "create-directory":
                            self.send_json(
                                api.create_directory(
                                    name,
                                    data.get("path", ""),
                                ),
                                status=201,
                            )
                            return

                        if action == "rename":
                            self.send_json(
                                api.rename_file(
                                    name,
                                    data.get("path", ""),
                                    data.get("new_name", ""),
                                )
                            )
                            return

                        if action == "settings":
                            self.send_json(
                                api.update_settings(name, data)
                            )
                            return

                        if action == "type-settings":
                            self.send_json(
                                api.set_type_settings(name, data)
                            )
                            return

                        if action == "install":
                            self.send_json(
                                api.start_install(
                                    name,
                                    data.get("beta"),
                                )
                            )
                            return

                        if action == "game-players":
                            self.send_json(
                                api.game_player_action(name, data)
                            )
                            return

                        if action == "game-mods":
                            self.send_json(
                                api.game_mod_action(name, data)
                            )
                            return

                        if action == "secure-access":
                            self.send_json(
                                api.set_secure_access(
                                    name,
                                    bool(data.get("enabled")),
                                )
                            )
                            return

                        if action == "access":
                            self.send_json(
                                api.set_access(
                                    name,
                                    local=data.get("local"),
                                    relay=data.get("relay"),
                                )
                            )
                            return

                        if action == "player-action":
                            self.send_json(
                                api.player_action(name, data)
                            )
                            return

                        if action == "backups":
                            self.send_json(
                                api.create_backup(
                                    name,
                                    str(data.get("description", "")),
                                    bool(data.get("stop_running", False)),
                                ),
                                status=201,
                            )
                            return

                        if action == "restore":
                            self.send_json(
                                api.restore_backup(
                                    name,
                                    str(data.get("backup_id", "")),
                                )
                            )
                            return

                        if action == "management":

                            if len(parts) < 3:
                                self.send_error_json(
                                    "Management action is required.",
                                    400,
                                )
                                return

                            management_action = parts[2]

                            if management_action == "save":
                                self.send_json(
                                    api.management_save(name)
                                )
                                return

                            if management_action == "stop":
                                self.send_json(
                                    api.management_stop(name)
                                )
                                return

                        self.send_error_json(
                            "Unknown server action.",
                            404,
                        )
                        return

                    self.send_error_json(
                        "API endpoint not found.",
                        404,
                    )

                except ValueError as error:
                    self.send_error_json(
                        str(error),
                        400,
                    )

                except FileNotFoundError as error:
                    self.send_error_json(
                        str(error),
                        404,
                    )

                except FileExistsError as error:
                    self.send_error_json(
                        str(error),
                        409,
                    )

                except Exception as error:
                    print(
                        "[HostStick API ERROR]",
                        repr(error),
                    )

                    self.send_error_json(
                        str(error),
                        500,
                    )

        return Handler


def run_server(
    host=DEFAULT_HOST,
    port=DEFAULT_PORT,
    autostart=False,
    keep_servers=False,
):

    import signal

    # A Windows console defaults to cp1252 (charmap), which cannot encode
    # every character that can appear in a log line. Force UTF-8 on both
    # streams so printing a request can never raise UnicodeEncodeError and
    # kill the handler (the Windows first-launch failure, 2026-12-15).
    for stream in (sys.stdout, sys.stderr):

        try:
            stream.reconfigure(
                encoding="utf-8",
                errors="replace",
                line_buffering=True,
            )

        except Exception:
            pass

    existing = launcher.read_panel_state()

    if existing is not None:
        print(
            "HostStick is already running "
            f"(pid {existing['pid']}, port {existing['port']}). "
            "Use 'hoststick stop' first."
        )
        return 1

    api = HostStickAPI()
    api.keep_servers = keep_servers

    handler = api.create_handler()

    try:
        server = ThreadingHTTPServer((host, port), handler)
    except OSError as error:
        print(f"Could not open port {port}: {error}")
        return 1

    api.http_server = server

    # Password-gated remote panel entry, reachable only through the tunnel
    # agent (it forwards internet panel traffic to this loopback port).
    try:
        remote_handler = api.create_handler(remote=True)
        remote_server = ThreadingHTTPServer(
            ("127.0.0.1", REMOTE_PANEL_PORT), remote_handler
        )
        api.remote_http_server = remote_server
        threading.Thread(
            target=remote_server.serve_forever,
            name="hoststick-remote",
            daemon=True,
        ).start()
        print(f"Remote panel entry (via relay) on 127.0.0.1:{REMOTE_PANEL_PORT}")
    except OSError as error:
        print(f"Remote panel entry not started: {error}")

    # Start the tunnel agent if a relay is configured, and keep it running.
    relay_stop = threading.Event()
    try:
        if api.relay.config().get("enabled"):
            started = api.relay.start_agent(api._relay_tunnels())
            if started.get("success"):
                print("Tunnel agent started (relay link active).")
            else:
                print(f"Tunnel agent not started: {started.get('error')}")
    except Exception as error:  # pragma: no cover
        print(f"Tunnel agent error: {error}")

    def relay_supervisor():
        # Once a relay is chosen, keep the agent running: relaunch it if it
        # ever dies, and re-check the config so enable/disable is honoured.
        while not relay_stop.wait(15):
            try:
                cfg = api.relay.config()
                if cfg.get("enabled") and cfg.get("relay_host") \
                        and not api.relay.agent_running():
                    api.relay.start_agent(api._relay_tunnels())
            except Exception:
                pass

    threading.Thread(
        target=relay_supervisor,
        name="hoststick-relay-supervisor",
        daemon=True,
    ).start()

    launcher.write_panel_state(host, port)
    api.scheduler.start()

    def request_stop(signum=None, frame=None):
        api.request_shutdown()

    for signal_name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        number = getattr(signal, signal_name, None)

        if number is None:
            continue

        try:
            signal.signal(number, request_stop)
        except (ValueError, OSError):
            pass

    print(f"HostStick panel running at http://{host}:{port}")

    if host in {"0.0.0.0", "::"}:
        for address in launcher.lan_addresses():
            print(f"  also on your network: http://{address}:{port}")

    if autostart:
        api.start_enabled_async()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        api.scheduler.stop()
        try:
            relay_stop.set()
        except Exception:
            pass
        try:
            api.relay.stop_agent()
        except Exception:
            pass
        if api.remote_http_server is not None:
            try:
                api.remote_http_server.shutdown()
                api.remote_http_server.server_close()
            except Exception:
                pass

        if keep_servers:
            print("Leaving servers running (--keep-servers).")
        else:
            running = api.controller.running_server_names()

            if running:
                print("Stopping servers: " + ", ".join(running))
                api.controller.shutdown_all()

        launcher.remove_panel_state(only_if_pid=os.getpid())
        print("HostStick panel stopped.")

    return 0


if __name__ == "__main__":
    raise SystemExit(run_server())
