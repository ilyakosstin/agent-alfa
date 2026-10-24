#!/bin/sh
# Выкладка на сервер: rsync кода → docker compose up --build. Запуск из корня репозитория или из deploy/.
#   DEPLOY_HOST=user@91.188.212.151 deploy/deploy.sh          # код + перезапуск
#   DEPLOY_HOST=user@91.188.212.151 deploy/deploy.sh --env    # ещё и скопировать локальные .env (первый раз)
# Переменные: DEPLOY_HOST (обязательна), DEPLOY_DIR (по умолчанию ~/agent-alfa), SITE (имя для HTTPS).
set -eu
cd "$(dirname "$0")/.."
: "${DEPLOY_HOST:?DEPLOY_HOST=user@host}"
DIR="${DEPLOY_DIR:-agent-alfa}"
SSH="ssh ${DEPLOY_SSH_OPTS:-}"

rsync -az --delete -e "$SSH" \
	--exclude '.git' --exclude '.venv' --exclude 'node_modules' --exclude '__pycache__' --exclude '.pytest_cache' \
	--exclude '.env' --exclude '-' --exclude 'data' --exclude 'analit' --exclude '*.pdf' \
	--exclude 'agent/web/dist' --exclude 'agent/runs' --exclude 'news_parser/logs' \
	./ "$DEPLOY_HOST:$DIR/"

if [ "${1:-}" = "--env" ]; then
	for m in news_parser agent rag; do
		scp ${DEPLOY_SSH_OPTS:-} "$m/.env" "$DEPLOY_HOST:$DIR/$m/.env"
	done
fi

$SSH "$DEPLOY_HOST" "cd $DIR/deploy && ${SITE:+SITE=$SITE} docker compose up -d --build --remove-orphans && docker image prune -f >/dev/null && docker compose ps"
