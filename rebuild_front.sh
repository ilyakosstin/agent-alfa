#!/usr/bin/env bash
# Пересобирает только фронтенд (alfa_web) и подкладывает сборку в уже запущенный контейнер agent — без пересборки Python-образа и без перезапуска.
#   ./rebuild_front.sh            сборка + копирование в работающий agent (обновите страницу в браузере)
#   ./rebuild_front.sh --image    дополнительно пересобрать образ agent, чтобы сборка пережила пересоздание контейнера
set -euo pipefail
cd "$(dirname "$0")"

tag=alfa-web-front
docker build --target mol -f agent/Dockerfile.server -t "$tag" .   # стадия mol: слои с клоном MAM и npm install берутся из кэша

tmp=$(docker create "$tag")
trap 'docker rm -f "$tmp" >/dev/null' EXIT

out=$(mktemp -d)
docker cp "$tmp:/mam/bog/agent-alfa/alfa_web/-/." "$out"

agent=$(docker compose ps -q agent || true)
if [ -n "$agent" ] && [ "$(docker inspect -f '{{.State.Running}}' "$agent")" = "true" ]; then
    docker exec "$agent" sh -c 'rm -rf /repo/alfa_web/-/* && mkdir -p /repo/alfa_web/-'
    docker cp "$out/." "$agent:/repo/alfa_web/-"
    echo "Фронтенд обновлён в контейнере agent: http://localhost:8080 (обновите страницу)"
else
    echo "Контейнер agent не запущен: фронтенд собран, запустите docker compose up -d agent --build"
fi
rm -rf "$out"

if [ "${1:-}" = "--image" ]; then
    docker compose build agent
fi
