#!/usr/bin/env bash
# CI-прогін. Той самий скрипт запускається локально і в GitHub Actions.
#   scripts/ci.sh            → усе по черзі (app, web, infra, e2e)
#   scripts/ci.sh app|web|infra|e2e|automation → одна частина; у GitHub Actions app, web, infra і e2e йдуть окремими паралельними job,
#   automation — другим кроком job e2e
# Секретів не потребує; потрібні uv (для app), Docker (для web, infra та e2e) і Node ≥ 22 (для e2e).
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"

step() { printf '\n\033[1m▶ %s\033[0m\n' "$*"; }

app() {
cd "$repo/app"

step "app: залежності (строго за uv.lock)"
uv sync --locked

step "app: ruff lint + format"
uv run ruff check .
uv run ruff format --check .

step "app: mypy --strict"
uv run mypy

step "app: межі шарів (import-linter)"
uv run lint-imports

step "app: усі тести + покриття (рядки+гілки, поріг 80%)"
# Паралельно (xdist): кожен воркер піднімає власний Postgres (див. tests/integration/conftest.py).
# pytest-cov збирає покриття з воркерів; звіт і поріг — з [tool.coverage] у pyproject.toml.
uv run coverage erase
uv run pytest -q -n auto --maxprocesses 4 --dist loadscope --cov --cov-report=
uv run coverage report

}

web() {
cd "$repo"

step "web: залежності (строго за package-lock.json)"
scripts/web.sh ci --no-audit --no-fund

step "web: lint + межі шарів"
scripts/web.sh run lint

step "web: typecheck + build"
scripts/web.sh run build

step "web: воркер ALTCHA — окремий файл свого origin (CSP не дозволяє data:-воркери)"
compgen -G "web/dist/assets/worker-*.js" >/dev/null || { echo "у web/dist/assets нема worker-*.js" >&2; exit 1; }
if grep -lq "data:text/javascript" web/dist/assets/*.js; then
  echo "у бандлі є data:text/javascript — воркер вбудовано замість окремого файлу" >&2
  exit 1
fi

step "web: тести (Vitest) + покриття профілю, вакансій, подач, тріажу, аналізу, пошти, відповідей, джерел і реєстрації (поріг 90 %)"
# Без --maxWorkers Vitest бере ядра мінус одне: на 2-vCPU раннері це один воркер і вільне ядро.
scripts/web.sh run test -- --coverage --maxWorkers=100%

}

infra() {
cd "$repo"

step "infra: секрети в історії Git і робочому дереві"
scripts/check-secrets.sh

step "infra: секретні змінні в документації й шаблонах"
python3 scripts/tests/test_env_examples.py
python3 scripts/check-env-examples.py

step "infra: compose-конфіг валідний"
# Placeholder лише для інтерполяції: справжній пароль — в infra/.env, у CI він не потрібен.
JOBOFFER_POSTGRES_PASSWORD=ci-config-check docker compose -f infra/compose.yaml config -q

step "infra: без JOBOFFER_POSTGRES_PASSWORD compose-конфіг падає з підказкою"
# --env-file /dev/null: результат не залежить від локального infra/.env.
if out="$(env -u JOBOFFER_POSTGRES_PASSWORD docker compose --env-file /dev/null -f infra/compose.yaml config -q 2>&1)"; then
  echo "compose config пройшов без JOBOFFER_POSTGRES_PASSWORD" >&2
  exit 1
fi
grep -qF "задай JOBOFFER_POSTGRES_PASSWORD в infra/.env" <<<"$out" || {
  echo "у помилці compose нема підказки про JOBOFFER_POSTGRES_PASSWORD:" >&2
  echo "$out" >&2
  exit 1
}

step "infra: порти dev-compose: без змінних як було, зі змінними JO_*_PORT змінюється лише хостовий порт, адреса 127.0.0.1"
# --env-file /dev/null: результат не залежить від локального infra/.env. Очікування: сервіс=хостовий:контейнерний порт.
check_ports() {
  docker compose --env-file /dev/null -f infra/compose.yaml config --format json | python3 -c '
import json, sys
svc = json.load(sys.stdin)["services"]
for arg in sys.argv[1:]:
    name, ports = arg.split("=")
    host, container = ports.split(":")
    (port,) = svc[name]["ports"]
    assert port["host_ip"] == "127.0.0.1", (name, port)
    assert (port["published"], str(port["target"])) == (host, container), (name, port)
' "$@"
}
export JOBOFFER_POSTGRES_PASSWORD=ci-config-check
(
  check_ports postgres=5432:5432 app=8797:8797 agent=8798:8798 web=5174:5174
  export JOBOFFER_POSTGRES_PORT=15432 JOBOFFER_APP_PORT=18797 JOBOFFER_AGENT_PORT=18798 JOBOFFER_WEB_PORT=15174
  check_ports postgres=15432:5432 app=18797:8797 agent=18798:8798 web=15174:5174
  # Між собою сервіси ходять мережею compose (імʼя сервісу + порт контейнера), не через хост.
  docker compose --env-file /dev/null -f infra/compose.yaml config --format json | python3 -c '
import json, sys
svc = json.load(sys.stdin)["services"]
assert svc["web"]["environment"]["API_PROXY_TARGET"] == "http://app:8797", svc["web"]["environment"]
assert svc["web"]["environment"]["AGENT_PROXY_TARGET"] == "http://agent:8798", svc["web"]["environment"]
for name in ("app", "agent"):
    assert "@postgres:5432/" in svc[name]["environment"]["JOBOFFER_DATABASE_URL"], name
'
)
unset JOBOFFER_POSTGRES_PASSWORD

step "infra: образ Postgres (pgvector на trixie) однаковий у dev, проді й тестах"
pg_images=$(
  {
    grep -hE '^    image: (postgres|pgvector/pgvector):' infra/compose.yaml infra/compose.prod.yaml | sed -E 's/^    image: //'
    sed -nE 's/^POSTGRES_IMAGE = "([^"]+)".*/\1/p' app/tests/support/postgres.py
  } | sort | uniq -c
)
[[ "$(wc -l <<<"$pg_images")" == 1 && "$(awk '{print $1}' <<<"$pg_images")" == 3 ]] ||
  { echo "образ Postgres має бути один у compose.yaml, compose.prod.yaml і app/tests/support/postgres.py:" >&2; echo "$pg_images" >&2; exit 1; }
