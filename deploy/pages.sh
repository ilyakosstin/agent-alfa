#!/bin/sh
# Статика $mol для GitHub Pages публичного репозитория: главная Альфа-Бизнеса (business) и панель агента (panel).
# Бандлы берутся с дев-сервера MAM (он пересобирает их по запросу), панели прописывается адрес API сервера.
#   PAGES_REPO=git@github.com:<user>/<repo>.git deploy/pages.sh
# Переменные: PAGES_REPO (обязательна), API_URL (по умолчанию https://91-188-212-151.sslip.io), MAM_URL (http://localhost:9080).
set -eu
cd "$(dirname "$0")/.."
: "${PAGES_REPO:?PAGES_REPO=git@github.com:<user>/<repo>.git}"
API="${API_URL:-https://91-188-212-151.sslip.io}"
MAM="${MAM_URL:-http://localhost:9080}"
OUT="$(mktemp -d)"

for m in business panel; do
	curl -sf "$MAM/bog/agent-alfa/$m/-/web.js" -o /dev/null
	curl -sf "$MAM/bog/agent-alfa/$m/-/web.audit.js" | grep -q 'Audit passed' || { echo "audit failed: $m" >&2; exit 1; }
	mkdir -p "$OUT/$m/-"
	cp "$m/-/index.html" "$m/-/web.js" "$OUT/$m/-/"
	cp "$m"/-/web.locale=*.json "$OUT/$m/-/" 2>/dev/null || true
done

sed -i.bak "s#<meta charset=\"utf-8\" />#<meta charset=\"utf-8\" />\\
		<meta name=\"bog_agentalfa_api\" content=\"$API\" />#" "$OUT/panel/-/index.html"
rm "$OUT/panel/-/index.html.bak"

cat > "$OUT/index.html" <<'HTML'
<!doctype html>
<meta charset="utf-8" />
<meta http-equiv="refresh" content="0; url=business/-/index.html" />
<title>Альфа-Бизнес · демо</title>
<a href="business/-/index.html">Альфа-Бизнес · демо</a>
HTML
touch "$OUT/.nojekyll"

git -C "$OUT" init -q -b gh-pages
git -C "$OUT" add -A
git -C "$OUT" commit -q -m "Pages: business + panel ($(git rev-parse --short HEAD))"
git -C "$OUT" push -q --force "$PAGES_REPO" gh-pages
echo "pushed to $PAGES_REPO (gh-pages): business/-/index.html, panel/-/index.html → API $API"
