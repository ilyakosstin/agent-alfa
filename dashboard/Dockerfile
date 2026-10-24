# Дашборд парсера на $mol: сборка в монорепозитории MAM (https://github.com/hyoo-ru/mam) и раздача статикой через nginx.
# Модуль лежит в MAM как bog/agent-alfa/dashboard (см. README.md); $mol и зависимости MAM клонирует при сборке (нужна сеть).
FROM node:24 AS build
WORKDIR /mam
RUN git clone --depth 1 https://github.com/hyoo-ru/mam.git . && npm install --no-audit --no-fund
COPY . bog/agent-alfa/dashboard/
RUN npx mam bog/agent-alfa/dashboard && test -f bog/agent-alfa/dashboard/-/web.js

FROM nginx:1.27-alpine
COPY --from=build /mam/bog/agent-alfa/dashboard/-/ /usr/share/nginx/html/
# Шаблон подставляет DASHBOARD_API (URL news_parser API для БРАУЗЕРА, закодированный: http%3A%2F%2Flocalhost%3A8000)
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
ENV DASHBOARD_API=http%3A%2F%2Flocalhost%3A8000
EXPOSE 80