[[ "$pg_images" =~ pgvector/pgvector:[0-9]+\.[0-9]+\.[0-9]+-pg18-trixie$ ]] ||
  { echo "образ Postgres не pgvector/pgvector:X.Y.Z-pg18-trixie: $pg_images" >&2; exit 1; }

step "infra: JOBOFFER_WEB_PUBLIC_URL агента: типово :5174, зі змінною JOBOFFER_WEB_PORT іде за портом веба"
web_public_url() {
  JOBOFFER_POSTGRES_PASSWORD=ci-config-check docker compose --env-file /dev/null -f infra/compose.yaml config --format json |
    python3 -c 'import json, sys; print(json.load(sys.stdin)["services"]["agent"]["environment"]["JOBOFFER_WEB_PUBLIC_URL"])'
}
[[ "$(web_public_url)" == "http://localhost:5174" ]] || { echo "типовий JOBOFFER_WEB_PUBLIC_URL агента не http://localhost:5174" >&2; exit 1; }
[[ "$(JOBOFFER_WEB_PORT=15174 web_public_url)" == "http://localhost:15174" ]] || { echo "JOBOFFER_WEB_PUBLIC_URL агента не йде за JOBOFFER_WEB_PORT" >&2; exit 1; }

step "infra: прод-compose валідний із шаблоном змінних і падає без кожної обовʼязкової змінної"
docker compose -f infra/compose.prod.yaml --env-file infra/.env.prod.example config -q
# Решта обовʼязкових змінних задана (dummy-значення), тож у помилці лишається підказка лише про $missing; compose
# називає одну відсутню змінну за запуск, і якщо якась не задана, то яку саме — недетерміновано. --env-file /dev/null:
# результат не залежить від локальних файлів.
required=(JOBOFFER_POSTGRES_PASSWORD JOBOFFER_WEB_PUBLIC_URL JOBOFFER_AGENT_ALLOWED_HOSTS JOBOFFER_MAIL_ADDRESS TUNNEL_TOKEN)
# Кожна обовʼязкова (`:?`) змінна компоузу має бути в required, інакше compose може назвати в помилці іншу.
for var in $(grep -oE '\$\{[A-Z_]+:\?' infra/compose.prod.yaml | tr -d '${:?' | sort -u); do
  [[ " ${required[*]} " == *" $var "* ]] || {
    echo "обовʼязкова змінна $var з compose.prod.yaml не перевіряється: додай її в required" >&2
    exit 1
  }
