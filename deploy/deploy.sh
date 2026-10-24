#!/bin/sh
# Выкладка на сервер: код по ssh (tar) (+ сборки $mol business и panel, если запущен дев-сервер MAM) → docker compose up --build.
#   DEPLOY_HOST=user@91.188.212.151 deploy/deploy.sh          # код + перезапуск
#   DEPLOY_HOST=user@91.188.212.151 deploy/deploy.sh --env    # ещё и скопировать news_parser/.env и agent/.env (первый раз)
# Переменные: DEPLOY_HOST (обязательна), DEPLOY_DIR (по умолчанию ~/agent-alfa), SITE (имя для HTTPS),
# MAM_URL (дев-сервер MAM, по умолчанию http://localhost:9080; недоступен — статика на сервере не меняется).
set -eu
cd "$(dirname "$0")/.."
: "${DEPLOY_HOST:?DEPLOY_HOST=user@host}"
DIR="${DEPLOY_DIR:-agent-alfa}"
# одно ssh-соединение на всю выкладку: сервер ограничивает частоту новых подключений
SSH_OPTS="-o ControlMaster=auto -o ControlPath=/tmp/deploy-%C -o ControlPersist=120 ${DEPLOY_SSH_OPTS:-}"
SSH="ssh $SSH_OPTS"

# tar через ssh: на сервере не нужен rsync; удалённые из репозитория файлы на сервере остаются
EXCLUDES="--exclude=.git --exclude=.venv --exclude=node_modules --exclude=__pycache__ --exclude=.pytest_cache \
	--exclude=.env --exclude=./data --exclude=./analit --exclude=*.pdf --exclude=./agent/web/dist --exclude=./agent/runs \
	--exclude=./news_parser/logs --exclude=-"
# shellcheck disable=SC2086
COPYFILE_DISABLE=1 tar --no-xattrs -czf - $EXCLUDES . | $SSH "$DEPLOY_HOST" "mkdir -p $DIR && tar -xzf - -C $DIR"

MAM="${MAM_URL:-http://localhost:9080}"
if curl -sf -m 5 "$MAM" >/dev/null; then
	for m in business panel; do
		curl -sf "$MAM/bog/agent-alfa/$m/-/web.js" -o /dev/null
		curl -sf "$MAM/bog/agent-alfa/$m/-/web.audit.js" | grep -q 'Audit passed' || { echo "audit failed: $m" >&2; exit 1; }
	done
	COPYFILE_DISABLE=1 tar --no-xattrs -czf - --exclude='*.test.js*' --exclude=web.audit.js business/- panel/- \
		| $SSH "$DEPLOY_HOST" "cd $DIR && rm -rf business/- panel/- && tar -xzf -"
else
	echo "MAM dev server $MAM is not running: \$mol static is not updated" >&2
fi

if [ "${1:-}" = "--env" ]; then
	for m in news_parser agent; do
		scp $SSH_OPTS "$m/.env" "$DEPLOY_HOST:$DIR/$m/.env"
	done
fi

$SSH "$DEPLOY_HOST" "cd $DIR && ${SITE:+SITE=$SITE} docker compose -f docker-compose.yml -f deploy/docker-compose.server.yml up -d --build --remove-orphans && docker image prune -f >/dev/null && docker compose -f docker-compose.yml -f deploy/docker-compose.server.yml ps"
