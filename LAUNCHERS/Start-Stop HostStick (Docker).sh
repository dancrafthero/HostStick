#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
DATA_DIR="$ROOT/hoststick"
CONTAINER=hoststick
IMAGE=ghcr.io/dancrafthero/hoststick:latest

if ! command -v docker >/dev/null 2>&1; then
    echo "Docker is not installed or is not on PATH." >&2
    exit 1
fi

if ! docker info >/dev/null 2>&1; then
    echo "Docker is not running or the current user cannot access it." >&2
    exit 1
fi

if docker container inspect "$CONTAINER" >/dev/null 2>&1; then
    RUNNING=$(docker inspect --format '{{.State.Running}}' "$CONTAINER")
    if [ "$RUNNING" = true ]; then
        echo "Stopping HostStick Docker container..."
        docker stop --time 120 "$CONTAINER"
        echo "HostStick stopped."
    else
        echo "Starting HostStick Docker container..."
        docker start "$CONTAINER"
        echo "HostStick is running at http://localhost:64001"
    fi
    exit 0
fi

mkdir -p "$DATA_DIR"
echo "Downloading $IMAGE..."
docker pull "$IMAGE"

set -- \
    --name "$CONTAINER" \
    --init \
    --restart unless-stopped \
    --stop-timeout 120 \
    --memory 2g \
    --memory-reservation 1g \
    --publish 64001:64001/tcp \
    --publish 25565:25565/tcp \
    --publish 19132:19132/udp \
    --volume "$DATA_DIR:/data"

if [ -e /etc/localtime ]; then
    set -- "$@" --volume /etc/localtime:/etc/localtime:ro
fi

if [ -e /etc/timezone ]; then
    set -- "$@" --volume /etc/timezone:/etc/timezone:ro
fi

docker run --detach "$@" "$IMAGE"
echo "HostStick is running at http://localhost:64001"
