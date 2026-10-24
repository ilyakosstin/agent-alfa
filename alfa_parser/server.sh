#!/usr/bin/env bash
# Запуск hybrid-сервера opendataloader-pdf с описанием изображений через VLM на routerai.ru.
# Использование:  ./server.sh [доп. аргументы сервера, напр. --port 5003]
# Остановка:      Ctrl+C
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

PY=".venv/bin/python"
[ -x "$PY" ] || { echo "Нет .venv. Создайте: python3 -m venv .venv && .venv/bin/pip install 'opendataloader-pdf[hybrid]' python-dotenv" >&2; exit 1; }
[ -f .env ] || { echo "Нет .env (см. .env.example)" >&2; exit 1; }
command -v java >/dev/null || { echo "Нужна Java 11+ (клиенту opendataloader-pdf)" >&2; exit 1; }

# --host 127.0.0.1: сервер держит ключ routerai, наружу его открывать не нужно.
# --ocr-lang: сканы русские; easyocr по умолчанию знает только английский.
# Порт 5003, а не 5002 по умолчанию: 5002 обычно занят штатным opendataloader-pdf-hybrid без этого VLM.
# Порт можно сменить: PORT=5010 ./server.sh (тогда parser.py --url http://127.0.0.1:5010)
exec "$PY" server.py \
    --host 127.0.0.1 \
    --port "${PORT:-5003}" \
    --ocr-lang "ru,en" \
    --enrich-picture-description \
    "$@"
