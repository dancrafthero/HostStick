# HostStick launchers

These folders hold **double-clickable** launchers for each desktop, so you do
not have to run a `.py` file from a terminal (which Windows and some Linux
desktops refuse to launch by double-click).

HostStick itself is written in Python 3, so the machine must have **Python 3
installed** (Linux and macOS almost always do; on Windows, install it from
<https://www.python.org/downloads/windows/> — the Windows launchers open that
page for you if Python is missing).

| Folder     | Files                                                                              |
|------------|------------------------------------------------------------------------------------|
| `Windows/` | `Start HostStick.bat`, `Stop HostStick.bat`, `HostStick Tasks.bat`                 |
| `Linux/`   | `Start HostStick.desktop`, `Stop HostStick.desktop`, `HostStick Tasks.desktop` (+ the `.sh` scripts they call) |
| `macOS/`   | `Start HostStick.command`, `Stop HostStick.command`, `HostStick Tasks.command`     |

Each set does the same three things:

- **Start** — starts the HostStick panel (games keep their saved state; start
  servers from the panel or with the Tasks launcher).
- **Stop** — saves and stops all running servers, then stops the panel.
- **Tasks** — shows the available commands and lets you run one, e.g. `status`,
  `start --port 64002` (a different panel port), or `list`.

The launchers are thin wrappers around `hoststick.py` in the HostStick folder
(one level up), which is also the full command-line tool:

```
python3 hoststick.py status
python3 hoststick.py start --port 64002
```

## Notes per platform

**Windows** — double-click `Start HostStick.bat`. (Windows usually refuses to
run `.py` files by double-click, so use the `.bat`.) It looks for Python via
`py -3`, then `python`, then `python3`.

**Linux** — double-click `Start HostStick.desktop`. On some desktops the first
launch asks you to **"Allow Launching"** / mark it trusted; if double-clicking
does not work, either right-click the file and choose **Run**, or run the
matching `.sh` script:

```
./start-hoststick.sh
./stop-hoststick.sh
./hoststick-tasks.sh
```

**macOS** — double-click `Start HostStick.command`. macOS opens it in Terminal.
If macOS refuses to run it, right-click it and choose **Open** once.

> The panel address is `http://127.0.0.1:64001` (and `http://<this-computer-ip>:64001`
> from another device on the same network).