done
for missing in "${required[@]}"; do
  if out="$(
    export JOBOFFER_POSTGRES_PASSWORD=ci-config-check JOBOFFER_WEB_PUBLIC_URL=https://jobs.example.com \
      JOBOFFER_AGENT_ALLOWED_HOSTS='["jobs.example.com"]' JOBOFFER_MAIL_ADDRESS=mailroom@example.com TUNNEL_TOKEN=ci-config-check-token
    unset "$missing"
    docker compose --env-file /dev/null -f infra/compose.prod.yaml config -q 2>&1
  )"; then
    echo "прод-compose config пройшов без $missing" >&2
    exit 1
  fi
  grep -qF "задай $missing в /etc/joboffer/env" <<<"$out" || {
    echo "у помилці прод-compose нема підказки про $missing:" >&2
    echo "$out" >&2
    exit 1
  }
done

step "infra: прод-compose дотримується контракту (імʼя проєкту, порти лише на 127.0.0.1, том БД, cloudflared запінений)"
docker compose --profile sources -f infra/compose.prod.yaml --env-file infra/.env.prod.example config --format json | python3 -c '
import json, re, sys
cfg = json.load(sys.stdin)
svc = cfg["services"]
assert cfg["name"] == "joboffer", cfg["name"]
assert set(svc) == {"postgres", "app", "agent", "web", "cloudflared", "sources"}, set(svc)
published = {n: [(p["host_ip"], p["published"], p["target"]) for p in s.get("ports", [])] for n, s in svc.items()}
assert published == {
    "postgres": [], "app": [("127.0.0.1", "8797", 8797)], "agent": [("127.0.0.1", "8798", 8798)],
    "web": [("127.0.0.1", "8799", 8080)], "cloudflared": [], "sources": [],
}, published
assert svc["sources"]["profiles"] == ["sources"]
assert cfg["volumes"]["postgres-data"]["name"] == "joboffer-pgdata"
assert re.fullmatch(r"cloudflare/cloudflared:\d{4}\.\d+\.\d+", svc["cloudflared"]["image"]), svc["cloudflared"]["image"]
assert svc["cloudflared"]["command"] == ["tunnel", "--no-autoupdate", "run"]
for name in ("postgres", "app", "agent", "web", "cloudflared"):
    assert svc[name]["restart"] == "unless-stopped", name
env = svc["app"]["environment"]
assert (env["JOBOFFER_ENVIRONMENT"], env["JOBOFFER_COOKIE_SECURE"], env["JOBOFFER_SIGNUP_MODE"]) == ("prod", "true", "invite")
assert (env["JOBOFFER_CLIENT_IP_HEADER"], env["JOBOFFER_TRUSTED_PROXIES"]) == ("cf-connecting-ip", "1")
'

step "infra: прод-compose передає JOBOFFER_VERSION у build-arg VERSION усім сервісам з app.Dockerfile (без неї — unknown)"
app_build_versions() {
  docker compose --profile sources --profile mail --profile triage -f infra/compose.prod.yaml --env-file infra/.env.prod.example config --format json | python3 -c '
import json, sys
svc = json.load(sys.stdin)["services"]
versions = {n: s["build"]["args"]["VERSION"] for n, s in svc.items() if s.get("build", {}).get("dockerfile") == "infra/docker/app.Dockerfile"}
assert set(versions) == {"app", "agent", "sources", "triage", "mailsync"}, sorted(versions)
print(*sorted(set(versions.values())))'
}
[[ "$(env -u JOBOFFER_VERSION bash -c "$(declare -f app_build_versions); app_build_versions")" == "unknown" ]] || { echo "без JOBOFFER_VERSION build-arg VERSION не unknown" >&2; exit 1; }
[[ "$(JOBOFFER_VERSION=v9.9.9 app_build_versions)" == "v9.9.9" ]] || { echo "JOBOFFER_VERSION не потрапляє в build-arg VERSION" >&2; exit 1; }

