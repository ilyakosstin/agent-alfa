#!/usr/bin/env bash
# Запуск и обслуживание проекта одной командой.
#   ./run.sh            собрать (с кэшем) и запустить всё: PostgreSQL, парсер новостей (worker + API), агент с веб-интерфейсом
#   ./run.sh agent      пересобрать и перезапустить только агента (быстро: без парсера и базы)
#   ./run.sh front      пересобрать только фронтенд alfa_web и подложить в работающий агент (секунды, без перезапуска)
#   ./run.sh logs       журнал агента и парсера
#   ./run.sh status     состояние контейнеров и готовность сайта
#   ./run.sh stop       остановить (данные сохраняются)
#   ./run.sh clean      остановить и удалить данные базы (тома docker)
# Первая сборка долгая (скачивается torch ~1 ГБ и модули $mol); повторные берут кэш BuildKit (uv и MAM) и занимают минуты и меньше.
set -euo pipefail
cd "$(dirname "$0")"
export DOCKER_BUILDKIT=1 COMPOSE_DOCKER_CLI_BUILD=1

URL=http://localhost:8080

need_env() {
    # единственный файл настроек на весь проект: ключ LLM читают агент, парсер новостей и rag
    if [ ! -f .env ]; then
        cp .env.example .env
        echo "Создан .env из шаблона — впишите в него LLM_API_KEY (без ключа сайт работает в режиме заглушки на готовой аналитике)."
    elif grep -q '^LLM_API_KEY=changeme' .env; then
        echo "В .env не задан LLM_API_KEY — работает режим заглушки на готовой аналитике."
    fi
}

wait_ready() {
    printf "Жду, пока сайт поднимется"
    for _ in $(seq 1 120); do
        if curl -sf "$URL/api/meta" >/dev/null 2>&1; then
            echo " — готово."
            return 0
        fi
        printf "."
        sleep 2
    done
    echo
    echo "Сайт не отвечает за 4 минуты — смотрите ./run.sh logs" >&2
    return 1
}

urls() {
    cat <<EOF

  Сайт (клиент «Альфа-Бизнес»):      $URL
  Консоль разработчика:               $URL/#!section=pipeline
  Обновление новостей (консоль):      $URL/#!section=update
  API данных (Swagger):               http://localhost:8000/docs
EOF
}

case "${1:-up}" in
    up|all)
        need_env
        docker compose up -d --build
        wait_ready && urls
        ;;
    agent)
        need_env
        docker compose up -d --build --no-deps agent
        wait_ready && urls
        ;;
    front)
        ./rebuild_front.sh
        ;;
    logs)
        docker compose logs -f --tail 50 agent worker
        ;;
    status)
        docker compose ps
        if curl -sf "$URL/api/meta" >/dev/null 2>&1; then echo "Сайт отвечает: $URL"; else echo "Сайт не отвечает"; fi
        ;;
    stop|down)
        docker compose down
        ;;
    clean)
        docker compose down -v
        ;;
    *)
        sed -n '2,9p' "$0"
        exit 1
        ;;
esac
