# HostStick launchers

Everything you double-click is in **one folder — `LAUNCHERS/`**:

| System        | Launcher                                |
|---------------|-----------------------------------------|
| Windows       | `Start-Stop HostStick (Windows).bat`    |
| Linux (x64)   | `Start-Stop HostStick (Linux x64)`      |
| Linux (arm64) | `Start-Stop HostStick (Linux arm64)`    |
| macOS         | `Start-Stop HostStick (macOS).command`  |

Double-click yours and it does the sensible thing automatically:

- **HostStick is stopped** → it starts the panel.
- **HostStick is running** → it saves and stops every server, then stops the panel.

### Why the Linux launcher has no extension
Linux file managers **run an executable** on double-click, but open *scripts* and
`.desktop` files in a **text editor** — which is why a `.desktop` launcher does
nothing in COSMIC / GNOME Files. A small native program is the one form that
double-clicks on almost every Linux desktop and file explorer (GNOME, KDE, XFCE,
COSMIC, …). It opens a terminal, runs the toggle, and shows a notification.

Pick **`Linux x64`** for ordinary PCs, **`Linux arm64`** for ARM machines
(e.g. a Raspberry Pi). `tools/Start-Stop HostStick (Linux).desktop` is kept as a
fallback for desktops that prefer a `.desktop`.

Extra launchers and helper scripts live in **`tools/`**:

- **`Setup Python (…)`** — downloads a private Python into the drive. Only
  needed on a computer with **no** Python; needs internet once.
- **`HostStick Tasks (…)`** — shows the commands and lets you run one
  (`status`, `start --port 64002`, `list`, `stop`, …).
- `start-stop-hoststick.sh` — the toggle script the launchers call.
- `launcher/` — the Go source for the Linux launcher.
- `fetch-python.sh` / `fetch-python.ps1` — the Python downloader.
- `fetch-java.sh` / `fetch-java.ps1` — the Java (JRE) downloader (`runtime/java/`).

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

- **Windows** — double-click `LAUNCHERS/Start-Stop HostStick (Windows).bat`.
- **Linux** — double-click `LAUNCHERS/Start-Stop HostStick (Linux x64)` (or
  `arm64`). If a file manager asks whether to run it, choose **Run**. Fallback:
  `bash tools/start-stop-hoststick.sh` in a terminal.
- **macOS** — double-click `LAUNCHERS/Start-Stop HostStick (macOS).command`. If
  macOS blocks it, right-click → **Open** once.

> Panel address: `http://127.0.0.1:64001` (and `http://<this-computer-ip>:64001`
> from another device on the same network).
