# HostStick

**WARNING: This project was made using AI.**

**HostStick is a portable Minecraft server manager that runs from a USB stick
or a folder, with a clean web control panel in your browser.** Plug in a drive,
start HostStick, and manage Minecraft servers: create them, pick a version, edit
settings, manage players, install mods, all from one simple panel. Nothing gets
installed on the computer.

> HostStick is free and open source (MIT). There is no account and nothing to
> buy.

---

## What you get

- **Portable:** runs from a USB stick, external drive, or any folder, on
  Windows, Linux or macOS.
- **One web panel:** everything is managed on port 64001.
- **Server softwares:** Vanilla, Paper, Purpur, Fabric, Forge, NeoForge, Spigot,
  Bukkit and Sponge, each with its own version list.
- **Advanced configuration:** a broad set of settings and options, such as
  player databases, gamerules, memory configuration and more.
- **Mods & plugins:** search and install straight from Modrinth.
- **Backups & schedules:** automatic backups and scheduled restarts.
- **Play with friends:** local Wi-Fi players join directly; for friends outside
  your network HostStick uses a relay (set up separately, see below).

---

## Requirements

HostStick is a Python app that starts Minecraft servers, so it needs Python and
Java. You have two ways to provide them:

- **Python 3.9 or newer.** Use the Python already on your computer, or put one
  on the drive with the **Setup Python** launcher (needs internet once). Once a
  Python is on the drive, that stick works on any machine.
- **Java**, to actually run Minecraft servers. Which version a server needs
  depends on the Minecraft version (Java 8, 17, 21 or 25), and HostStick picks
  the right one for you. Use the Java on your computer, or fetch one onto the
  drive with the `tools/fetch-java` scripts (needs internet once).

Either way nothing is _installed_ on the computer. Other things to know:

- **A USB stick, external drive, or plain folder** to hold everything.
- **Admin permissions** may be needed on some systems. On Windows, letting a
  server through the firewall triggers a permission prompt.

---

## Install (put it on a USB stick or drive)

There is nothing to install: HostStick is portable and runs from wherever it
lives. To "install" it, just copy the folder onto your drive.

1. Download this project: on GitHub click **Code**, then **Download ZIP**, and
   unzip it. (Or, with git:
   `git clone https://github.com/dancrafthero/HostStick.git`.)
2. Plug in your USB stick or external drive.
3. Copy the whole `HostStick` folder onto the drive.
   - **Windows:** open the drive in File Explorer and drag the folder in.
   - **macOS:** open the drive in Finder and drag the folder in.
   - **Linux:** copy it with your file manager, or
     `cp -r HostStick /media/<you>/<DRIVE>/`.
4. Done. You can now run HostStick from that drive on any computer.

Tips:

- Format the drive as **exFAT**, so it works on every OS out of the box.
- **Never** unplug the drive while HostStick is running; use the launcher to
  stop it first so your worlds are saved.

---

## Run it

Start HostStick, then open the panel in your browser at
**`http://127.0.0.1:64001`**. (You can also reach the panel from other devices
using a local (LAN) or relay address that starts with `http://`.)

Everything you double-click lives in one folder, **`LAUNCHERS/`**, one file per
system (full details: [`LAUNCHERS/README.md`](LAUNCHERS/README.md)):

| System        | Launcher                                          |
| ------------- | ------------------------------------------------- |
| Windows       | `Start-Stop HostStick (Windows).bat`              |
| Linux (x64)   | `Start-Stop HostStick (Linux x64)`                |
| Linux (arm64) | `Start-Stop HostStick (Linux arm64)`              |
| macOS         | `Start-Stop HostStick (macOS).command`            |
| Docker        | `sh "LAUNCHERS/Start-Stop HostStick (Docker).sh"` |

The desktop launchers start HostStick if it is stopped, or stop it (saving
your worlds first) if it is running. On Linux pick x64 for a normal PC or arm64
for ARM. It is a native program because Linux file managers only run an
executable on double-click (scripts and `.desktop` files just open in an
editor). For Docker, use the command in the Docker section below instead.

HostStick is a Python 3 app but needs no Python install: the launchers use the
Python on the drive (`runtime/python/`) if present, or a system Python 3
otherwise. If a computer has neither, run `tools/Setup Python ...` once (needs
internet). The launchers only open the panel; they do not open a browser for
you, and you can close their window (HostStick keeps running).

---

## Run with Docker

### Run the published image

The ready-to-run example downloads the published image; it does not build from
source. From the repository root, run:

```sh
docker compose --project-directory templates/docker \
  -f templates/docker/services/compose.yaml pull
docker compose --project-directory templates/docker \
  -f templates/docker/services/compose.yaml up -d
```

