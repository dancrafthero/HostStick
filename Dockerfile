FROM python:3.12.16-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends openjdk-21-jre-headless \
    && rm -rf /var/lib/apt/lists/*

COPY . /app

RUN mkdir -p /opt/hoststick-defaults \
    && mv /app/config /opt/hoststick-defaults/config \
    && mkdir -p /data \
    && for directory in backups config data logs runtime servers; do \
        rm -rf "/app/$directory"; \
        ln -s "/data/$directory" "/app/$directory"; \
    done

COPY --chmod=755 docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh

VOLUME ["/data"]
EXPOSE 64001/tcp 25565/tcp 19132/udp

ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
