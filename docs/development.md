# Розробка

## Команди

Потрібні [uv](https://docs.astral.sh/uv/) (Python 3.14 він поставить сам) і Docker.

```bash
cd app
uv sync --locked
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run lint-imports
uv run uvicorn --factory bootstrap.api:create_app --port 8797
```

З кореня репо:

```bash
scripts/check.sh       # швидка перевірка змін відносно origin/main (≤ ~2 хв): lint, типи, лише змінені тести
scripts/ci.sh          # увесь CI однією командою; `ci.sh app|web|infra` — одна частина (так її запускає GitHub Actions, три job паралельно)
docker compose -f infra/compose.yaml up -d --build
```

Повний прогін (`scripts/ci.sh`) призначений для GitHub Actions; локально достатньо `scripts/check.sh` і тестів, яких
торкається зміна.

Dev-стек `infra/compose.yaml` (проєкт `joboffer-dev`, усі порти лише на `127.0.0.1`): `postgres`, `app` (`:8797`),
`agent` (`:8798`), `web` (Vite, `:5174`) і одноразові `sources` та `mailsync` (див. [sources.md](sources.md), [mail.md](mail.md)).
Пароль БД — у `infra/.env` (шаблон `infra/.env.example`), файл не комітиться.

### Другий стек на інших портах
Хостові порти dev-стека задають змінні (у дужках типове значення): `JOBOFFER_POSTGRES_PORT` (5432), `JOBOFFER_APP_PORT` (8797),
`JOBOFFER_AGENT_PORT` (8798), `JOBOFFER_WEB_PORT` (5174). Змінюється лише порт на хості; адреса прив'язки завжди `127.0.0.1`, порти
в контейнерах і звернення сервісів одне до одного (`web` → `app:8797`, `agent:8798`) не змінюються. Другому стеку
потрібне власне імʼя проєкту, щоб не збігалися контейнери й томи:

```bash
JOBOFFER_POSTGRES_PORT=18432 JOBOFFER_APP_PORT=18797 JOBOFFER_AGENT_PORT=18798 JOBOFFER_WEB_PORT=18174 \
  docker compose -p joboffer-e2e -f infra/compose.yaml up -d --build
```

На homeserver агентові дозволені лише хостові порти 18000–18999; вільні дивись `ss -ltn`.

Postgres для integration-тестів і сценаріїв Gherkin (`app/tests/support/postgres.py`) публікується на `127.0.0.1:18440+N`, де `N` — номер
воркера xdist (`gw0` → 18440, без xdist → 18440). Блок joboffer — 18440–18459, тож воркерів не більше 20; більше — помилка
з назвою блоку. Не займай ці порти в dev-стеку (він використовує 18432, 18797, 18798, 18174).
Дані тестової бази лежать у tmpfs, `fsync` вимкнено: база одноразова, а сценарії фіксують транзакції тисячі разів.

Перед `up` створи `infra/.env`: `cp infra/.env.example infra/.env` і впиши тестовий (не справжній) `JOBOFFER_POSTGRES_PASSWORD`.
Без нього compose зупиняється з `задай JOBOFFER_POSTGRES_PASSWORD`. Змінні Google необовʼязкові. Після тестів прибери стек
разом з томами: `docker compose -p joboffer-e2e -f infra/compose.yaml down -v`.

`JOBOFFER_WEB_PUBLIC_URL` агента в dev-compose дорівнює `http://localhost:<JOBOFFER_WEB_PORT>`, тож `pdf_url` у відповідях MCP
веде на порт веба цього стека. Адреси повернення Google (`infra/.env`) задай з тим самим портом.

## Web-клієнт

`web/` — React SPA зі своєю гексагональною розкладкою (`src/{domain,application,ports,infrastructure,ui,bootstrap}`);
межі стереже ESLint (`eslint-plugin-boundaries`): React і TanStack — лише в `ui`/`bootstrap`, `fetch` — лише в
`infrastructure`. npm запускається в Docker (`node:24.21.0-alpine`) через `scripts/web.sh`:

```bash
scripts/web.sh ci              # залежності строго за web/package-lock.json
scripts/web.sh run lint        # ESLint + межі шарів
scripts/web.sh run build       # tsc --noEmit + vite build (web/dist, base /)
scripts/web.sh run test        # Vitest
scripts/web.sh run dev         # http://localhost:5174/
```

Нова залежність: `scripts/web.sh install --save-exact <пакет>@<версія>` (версія ≥14 днів від релізу).

UI — Tailwind CSS 4 і компоненти в стилі shadcn/ui (Radix, class-variance-authority) з темою Pine:
токени лежать лише в `web/src/ui/theme.css`, їх звіряє `theme.test.ts` з дизайн-системою; Inter — локальні WOFF2
(`@fontsource-variable/inter`). Нові кольори, радіуси й відступи спершу додаються до дизайн-системи.
Бренд — `web/public/brand/`, еталон лого — [design/](design/) (референс, не в збірці).

## База даних

PostgreSQL через async SQLAlchemy + psycopg 3. Адреса — `JOBOFFER_DATABASE_URL`
(`postgresql+psycopg://user:password@host:5432/db`); у compose її збирає `infra/.env` (шаблон `.env.example`).

- ORM-таблиці — у `app/infrastructure/db/<контекст>/tables.py`, від `infrastructure.db.base.Base`.
- Транзакція use case — порт `application/ports/unit_of_work.py`, реалізація `SqlAlchemyUnitOfWork`.
- Міграції — `app/infrastructure/db/migrations/versions/`, нумерація послідовна (`0002_…`), тіло пишеться вручну;
  збіг зі схемою перевіряє `test_models_match_migrations`, одну голову — `test_single_head`.
- Застосувати: `cd app && JOBOFFER_DATABASE_URL=… uv run python -m bootstrap.migrate`
  (`alembic upgrade` навмисно не працює: оточення читає лише bootstrap). Контейнер робить це перед стартом.
- Integration-тести піднімають Postgres через testcontainers (потрібен Docker).
