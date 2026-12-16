#!/usr/bin/env python3
"""Start / stop the whole HostStick (panel + servers) on Linux and Windows.

    hoststick start            panel + every enabled server
    hoststick start --panel-only
    hoststick stop             stop every server (saving worlds) and the panel
    hoststick restart
    hoststick status

The panel process owns the servers (it holds their consoles), so stopping is
done *through* the panel: it stops all servers at the same time and then
exits. Anything still running afterwards (for example servers started by an
older panel) is stopped by this command directly.
"""

import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

try:
    from . import compat
except ImportError:  # pragma: no cover
    import compat

ROOT = Path(__file__).resolve().parent.parent
RUNTIME_DIR = ROOT / "runtime"
LOG_DIR = ROOT / "logs"

PANEL_STATE_FILE = RUNTIME_DIR / "panel.json"
PANEL_LOG_FILE = LOG_DIR / "panel.log"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 64001

STOP_TIMEOUT_SECONDS = 240

# ---------------------------------------------------------------------------
# Panel state (written by the panel process itself)
# ---------------------------------------------------------------------------

def write_panel_state(host, port):

    RUNTIME_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    import os

    pid = os.getpid()

    PANEL_STATE_FILE.write_text(
        json.dumps(
            {
                "pid": pid,
                "host": host,
                "port": int(port),
                "started_at": time.time(),
                "process_start_time": compat.process_start_time(pid),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def remove_panel_state(only_if_pid=None):

    try:

        if only_if_pid is not None:

            state = json.loads(
                PANEL_STATE_FILE.read_text(
                    encoding="utf-8"
                )
            )

            if state.get("pid") != only_if_pid:
                return

        PANEL_STATE_FILE.unlink()

    except (OSError, ValueError):

        pass


def read_panel_state():
    """State of the running panel, or None (stale files are cleaned up)."""

    try:

        state = json.loads(
            PANEL_STATE_FILE.read_text(
                encoding="utf-8"
            )
        )

    except (OSError, ValueError):

        return None

    pid = state.get("pid")

    if not compat.pid_alive(pid):

        remove_panel_state()

        return None

    expected = state.get("process_start_time")

    if (
        expected is not None
        and compat.process_start_time(pid) != expected
    ):

        remove_panel_state()

        return None

    return state


def _connect_host(state):

    host = state.get(
        "host"
    ) or DEFAULT_HOST

    return (
        DEFAULT_HOST
        if host in {"0.0.0.0", "::", ""}
        else host
    )


def panel_request(
    state,
    method,
    path,
    body=None,
    timeout=10
):
    """Call the running panel's API. Returns parsed JSON."""

    url = (
        f"http://{_connect_host(state)}:"
        f"{state['port']}{path}"
    )

    data = None

    headers = {
        "Accept": "application/json"
    }

    if body is not None:

        data = json.dumps(
            body
        ).encode(
            "utf-8"
        )

        headers[
            "Content-Type"
        ] = "application/json"

    request = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers=headers,
    )

    with urllib.request.urlopen(
        request,
        timeout=timeout
    ) as response:

        raw = (
            response.read()
            .decode("utf-8")
            or "{}"
        )

    return json.loads(
        raw
    )


def panel_responding(state):

    try:

        panel_request(
            state,
            "GET",
            "/api",
            timeout=3
        )

        return True

    except Exception:

        return False


def lan_addresses():

    try:

        try:
            from .system import get_network_addresses
        except ImportError:  # pragma: no cover
            from system import get_network_addresses

        return get_network_addresses()

    except Exception:

        return []


def _port_free(
    host,
    port
):

    sock = socket.socket(
        socket.AF_INET,
        socket.SOCK_STREAM
    )

    if not compat.IS_WINDOWS:

        sock.setsockopt(
            socket.SOL_SOCKET,
            socket.SO_REUSEADDR,
            1
        )

    try:

        sock.bind(
            (
                host,
                int(port)
            )
        )

        return True

    except OSError:

        return False

    finally:

        sock.close()


def _banner(title):

    print()
    print("=" * 52)
    print("  " + title)
    print("=" * 52)


def print_urls(state):

    port = state["port"]

    host = (
        state.get("host")
        or DEFAULT_HOST
    )

    print(
        f"  Panel:  "
        f"http://{_connect_host(state)}:{port}"
    )

    if host in {
        "0.0.0.0",
        "::",
        ""
    }:

        for address in lan_addresses():

            print(
                f"  WiFi:   "
                f"http://{address}:{port}"
            )


# ---------------------------------------------------------------------------
# start
# ---------------------------------------------------------------------------

def start(
    host=DEFAULT_HOST,
    port=DEFAULT_PORT,
    servers=True,
    foreground=False,
    keep_servers=False,
):

    _banner(
        "HostStick  -  starting"
    )

    # Remote access is handled by the (future) custom game-relay tunnel
    # agent, exposed through core/relay.py. Nothing to start here yet.
    tunnel_state = None

    state = read_panel_state()

    if state is not None:

        print()
        print(
            "  HostStick is already running."
        )

        print_urls(
            state
        )

        if servers:

            try:

                panel_request(
                    state,
                    "POST",
                    "/api/hoststick/start-servers",
                    {}
                )

                print(
                    "  Starting any servers that are not running..."
                )

            except Exception as error:

                print(
                    f"  Could not ask the panel "
                    f"to start servers: {error}"
                )

        print()

        return 0

    host = (
        host
        or DEFAULT_HOST
    )

    port = int(
        port
        or DEFAULT_PORT
    )

    if not _port_free(
        host
        if host != "::"
        else "0.0.0.0",
        port
    ):

        print()
        print(
            f"  Port {port} is already in use."
        )
        print(
            "  If a previous HostStick panel is still running, stop it first:"
        )
        print(
            "      hoststick stop"
        )
        print(
            "  Or choose another port:  "
            "hoststick start --port 64002"
        )
        print()

        # If we started the tunnel but the panel cannot start, clean up the
        # tunnel so HostStick does not leave a stray process behind.
        if tunnel_state is not None:
            stop_tunnel()

        return 1

    command = [
        compat.python_executable(),
        # -u keeps the panel's stdout/stderr unbuffered: without it, output
        # sits in a block buffer and is lost if the process is killed before it
        # flushes, which is exactly why a failed Windows start logged *nothing*
        # after the banner (2026-12-16).
        "-u",
        str(
            ROOT / "api.py"
        ),
        "--host",
        host,
        "--port",
        str(port),
    ]

    if servers:

        command.append(
            "--autostart"
        )

    if keep_servers:

        command.append(
            "--keep-servers"
        )

    if foreground:

        print()
        print(
            "  Running in this window. "
            "Press Ctrl+C to stop everything."
        )
        print()

        try:

            return subprocess.call(
                command,
                cwd=str(ROOT)
            )

        except KeyboardInterrupt:

            return 0

    LOG_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    log = PANEL_LOG_FILE.open(
        "a",
        encoding="utf-8"
    )

    log.write(
        f"\n--- hoststick start "
        f"{time.strftime('%Y-%m-%d %H:%M:%S')} ---\n"
    )

    log.flush()

    try:

        process = subprocess.Popen(
            command,
            cwd=str(ROOT),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            **compat.popen_detached_kwargs()
        )

    finally:

        log.close()

    # A cold start on Windows can be slow while the antivirus scans the drive,
    # so allow a generous window before giving up.
    deadline = (
        time.time()
        + 60
    )

    state = None
    exit_code = None

    while time.time() < deadline:

        exit_code = process.poll()

        if exit_code is not None:

            break

        state = read_panel_state()

        if (
            state is not None
            and panel_responding(state)
        ):

            break

        state = None

        time.sleep(
            0.3
        )

    if state is None:

        print()
        if exit_code is not None:

            print(
                f"  The panel stopped unexpectedly "
                f"(exit code {exit_code})."
            )

        else:

            print(
                "  The panel did not start in time."
            )

        print(
            "  Last lines of logs/panel.log:"
        )
        print()
        print(
            _tail(
                PANEL_LOG_FILE,
                15
            )
        )
        print()

        # Do not leave Rathole behind when the main HostStick startup failed.
        if tunnel_state is not None:
            stop_tunnel()

        return 1

    print()
    print(
        "  HostStick is running."
    )

    print_urls(
        state
    )

    if servers:

        print(
            "  Servers are starting in the background."
        )

    if tunnel_state is not None:

        print(
            "  Remote tunnel: "
            + tunnel_status()
        )

    print()
    print(
        "  Stop everything with:  hoststick stop"
    )
    print()

    return 0


def _tail(
    path,
    lines
):

    try:

        text = Path(
            path
        ).read_text(
            encoding="utf-8",
            errors="replace"
        )

    except OSError:

        return "  (no log)"

    rows = text.splitlines()

    if not rows:

        return "  (empty)"

    return "\n".join(
        rows[-int(lines):]
    )


# ---------------------------------------------------------------------------
# stop
# ---------------------------------------------------------------------------

def stop():

    _banner(
        "HostStick  -  stopping"
    )

    state = read_panel_state()

    if state is not None:

        print(
            "  Asking the panel to stop all servers..."
        )

        try:

            panel_request(
                state,
                "POST",
                "/api/hoststick/shutdown",
                {},
                timeout=STOP_TIMEOUT_SECONDS
            )

        except Exception as error:

            print(
                f"  Panel stop request failed: {error}"
            )

    else:

        print(
            "  Panel is not running."
        )

    # Give the panel a little time to finish its shutdown.
    deadline = (
        time.time()
        + STOP_TIMEOUT_SECONDS
    )

    while time.time() < deadline:

        if read_panel_state() is None:

            break

        time.sleep(
            0.5
        )

    state = read_panel_state()

    if state is not None:

        print(
            "  Panel is still running; attempting to stop it directly."
        )

        pid = state.get("pid")

        if pid:

            try:

                compat.terminate_pid(
                    pid
                )

            except Exception:

                pass

            compat.wait_for_exit(
                pid,
                10
            )

            if compat.pid_alive(pid):

                try:

                    compat.terminate_pid(
                        pid,
                        force=True
                    )

                except Exception:

                    pass

                compat.wait_for_exit(
                    pid,
                    5
                )

            remove_panel_state(
                only_if_pid=pid
            )

    # Rathole remote tunnel removed.
    return_code = 0

    print()

    if return_code == 0:

        print(
            "  HostStick stopped."
        )

    else:

        print(
            "  HostStick stopped with some cleanup warnings."
        )

    print()

    return return_code


# ---------------------------------------------------------------------------
# restart / status
# ---------------------------------------------------------------------------

def restart(
    host=DEFAULT_HOST,
    port=DEFAULT_PORT,
    servers=True,
):

    stop()

    time.sleep(
        1
    )

    return start(
        host=host,
        port=port,
        servers=servers,
    )


def status(banner=True):

    if banner:
        _banner(
            "HostStick STATUS"
        )

    state = read_panel_state()

    if state is None:

        print(
            "  Panel:    stopped"
        )

    else:

        pid = state.get("pid")

        started_at = state.get(
            "started_at"
        )

        uptime = ""

        if started_at:

            elapsed = max(
                0,
                int(
                    time.time()
                    - float(started_at)
                )
            )

            hours, remainder = divmod(
                elapsed,
                3600
            )

            minutes, seconds = divmod(
                remainder,
                60
            )

            uptime = (
                f", up "
                f"{hours}h "
                f"{minutes:02d}m "
                f"{seconds:02d}s"
            )

        print(
            f"  Panel:    running "
            f"(pid {pid}{uptime})"
        )

        print_urls(
            state
        )

def run_foreground(
    host=DEFAULT_HOST,
    port=DEFAULT_PORT,
    servers=True,
):

    return start(
        host=host,
        port=port,
        servers=servers,
        foreground=True,
    )