step "infra: mailsync — одноразовий сервіс синку пошти (профіль mail, лише gmail.env, без токена gmail.send)"
# gmail.env у CI нема; compose різних версій по-різному віддає env_file у config (v2.38 на раннері прибирає його
# навіть з --no-env-resolution), тому підставляємо існуючий тимчасовий файл із маркерною змінною і дивимось,
# що вона потрапила в environment лише mailsync. Типовий шлях і required: false — прямо в compose.prod.yaml.
docker compose version
gmail_env="$(mktemp)"
trap 'rm -f "$gmail_env"' EXIT
echo "JOBOFFER_GMAIL_CI_MARKER=1" >"$gmail_env"
grep -qzF 'path: ${JOBOFFER_GMAIL_ENV_FILE:-/etc/joboffer/gmail.env}
        required: false' infra/compose.prod.yaml || { echo "у compose.prod.yaml нема env_file /etc/joboffer/gmail.env з required: false" >&2; exit 1; }
default_set="$(docker compose -f infra/compose.prod.yaml --env-file infra/.env.prod.example config --services)"
grep -qx "mailsync" <<<"$default_set" && { echo "mailsync потрапляє в набір сервісів за замовчуванням (без --profile mail)" >&2; exit 1; }
JOBOFFER_GMAIL_ENV_FILE="$gmail_env" docker compose --profile mail -f infra/compose.prod.yaml --env-file infra/.env.prod.example config --format json | python3 -c '
import json, sys
svc = json.load(sys.stdin)["services"]
m = svc["mailsync"]
assert m["profiles"] == ["mail"], m.get("profiles")
assert not m.get("ports"), m.get("ports")
assert m["command"] == ["python", "-m", "bootstrap.sync_mail"], m["command"]
assert m["restart"] == "no", m["restart"]
assert m["image"] == "joboffer-app:prod", m["image"]
assert [n for n, s in svc.items() if "JOBOFFER_GMAIL_CI_MARKER" in s.get("environment", {})] == ["mailsync"], "gmail.env лише в mailsync"
env = m["environment"]
assert set(env) == {"JOBOFFER_ENVIRONMENT", "JOBOFFER_DATABASE_URL", "JOBOFFER_MAIL_ADDRESS", "JOBOFFER_GMAIL_CI_MARKER"}, sorted(env)
assert env["JOBOFFER_MAIL_ADDRESS"] == "mailroom@example.com", env["JOBOFFER_MAIL_ADDRESS"]
assert m["depends_on"]["app"]["condition"] == "service_healthy", m["depends_on"]
'

step "infra: triage — одноразовий сервіс тріажу за правилами (профіль triage, без секретів і портів)"
default_set="$(docker compose -f infra/compose.prod.yaml --env-file infra/.env.prod.example config --services)"
grep -qx "triage" <<<"$default_set" && { echo "triage потрапляє в набір сервісів за замовчуванням (без --profile triage)" >&2; exit 1; }
docker compose --profile triage -f infra/compose.prod.yaml --env-file infra/.env.prod.example config --format json | python3 -c '
import json, sys
t = json.load(sys.stdin)["services"]["triage"]
assert t["profiles"] == ["triage"], t.get("profiles")
assert not t.get("ports"), t.get("ports")
assert t["command"] == ["python", "-m", "bootstrap.auto_triage"], t["command"]
assert t["restart"] == "no", t["restart"]
assert t["image"] == "joboffer-app:prod", t["image"]
assert set(t["environment"]) == {"JOBOFFER_ENVIRONMENT", "JOBOFFER_DATABASE_URL"}, sorted(t["environment"])
assert t["depends_on"]["app"]["condition"] == "service_healthy", t["depends_on"]
'

