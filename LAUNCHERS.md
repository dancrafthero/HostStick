# HostStick launchers

These folders hold **double-clickable** launchers for each desktop, so you do
not have to run a `.py` file from a terminal (which Windows and some Linux
desktops refuse to launch by double-click).

| Folder     | Files                                                                                 |
|------------|---------------------------------------------------------------------------------------|
| `Windows/` | `Start HostStick.bat`, `Stop HostStick.bat`, `HostStick Tasks.bat`, `Setup Python.bat`  |
| `Linux/`   | `Start / Stop / HostStick Tasks / Setup Python .desktop` (+ the `.sh` scripts they call) |
| `macOS/`   | `Start / Stop / HostStick Tasks / Setup Python .command`                               |

Each set does the same things:

- **Start** — starts the HostStick panel (games keep their saved state).
- **Stop** — saves and stops all running servers, then stops the panel.
- **Tasks** — shows the commands and lets you run one (`status`,
  `start --port 64002`, `list`, …).
- **Setup Python** — downloads a private Python into the drive (see below).

The launchers are thin wrappers around `hoststick.py` in the HostStick folder
(one level up), which is also the full command-line tool.

## Python (bundled-first)

HostStick is a Python 3 app. Its launchers **prefer the Python bundled on the
drive** (`runtime/python/<platform>/`, exactly like the bundled Java) and fall
back to a **system Python 3** if that is missing. So:

- A machine that already has Python 3 → the launchers just work.
- A machine with **no** Python → double-click **Setup Python** once. It
  downloads a self-contained Python (python-build-standalone) into
  `runtime/python/<platform>/`; every launcher then uses it. No install, no
  admin, needs internet once.

To make one drive work on **any** OS, run `tools/fetch-python.sh --all`
(Linux/macOS) once — it fetches Windows, Linux (x64 + arm64) and macOS
(x64 + arm64) into `runtime/python/`.

Fetched interpreters live under `runtime/`, which is not part of the released
code and is preserved across updates.

## Notes per platform

**Windows** — double-click `Start HostStick.bat` (Windows usually refuses to run
`.py` files by double-click). It uses the bundled Python, else `py -3` →
`python` → `python3`. `Setup Python.bat` downloads via PowerShell.

**Linux** — double-click `Start HostStick.desktop`. On some desktops the first
launch asks you to **"Allow Launching"**; if double-clicking does nothing,
right-click the file and choose **Run**, or use the `.sh` scripts:

```
./start-hoststick.sh
./stop-hoststick.sh
./hoststick-tasks.sh
./setup-python.sh
```

**macOS** — double-click `Start HostStick.command` (opens Terminal). If macOS
refuses to run it, right-click and choose **Open** once.

> The panel address is `http://127.0.0.1:64001` (and `http://<this-computer-ip>:64001`
> from another device on the same network).
