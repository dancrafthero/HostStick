#!/usr/bin/env python3
"""Run the HostStick panel in this terminal.

    python3 api.py                 panel on http://127.0.0.1:64001
    python3 api.py --lan           also reachable from other devices on the network
    python3 api.py --autostart     start every enabled server as well

Most people want ./hoststick start (see hoststick.py) which runs this in the
background and also handles stopping everything cleanly.
"""

import argparse

from core.api import run_server


def main():

    parser = argparse.ArgumentParser(
        description="HostStick control panel"
    )

    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Address to listen on (default 127.0.0.1, this computer only).",
    )

    parser.add_argument(
        "--lan",
        action="store_true",
        help="Listen on every network interface (same as --host 0.0.0.0).",
    )

    parser.add_argument(
        "--port",
        type=int,
        default=64001,
        help="Panel port (default 64001).",
    )

    parser.add_argument(
        "--autostart",
        action="store_true",
        help="Start every enabled server once the panel is up.",
    )

    parser.add_argument(
        "--keep-servers",
        action="store_true",
        help="Do not stop running servers when the panel exits.",
    )

    args = parser.parse_args()

    return run_server(
        host="0.0.0.0" if args.lan else args.host,
        port=args.port,
        autostart=args.autostart,
        keep_servers=args.keep_servers,
    )


if __name__ == "__main__":
    raise SystemExit(main())
