#!/usr/bin/env python3
"""HostStick - START.

Just double-click this file (or run it) to start HostStick.
It does NOT open a web browser; the panel address is printed below.

Advanced options (a different port, status, logs, ...) live in hoststick.py,
for example:

    python3 hoststick.py status
    python3 hoststick.py start --port 64002
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def _pause():
    try:
        input("\nPress Enter to close this window (HostStick keeps running)...")
    except (EOFError, KeyboardInterrupt):
        pass


def main():
    if not (ROOT / "hoststick.py").is_file():
        print("hoststick.py was not found next to this launcher.")
        _pause()
        return 1

    from core.cli import main as cli_main

    sys.argv = ["hoststick.py", "start"]
    code = cli_main()

    print()
    print("HostStick panel: http://127.0.0.1:64001")
    print("On your network: http://<this-computer-ip>:64001")
    print("To stop it later, double-click 'Stop HostStick.py'.")
    _pause()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
