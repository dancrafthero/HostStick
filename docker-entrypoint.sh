#!/bin/sh
set -eu

for directory in backups config data logs runtime servers; do
    mkdir -p "/data/$directory"
done

cp -an /opt/hoststick-defaults/config/. /data/config/

exec python3 /app/api.py --lan --port 64001 --autostart
