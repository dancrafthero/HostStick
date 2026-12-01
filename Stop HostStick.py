#!/usr/bin/env python3
"""HostStick - STOP.

Double-click this file (or run it) to stop the HostStick panel and to save
and stop all running servers.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def _pause():
    try:
        input("\nPress Enter to close this window...")
    except (EOFError, KeyboardInterrupt):
        pass


def main():
    if not (ROOT / "hoststick.py").is_file():
        print("hoststick.py was not found next to this launcher.")
        _pause()
        return 1

    from core.cli import main as cli_main

    sys.argv = ["hoststick.py", "stop"]
    code = cli_main()
    _pause()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
