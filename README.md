# HostStick

**WARNING: This project was made using AI. Roughly 95% of the actual code is vibe-coded.**

**HostStick is a portable Minecraft server manager that runs from a USB stick
or a folder, with a clean web control panel in your browser.** Plug in a drive,
start HostStick, and manage Minecraft servers — create them, pick a version,
edit settings, manage players, install mods — all from one simple panel.
Nothing gets installed on the computer, and no admin rights are needed.

> HostStick is free and open source (MIT). There is no account and nothing to
> buy.

---

## What you get

- **Portable:** runs from a USB stick, external drive, or any folder — Windows,
  Linux or macOS.
- **One web panel:** everything is managed at `http://127.0.0.1:64001`.
- **Minecraft servers:** Vanilla, Paper, Fabric, Forge, NeoForge, Spigot,
  Bukkit and Sponge, with the version list for each.
- **Per-server options:** memory, ports, world settings, server icon.
- **Players:** whitelist, operators, and bans (players + IPs).
- **Mods & plugins:** search and install straight from Modrinth.
- **Backups & schedules:** automatic backups and scheduled restarts.
- **Play with friends:** local Wi-Fi players join directly; for friends outside
  your network HostStick uses a **relay** (set up separately — see below).

---

## Requirements

- **Python 3.9 or newer** (tested on 3.12).
- **Java** to actually run Minecraft servers. Which Java depends on the
  Minecraft version (Java 8, 17, 21 or 25) — HostStick picks the right one for
  each version. Install the Java versions you need, or use a ready-to-run
  HostStick release that bundles them.
- A **USB stick or external drive** is optional but recommended — that's what
  makes it portable.

---

## Install (put it on a USB stick or drive)

There is **nothing to install** — HostStick is portable and runs from wherever
it lives. To "install" it, you simply copy the folder onto your drive:

1. Download this project: on GitHub click **Code → Download ZIP**, then unzip
   it. (Or, if you use git: `git clone https://github.com/<you>/HostStick.git`.)
2. Plug in your USB stick or external drive.
3. **Copy the whole `HostStick` folder onto the drive.**
   - **Windows:** open the drive in File Explorer and drag the folder in.
   - **macOS:** open the drive in Finder and drag the folder in.
   - **Linux:** copy it with your file manager, or
     `cp -r HostStick /media/<you>/<DRIVE>/`.
4. Done. You can now run HostStick from that drive on any computer.

> Tip: keep the folder at the top level of the drive so it's easy to find.

---

## Run it

Start HostStick, then open the panel in your browser at
**`http://127.0.0.1:64001`**. (Your phone or another computer on the same
Wi-Fi can use `http://<this-computer-ip>:64001`.)

The easiest way is the **double-click launcher for your system** — open the
matching folder, or see [`LAUNCHERS.md`](LAUNCHERS.md). Each folder has a
**Start**, a **Stop**, a **Tasks** and a **Setup Python** launcher:

**Windows**
- Double-click **`Windows/Start HostStick.bat`** (Windows refuses to run `.py`
  files by double-click, so use the `.bat`).
- To stop, double-click **`Windows/Stop HostStick.bat`**.

**macOS**
- Double-click **`macOS/Start HostStick.command`**.
- To stop, double-click **`macOS/Stop HostStick.command`**.

**Linux**
- Double-click **`Linux/Start HostStick.desktop`** — if it won't run, right-click
  it and choose **Run**, or run `Linux/start-hoststick.sh` in a terminal.
- To stop, double-click **`Linux/Stop HostStick.desktop`** (or
  `Linux/stop-hoststick.sh`).

HostStick is a Python 3 app but needs **no Python install**: the launchers use
the Python **bundled on the drive** (`runtime/python/`), or a system Python 3 if
present. If a computer has neither, double-click **Setup Python** once (needs
internet) to download a private Python into the drive.

There are also plain **`Start HostStick.py`** / **`Stop HostStick.py`** launchers
next to this file, for any system where double-clicking a `.py` works.

The start files only open the panel — they do **not** open a browser for you,
and you can close their window (HostStick keeps running).

### Advanced (command line)
`hoststick.py` is the full command line — handy for running the panel on a
different port, checking status, or reading logs:

```bash
python3 hoststick.py start                # start the panel
python3 hoststick.py start --with-servers # also start your servers
python3 hoststick.py start --port 64002   # run the panel on another port
python3 hoststick.py status               # is it running?
python3 hoststick.py stop                 # save & stop servers, then the panel
```

---

## Your first server

1. **Versions** page → install a software and a version number (e.g. Paper 1.21).
2. **Servers** → **New Server** → pick the version, give it a name, choose memory.
3. Open the server's **Configuration** tab and tweak anything you like.
4. Press **Start**. Your server runs on its own port on your device.

Nothing is downloaded until you ask for it.

---

## Playing with friends

- **Same Wi-Fi:** friends can join using your computer's address and the
  server's port — no setup needed.
- **Anywhere else (outside your network):** HostStick uses a **relay** (similar
  to playit.gg). The relay server is **open source** — see the
  [HostStick-Relay](https://github.com/dancrafthero/HostStick-Relay) repo — and
  you run it yourself on an always-on machine (a home server, Raspberry Pi, or a
  cheap VPS). Once a relay is running, open **Relay** in the panel and connect.

---

## Project layout

| Path | What it is |
|------|------------|
| `api.py` | panel entry point |
| `hoststick.py` | command-line entry point |
| `Windows/`, `Linux/`, `macOS/` | double-click start/stop/tasks/setup launchers ([`LAUNCHERS.md`](LAUNCHERS.md)) |
| `tools/` | `fetch-python.sh` / `fetch-python.ps1` (bundled-Python downloader) |
| `Start HostStick.py`, `Stop HostStick.py` | plain `.py` launchers (where `.py` double-click works) |
| `panel/` | the web panel (HTML/CSS/JS) |
| `core/` | server management, panel API, relay client |
| `bin/` | the relay tunnel agent (client side) |
| `config/` | default configuration |
| `servers/`, `data/`, `logs/`, `backups/` | created automatically at runtime |

---

## Tests

```bash
python3 -m unittest discover -s core -p "test_*.py"
```

---

## License

MIT — see [LICENSE](LICENSE).
