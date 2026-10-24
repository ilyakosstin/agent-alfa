#!/bin/sh
# Выкладка на сервер: rsync кода (+ сборки $mol business и panel, если запущен дев-сервер MAM) → docker compose up --build.
#   DEPLOY_HOST=user@91.188.212.151 deploy/deploy.sh          # код + перезапуск
#   DEPLOY_HOST=user@91.188.212.151 deploy/deploy.sh --env    # ещё и скопировать локальные .env (первый раз)
# Переменные: DEPLOY_HOST (обязательна), DEPLOY_DIR (по умолчанию ~/agent-alfa), SITE (имя для HTTPS),
# MAM_URL (дев-сервер MAM, по умолчанию http://localhost:9080; недоступен — статика на сервере не меняется).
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

MAM="${MAM_URL:-http://localhost:9080}"
if curl -sf -m 5 "$MAM" >/dev/null; then
	for m in business panel; do
		curl -sf "$MAM/bog/agent-alfa/$m/-/web.js" -o /dev/null
		curl -sf "$MAM/bog/agent-alfa/$m/-/web.audit.js" | grep -q 'Audit passed' || { echo "audit failed: $m" >&2; exit 1; }
	done
	rsync -azR --delete -e "$SSH" --exclude '*.test.js*' --exclude 'web.audit.js' business/-/ panel/-/ "$DEPLOY_HOST:$DIR/"
else
	echo "MAM dev server $MAM is not running: \$mol static is not updated" >&2
fi

if [ "${1:-}" = "--env" ]; then
	for m in news_parser agent rag; do
		scp ${DEPLOY_SSH_OPTS:-} "$m/.env" "$DEPLOY_HOST:$DIR/$m/.env"
	done
fi

$SSH "$DEPLOY_HOST" "cd $DIR/deploy && ${SITE:+SITE=$SITE} docker compose up -d --build --remove-orphans && docker image prune -f >/dev/null && docker compose ps"