step "infra: n8n — профіль automation, закріплений образ, без доступу до бази, порт лише на 127.0.0.1"
default_set="$(JOBOFFER_POSTGRES_PASSWORD=ci-config-check docker compose --env-file /dev/null -f infra/compose.yaml config --services)"
grep -qx "n8n" <<<"$default_set" && { echo "n8n потрапляє в набір сервісів за замовчуванням (без --profile automation)" >&2; exit 1; }
JOBOFFER_POSTGRES_PASSWORD=ci-config-check docker compose --env-file /dev/null --profile automation -f infra/compose.yaml config --format json | python3 -c '
import json, re, sys
svc = json.load(sys.stdin)["services"]
n = svc["n8n"]
assert n["profiles"] == ["automation"], n.get("profiles")
assert re.fullmatch(r"n8nio/n8n:\d+\.\d+\.\d+", n["image"]), n["image"]
(port,) = n["ports"]
assert (port["host_ip"], port["published"], port["target"]) == ("127.0.0.1", "5678", 5678), port
env = n["environment"]
# n8n лише оркестратор: до бази ходить тільки app, а токени живуть у credentials n8n, не в оточенні сервера.
assert not [k for k in env if k.startswith(("JOBOFFER_DATABASE", "DB_", "POSTGRES", "JOBOFFER_AUTOMATION_TOKEN", "JOBOFFER_TELEGRAM_BOT_TOKEN"))], sorted(env)
assert "postgres" not in n.get("depends_on", {}), n["depends_on"]
assert env["JOBOFFER_API_URL"] == "http://app:8797", env["JOBOFFER_API_URL"]
assert env["GENERIC_TIMEZONE"] == "Europe/Madrid", env["GENERIC_TIMEZONE"]
# Імпорт воркфлоу: той самий образ, теж без бази; токени бачить лише він, і n8n стартує після його успішного завершення.
imp = svc["n8n-import"]
assert imp["profiles"] == ["automation"] and imp["image"] == n["image"], (imp.get("profiles"), imp["image"])
assert not [k for k in imp["environment"] if k.startswith(("JOBOFFER_DATABASE", "DB_", "POSTGRES"))], sorted(imp["environment"])
assert "postgres" not in imp.get("depends_on", {}), imp["depends_on"]
assert n["depends_on"]["n8n-import"]["condition"] == "service_completed_successfully", n["depends_on"]
'

step "infra: у automation/n8n/ нема токенів і паролів (воркфлоу беруть їх лише з credentials n8n і оточення)"
# Патерни: токен бота Telegram, літеральний Bearer, значення полів token/secret/password/apikey (вирази `=…` і `{{…}}` дозволені).
n8n_secret_patterns=(
  '[0-9]{6,}:[A-Za-z0-9_-]{30,}'
  'Bearer[[:space:]]+[A-Za-z0-9._~+/=-]{16,}'
  '"[A-Za-z_]*(token|secret|password|apikey|api_key)"[[:space:]]*:[[:space:]]*"[^"={ ][^"]{11,}"'
)
# Самоперевірка: кожен патерн справді ловить зразок, інакше перевірка нижче була б порожньою.
n8n_secret_samples=(
  '"url": "https://api.telegram.org/bot123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw/sendMessage"'
  '"Authorization": "Bearer abcdefghijklmnopqrstuvwxyz012345"'
  '"accessToken": "abcdefghijklmnopqrstuvwxyz012345"'
)
for i in "${!n8n_secret_patterns[@]}"; do
  grep -Eiq -- "${n8n_secret_patterns[$i]}" <<<"${n8n_secret_samples[$i]}" || { echo "патерн токенів №$i не ловить зразок: перевірка зламана" >&2; exit 1; }
done
for pattern in "${n8n_secret_patterns[@]}"; do
  if grep -rEin -- "$pattern" automation/n8n; then
    echo "в automation/n8n/ знайдено схоже на токен чи пароль (рядки вище): токени лише в credentials n8n й оточенні" >&2
    exit 1
  fi
done

step "infra: Caddyfile веба валідний"
docker run --rm -v "$repo/infra/web/Caddyfile:/etc/caddy/Caddyfile:ro" caddy:2.11.7-alpine \
  caddy validate --config /etc/caddy/Caddyfile

