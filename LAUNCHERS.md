# HostStick launchers

Everything you double-click is in **one folder — `Launchers/`** — one file per
system:

| System  | Launcher                                |
|---------|-----------------------------------------|
| Windows | `Start-Stop HostStick (Windows).bat`    |
| Linux   | `Start-Stop HostStick (Linux).desktop`  |
| macOS   | `Start-Stop HostStick (macOS).command`  |

Double-click yours and it does the sensible thing automatically:

- **HostStick is stopped** → it starts the panel.
- **HostStick is running** → it saves and stops every server, then stops the panel.

(So a single file both starts and stops — no separate Start/Stop to pick between.)
Windows uses `.bat` (Windows usually refuses to run a `.py` by double-click);
macOS `.command` opens Terminal.

Extra launchers and the helper scripts live in **`tools/`**:

- **`Setup Python (…)`** — downloads a private Python into the drive. Only
  needed on a computer with **no** Python; needs internet once.
- **`HostStick Tasks (…)`** — shows the commands and lets you run one
  (`status`, `start --port 64002`, `list`, `stop`, …).
- `start-stop-hoststick.sh` — the script the Linux/macOS launchers call.
- `fetch-python.sh` / `fetch-python.ps1` — the Python downloader itself.

## Python (bundled-first)

HostStick is a Python 3 app but its launchers **prefer the Python bundled on the
drive** (`runtime/python/<platform>/`, exactly like the bundled Java) and fall
back to a **system Python 3**. So a computer that already has Python 3 just
works; a computer with **no** Python runs **Setup Python** once. No install, no
admin, needs internet once.

To make one drive work on **any** OS, run `tools/fetch-python.sh --all`
(Linux/macOS) once — it fetches Windows, Linux (x64 + arm64) and macOS (x64 +
arm64) into `runtime/python/`. `runtime/` is not part of the released code and is
preserved across updates.

## Platform notes

- **Windows** — double-click `Launchers/Start-Stop HostStick (Windows).bat`.
- **Linux** — double-click `Launchers/Start-Stop HostStick (Linux).desktop`. If a
  desktop refuses to launch it, right-click → **Run** (the first time it may ask
  you to allow it), or run `tools/start-stop-hoststick.sh` in a terminal.
- **macOS** — double-click `Launchers/Start-Stop HostStick (macOS).command`. If
  macOS blocks it, right-click → **Open** once.

> Panel address: `http://127.0.0.1:64001` (and `http://<this-computer-ip>:64001`
> from another device on the same network).
