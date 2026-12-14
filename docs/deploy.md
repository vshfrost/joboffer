# Прод

Стек `infra/compose.prod.yaml` (проєкт `joboffer`) назовні відкритий лише через Cloudflare Tunnel (сервіс `cloudflared`).
Змінні — файл `/etc/joboffer/env` (шаблон з усіма змінними й коментарями: `infra/.env.prod.example`; значення вписує
оператор, у git їх нема). `JOBOFFER_WEB_PUBLIC_URL`, `JOBOFFER_AGENT_ALLOWED_HOSTS` і `JOBOFFER_MAIL_ADDRESS` обовʼязкові:
без них compose не стартує, типових значень нема.

```bash
JOBOFFER_VERSION=$(git describe --tags) docker compose -f infra/compose.prod.yaml --env-file /etc/joboffer/env up -d --build
docker compose -f infra/compose.prod.yaml --env-file /etc/joboffer/env run --rm sources   # прогін джерел вакансій
docker compose -f infra/compose.prod.yaml --env-file /etc/joboffer/env --profile mail run --rm mailsync   # синк пошти
docker compose -f infra/compose.prod.yaml --env-file /etc/joboffer/env --profile triage run --rm triage   # тріаж за правилами без LLM
docker compose -f infra/compose.prod.yaml --env-file /etc/joboffer/env --profile embeddings run --rm embeddings   # вектори фактів
```

## Версія і теги

Після кожного мержу в `main` workflow `release-tag.yml` ставить тег `vX.Y.(Z+1)` від найбільшого тега формату `vX.Y.Z`
(`scripts/next-tag.sh`; `v2`, `foo`, `v2.0.0-rc1` ігнорує). Тегів `vX.Y.Z` ще нема або HEAD уже має такий тег — нового
тега нема, тож перший тег власник ставить сам. Так само він піднімає мажорну чи середню частину:

```bash
git tag vX.Y.0 && git push origin vX.Y.0
```

Перед деплоєм: `git pull && git fetch --tags` (тег зʼявляється через хвилину після мержу). `JOBOFFER_VERSION` іде build-arg
`VERSION` (типово `unknown`) у файл `/app/VERSION` образу всіх сервісів з `app.Dockerfile`; без неї compose валідний, але
версія буде `unknown`. Агент MCP віддає версію в `serverInfo.version` і в read-only тулі `version`
(`{"name": "joboffer", "version": "v2.0.3"}`; між тегами — `v2.0.3-4-gabc1234`). Без файлу `VERSION` (запуск із вихідників)
це `git describe --tags --always`, без git — `unknown`.

Звірити: найновіший тег на віддаленому репо має збігатися з тулом `version` задеплоєного агента:

```bash
git ls-remote --tags --sort=-v:refname <remote> 'v*' | head -1
```

## Сервіси

- `postgres` (том `joboffer-pgdata`), `app` (`127.0.0.1:8797`), `agent` (`127.0.0.1:8798`), `web` (Caddy,
  `127.0.0.1:8799` → контейнер `:8080`), `cloudflared` (образ запінено на точну версію, портів не публікує).
- Одноразові сервіси, з `up` не стартують: `sources` (профіль `sources`, див. [sources.md](sources.md)), `triage` (профіль
  `triage`: `python -m bootstrap.auto_triage` — тріаж вакансій за ключовими словами, профілем і підтвердженими фактами
  без LLM і без ключів; `--report` лише читає: порівняння з повними аналізами й розподіл вердиктів; рядки `agent` не
  перезаписує) та `mailsync` (профіль `mail`; Gmail-доступ на читання лише з `/etc/joboffer/gmail.env`, поза репо,
  див. [mail.md](mail.md)) та `embeddings` (профіль `embeddings`: `python -m bootstrap.embed_facts` — вектори підтверджених
  фактів, див. нижче). Усі, крім `sources`, `triage`, `embeddings` і `mailsync`, мають `restart: unless-stopped`.
- PDF документів: тека хоста `/srv/joboffer/documents` (uid 10001, права 0700; інший шлях — `JOBOFFER_DOCUMENTS_HOST_DIR`)
  монтується в `/data/documents`: агент пише, app читає.