step "infra: образи app і web збираються"
# Вміст образів (статика бренду, PDF, промпти) перевіряє job e2e: справжній стек у браузері.
docker build -q -f infra/docker/app.Dockerfile -t joboffer-app:ci .
docker build -q -f infra/docker/web.Dockerfile -t joboffer-web:ci .
}

e2e() {
cd "$repo"

step "e2e: залежності (строго за e2e/package-lock.json) і Chromium"
# CI=true ставить GitHub Actions: там є sudo, тож додаємо системні бібліотеки Chromium. Без CI (локально, homeserver) — лише браузер, без root.
(cd e2e && npm ci --no-audit --no-fund && npx playwright install ${CI:+--with-deps} chromium && npm run typecheck)

step "e2e: стек compose (postgres, app, agent, web) — міграції застосовує контейнер app"
# Лише тестові значення, не секрет. Стек на власному імені проєкту й порту: назовні лише web на 127.0.0.1.
export JOBOFFER_POSTGRES_PASSWORD="e2e-test-only"
export JOBOFFER_WEB_PORT="${JOBOFFER_WEB_PORT:-18174}"
# --env-file /dev/null: результат не залежить від локального infra/.env.
e2e_compose=(docker compose --env-file /dev/null -p joboffer-e2e -f infra/compose.yaml -f infra/compose.e2e.yaml)
trap 'status=$?; [ "$status" -eq 0 ] || "${e2e_compose[@]}" logs --tail=60 >&2; "${e2e_compose[@]}" down -v >/dev/null 2>&1; exit "$status"' EXIT
"${e2e_compose[@]}" build
"${e2e_compose[@]}" up -d --wait

step "e2e: сценарії користувача в Chromium (Playwright)"
(cd e2e && npx playwright test)
}

automation() {
cd "$repo"

step "automation: залежності e2e і типи"
(cd e2e && npm ci --no-audit --no-fund && npm run typecheck)

step "automation: стек compose (postgres, app, n8n з імпортом воркфлоу, фейковий Telegram)"
# Лише тестові значення, не секрет. Власне імʼя проєкту й порти: назовні лише n8n і фейковий Telegram на 127.0.0.1.
export JOBOFFER_POSTGRES_PASSWORD="e2e-test-only"
export JOBOFFER_AUTOMATION_TOKEN="e2e-automation-token-test-only-0123456789"
export JOBOFFER_TELEGRAM_BOT_TOKEN="123456:e2e-test-only-bot-token"
export JOBOFFER_TELEGRAM_API_BASE_URL="http://fake-telegram:8081"
export JOBOFFER_ADMIN_CHAT_ID="424242"
export JOBOFFER_N8N_PORT="${JOBOFFER_N8N_PORT:-18678}"
export JOBOFFER_FAKE_TELEGRAM_PORT="${JOBOFFER_FAKE_TELEGRAM_PORT:-18679}"
# --env-file /dev/null: результат не залежить від локального infra/.env.
auto_compose=(docker compose --env-file /dev/null -p joboffer-automation --profile automation -f infra/compose.yaml -f infra/compose.automation-test.yaml)
trap 'status=$?; [ "$status" -eq 0 ] || "${auto_compose[@]}" logs --tail=80 >&2; "${auto_compose[@]}" down -v >/dev/null 2>&1; exit "$status"' EXIT
"${auto_compose[@]}" build app
"${auto_compose[@]}" up -d --wait postgres app n8n fake-telegram

step "automation: сценарії n8n (привʼязка чату, дайджест, кнопки, збій) проти фейкового Telegram"
(cd e2e && npm run test:automation)
}

case "${1:-all}" in
  app) app ;;
  web) web ;;
  infra) infra ;;
  e2e) e2e ;;
  automation) automation ;;
  all) app; web; infra; e2e; automation ;;
  *) echo "використання: scripts/ci.sh [app|web|infra|e2e|automation]" >&2; exit 2 ;;
esac

printf '\n\033[1;32m✔ CI пройдено (%s)\033[0m\n' "${1:-all}"