Open the panel at `http://localhost:64001`. Data is stored in
`templates/docker/hoststick/` on the host. The container includes Java 21 and
starts enabled servers automatically after restarts; it stops servers cleanly
when the container is stopped. The `services/hoststick/.env` file sets the
container timezone and can be edited for your location. No database is
required. The release workflow publishes
`ghcr.io/dancrafthero/hoststick`; GHCR must allow public pulls for this example
to work without logging in. After the first release
publishes the package, make it public in the package's GitHub settings if it is
private.

The ready-to-use deployment layout is:

```text
templates/docker/
├── hoststick/ (created at runtime; persistent container data)
└── services/
    ├── compose.yaml -> ../../../examples/compose.yaml
    └── hoststick/
        └── .env
```

Only `services/hoststick/.env` is included initially. Compose mounts
`templates/docker/hoststick/` at `/data` in the container, where HostStick
creates its configuration, server, backup, log and runtime directories. The
Compose file is a symlink to the shared example, so the image, ports, resource
limits and shutdown settings stay consistent. The `--project-directory
templates/docker` option keeps the bind mount and `.env` paths anchored to this
template, even though the Compose file is under `services/`.

The Compose example publishes the panel, the default Java server port
(`25565/tcp`) and Bedrock port (`19132/udp`). Add a `ports` entry for each
additional server port you configure in HostStick. The panel port is published
on the host's network interfaces; restrict access with your firewall and set a
panel password before exposing it beyond a trusted network.

To run it directly without Compose, from the repository root:

```sh
mkdir -p templates/docker/hoststick
docker pull ghcr.io/dancrafthero/hoststick:latest
docker run -d \
  --name hoststick \
  --init \
  --restart unless-stopped \
  --stop-timeout 120 \
  --memory 2g \
  --memory-reservation 1g \
  -p 64001:64001/tcp \
  -p 25565:25565/tcp \
  -p 19132:19132/udp \
  --env-file templates/docker/services/hoststick/.env \
  -v "$PWD/templates/docker/hoststick:/data" \
  -v /etc/localtime:/etc/localtime:ro \
  -v /etc/timezone:/etc/timezone:ro \
  ghcr.io/dancrafthero/hoststick:latest
```

To build and run the image from the source instead, use the root-level Compose
file: `docker compose up --build -d`. It tags the local image as `hoststick:dev`
and stores its data in `docker/dist/`. CI tests the repository's bundled Python
version, 3.12.16, on pull requests and release tags; publishing a GitHub Release
builds and pushes versioned and `latest` images. The `pr-review.yaml` workflow
publishes same-repository previews as
`ghcr.io/dancrafthero/hoststick:pr-<number>`. Fork pull requests still build
the image, but cannot publish to this repository's package.

Alternatively, the Docker launcher in `LAUNCHERS/` downloads the published
image on first use and toggles the container between running and stopped on
later runs. Its data is stored in the repository-root `hoststick/` directory.

## Playing with friends

- **Same Wi-Fi:** friends join using your computer's address and the server's
  port. No setup needed.
- **Anywhere else:** HostStick uses a relay (similar to playit.gg). The relay
  server is open source, see the
  [HostStick-Relay](https://github.com/dancrafthero/HostStick-Relay) repo, and
  you run it yourself on an always-on machine (a home server, Raspberry Pi, or a
  cheap VPS). Once it is running, open **Relay** in the panel and connect.

---

## Project layout

| Path                                     | What it is                                                                      |
| ---------------------------------------- | ------------------------------------------------------------------------------- |
| `api.py`                                 | panel entry point                                                               |
| `hoststick.py`                           | command-line entry point                                                        |
| `LAUNCHERS/`                             | launchers for each OS and Docker ([`LAUNCHERS/README.md`](LAUNCHERS/README.md)) |
| `tools/`                                 | extra launchers (Setup Python, Tasks) and helper scripts                        |
| `panel/`                                 | the web panel (HTML/CSS/JS)                                                     |
| `core/`                                  | server management, panel API, relay client                                      |
| `bin/`                                   | the relay tunnel agent (client side)                                            |
| `config/`                                | default configuration                                                           |
| `examples/compose.yaml`                  | shared Compose configuration for the published image                            |
| `templates/docker/`                      | ready-to-run Docker deployment layout                                           |
| `runtime/`                               | bundled Python, Java and the relay agent (not part of the code download)        |
| `servers/`, `data/`, `logs/`, `backups/` | created automatically at runtime                                                |

---

## License

MIT, see [LICENSE](LICENSE).