- Фіксовано в compose: `JOBOFFER_ENVIRONMENT=prod`, `COOKIE_SECURE=true`, `TRUSTED_PROXIES=1`,
  `CLIENT_IP_HEADER=cf-connecting-ip` (для `app` і `agent`), `SIGNUP_MODE=invite` (для `app`); публічну адресу,
  дозволені Host-и й скриньку застосунку задає оператор в env-файлі.

## Вектори фактів (ембединги)

`python -m bootstrap.embed_facts` (сервіс `embeddings`) рахує вектор кожного підтвердженого факту всіх користувачів
локальною моделлю `paraphrase-multilingual-MiniLM-L12-v2` (fastembed, ONNX, 384 виміри). Модель лежить в образі
(`/opt/models`, ~220 МБ, її качає лише збірка образу), під час роботи мережа не потрібна, тексти фактів нікуди не йдуть.

- Рахує лише нові й змінені факти (вектор прив'язаний до моделі й відбитка тексту), прибирає вектори видалених і
  непідтверджених; повторний прогін без змін нічого не рахує. Інша модель (`MODEL_NAME` у
  `app/infrastructure/embeddings/fastembed.py`) — усі вектори рахуються заново.
- Друкує модель, лічильники, час і пік пам'яті — без текстів. Код виходу 1 — збій моделі: факти не зачеплено, вже
  збережені вектори лишаються, наступний прогін дорахує решту. Збереження фактів від команди не залежить.
- Запускати вручну після змін у фактах (пошуку й індексу ще нема, вектори лише готуються).
- Контейнеру з лімітом процесів (`pids_limit`, у rootless Podman він малий) потрібні потоки ONNX: «can't start new thread» —
  підніми ліміт.

## Образ Postgres (pgvector)

Образ бази — `pgvector/pgvector:0.8.7-pg18-trixie` (Postgres 18.7 на Debian trixie з розширенням `vector`); той самий
тег у `infra/compose.yaml`, `infra/compose.prod.yaml` і `app/tests/support/postgres.py` (збіг перевіряє `scripts/ci.sh`).
Том `joboffer-pgdata` лишається той самий: мажорна версія (18) і glibc (2.41) не змінюються, тож `pg_upgrade`,
перебудова індексів і `ALTER DATABASE … REFRESH COLLATION VERSION` не потрібні. Розширення вмикає міграція, самого
образу для цього замало.

Перехід (`P` — скорочення; `/srv/joboffer/backups` будь-яка тека поза томом):

```bash
P="docker compose -f infra/compose.prod.yaml --env-file /etc/joboffer/env"
# 1. Бекап до зміни: дамп і копія тегу образу, що працює зараз
mkdir -p /srv/joboffer/backups
$P exec -T postgres pg_dump -U joboffer -Fc joboffer > /srv/joboffer/backups/joboffer-$(date +%F).dump
$P images postgres   # запиши поточний тег: це тег відкату
# 2. Перехід: git pull, потім перестворити лише базу
git pull && $P up -d postgres
# 3. Перевірка: версія ≥ 18.6, у логу нема WARNING про collation
$P exec postgres psql -U joboffer -d joboffer -tc "select version()"
$P logs postgres | grep -iE 'warning|collat' || echo "чисто"
$P up -d --build
```

Відкат: поверни старий тег образу в `infra/compose.prod.yaml` (`postgres:18.6-trixie`), `$P up -d postgres`. Дані в томі
сумісні в обидва боки (той самий мажор 18). Якщо том пошкоджено — зупини сервіси, `docker volume rm joboffer-pgdata`,
підніми `postgres` і відновлення: `$P exec -T postgres pg_restore -U joboffer -d joboffer --clean --if-exists < /srv/joboffer/backups/joboffer-<дата>.dump`.

## Змінні оточення

Лише імена; значення вписує оператор у `/etc/joboffer/env` (або `/etc/joboffer/gmail.env` для `mailsync`).

| Змінна | Де | Примітка |
|---|---|---|
| `JOBOFFER_POSTGRES_PASSWORD` | postgres, усі сервіси | обовʼязкова |
| `JOBOFFER_WEB_PUBLIC_URL` | app, agent | обовʼязкова; origin вебу, https |
| `JOBOFFER_AGENT_ALLOWED_HOSTS` | app, agent | обовʼязкова; JSON-список дозволених `Host` |
| `JOBOFFER_MAIL_ADDRESS` | app, agent, mailsync | обовʼязкова; скринька застосунку |
| `TUNNEL_TOKEN` | cloudflared | обовʼязкова; токен remotely-managed тунелю |
| `JOBOFFER_GOOGLE_CLIENT_ID`, `JOBOFFER_GOOGLE_CLIENT_SECRET`, `JOBOFFER_GOOGLE_REDIRECT_URI`, `JOBOFFER_AUTH_STATE_SECRET` | app, agent | вхід через Google; усі чотири або жодної, див. [auth.md](auth.md) |
| `JOBOFFER_GOOGLE_GATE_REDIRECT_URI` | agent | адреса повернення логін-гейта MCP |
| `JOBOFFER_ALTCHA_HMAC_KEY`, `JOBOFFER_ALTCHA_MAXNUMBER` | app | Altcha; без ключа реєстрація закрита |
| `JOBOFFER_GMAIL_CLIENT_ID`, `JOBOFFER_GMAIL_CLIENT_SECRET`, `JOBOFFER_GMAIL_SEND_REFRESH_TOKEN` | app | відправка листів (scope `gmail.send`); без токена реєстрація закрита |
| `JOBOFFER_MAIL_SEND_DAILY_LIMIT` | app | типово 50 листів за 24 год |
| `JOBOFFER_AUTOMATION_TOKEN` | app | необовʼязкова; сервісний токен n8n, ≥ 32 символи, див. [automation.md](automation.md); без неї `/api/automation/*` відповідає 503 |
| `JOBOFFER_TELEGRAM_BOT_USERNAME` | app | необовʼязкова; імʼя бота Telegram без `@` (не секрет), див. [automation.md](automation.md); без неї код привʼязки не видається, у профілі «Бот ще не налаштований» |
| `JOBOFFER_GMAIL_CLIENT_ID`, `JOBOFFER_GMAIL_CLIENT_SECRET`, `JOBOFFER_GMAIL_REFRESH_TOKEN` | mailsync | лише з `gmail.env` (scope `gmail.readonly`) |
| `JOBOFFER_VERSION` | build-arg усіх сервісів з `app.Dockerfile` | необовʼязкова; версія збірки (`git describe --tags`), типово `unknown`; задається в команді деплою, не в `/etc/joboffer/env` |
| `JOBOFFER_DOCUMENTS_HOST_DIR` | app, agent | тека PDF на хості (типово `/srv/joboffer/documents`) |
| `JOBOFFER_GMAIL_ENV_FILE` | mailsync | шлях до файлу з кредами читання (типово `/etc/joboffer/gmail.env`) |

`JOBOFFER_AGENT_REDIRECT_ALLOWLIST` і `JOBOFFER_SESSION_*` у прод-compose не прокидаються: діють типові значення з
[auth.md](auth.md).

## Edge (Caddy)

`infra/web/Caddyfile`: `/api/*` → `app:8797` (префікс `/api` зрізається, як у Vite), `/mcp*` і
`/.well-known/oauth-*` → `agent:8798` без зміни шляху, решта `/.well-known/*` → 404, усе інше — SPA. Upstream-и
перевизначають `APP_UPSTREAM` і `AGENT_UPSTREAM`. HSTS, CSP, `nosniff` і Referrer-Policy стоять на всіх відповідях;
CSP, `nosniff` і Referrer-Policy, які агент задав сам (HTML логіна MCP), Caddy не перекриває. `Host` і
`CF-Connecting-IP` проходять до застосунку: IP клієнта для ліміту спроб береться з нього.

## Cloudflare Tunnel

Тунель remotely-managed (токен — `TUNNEL_TOKEN`), ingress у дашборді Cloudflare → `http://web:8080`. Обидві адреси
повернення Google (веб і гейт MCP) мають бути вписані в клієнт Google Cloud Console:
`https://<хост>/api/auth/google/callback` і `https://<хост>/mcp/auth/google/callback`.
