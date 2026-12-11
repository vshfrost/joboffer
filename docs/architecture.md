# Архітектура

Гексагональна (ports & adapters), один модульний моноліт. Шари — пакети верхнього рівня в `app/`:

```
app/domain/          сутності, value objects, інваріанти, політики — лише stdlib, без IO
app/application/     use cases, DTO, порти, межа транзакції
app/infrastructure/  адаптери: HTTP, БД, зовнішні сервіси
app/bootstrap/       єдине місце, де все з'єднується (settings, wiring, точки входу)
```

- Залежності лише всередину: `bootstrap → infrastructure → application → domain`.
  Перевіряють import-linter (контракти в `app/pyproject.toml`: шари, заборона фреймворків і IO-клієнтів у core); окремих тестів архітектури нема.
- Оточення читається лише в `bootstrap/settings.py` (префікс `JOBOFFER_`); модульних синглтонів нема.
- Час і ID приходять у domain явними значеннями (порти), не з `now()` чи `uuid4()`.

## Тести

```
app/tests/
  unit/          domain без IO (детермінований час і ID, заборона мережі й файлів); поведінку use case-ів описують сценарії в acceptance/, не unit-тести
  acceptance/    BDD: features/*.feature (# language: uk) + кроки поруч; без мережі й файлів, база — справжній Postgres через фікстуру `uow_factory`
  composition/   публічний API Settings (prod-гард, сесії)
  contracts/     адаптери й текстові артефакти без БД: Gmail, PDF, джерела, промпти, шаблони, compose і Caddyfile
  integration/   справжні зовнішні сервіси: Postgres через testcontainers (репозиторії, міграції)
  transport/     HTTP і MCP лише як транспорт, на тому ж Postgres: таблиця «кожен маршрут вимагає сесію і CSRF», таблиця «помилка → статус і код»,
                 чужий об'єкт → 404, по одному щасливому запиту на маршрут і на MCP-інструмент, знімок схем тулів
  support/       фейки зовнішніх сервісів (скринька Gmail, відправник, PDF, мережа джерел), помічники сценаріїв, фікстури; `postgres.py` — Postgres на воркер xdist
```

Усі сценарії працюють на Postgres: вони беруть `UnitOfWorkFactory` з фікстури `uow_factory` (`tests/support/uow_fixtures.py`,
підключена в `acceptance/conftest.py` і `contracts/conftest.py`): перед тестом усі таблиці порожні (`DELETE FROM users` каскадом
і `TRUNCATE … CASCADE` для таблиць поза каскадом), заборона IO знята лише для з'єднання з цією базою. In-memory адаптерів сховищ
нема: дані сценарію лежать у базі, зовнішні сервіси замінюють фейки з `tests/support/`. Нова поведінка репозиторію чи API — рядок
сценарію, а не тест у `integration/` чи `transport/`. Користувач-власник даних створюється кроком через `create_user`
(`tests/support/users.py`).
Щоб побачити, що лежить у базі (кількість рядків, дайджести), крок бере фікстуру `db` (`tests/support/database.py`).
Номери, які рахує сама база (`identity`: листи, відповіді), глобальні; сценарій, що пише їх у тексті, перед стартом скидає лічильник
(`ALTER TABLE … ALTER COLUMN id RESTART`). Лок, який тримає «інший процес» (advisory lock синку), — окрема транзакція,
відкрита до кінця сценарію.

Кроки pytest-bdd синхронні; async use case викликається через фікстуру `portal`:
`portal.call(use_case, command)`.

Імпорт фреймворку чи інфраструктурної бібліотеки в core ловить `lint-imports` (контракт `core-no-frameworks`).

## Промпти й шаблони

Текст для моделі — файли `app/prompts/<область>/<імʼя>.md`, шаблони — `app/templates/<область>/<імʼя>.html`
(листи, область `mail`, — звичайний текст `.txt`). Шаблони — це HTML для PDF документів (`pdf/`) і сторінок логін-гейта
агента (`oauth/`); у тій самій теці лежать юридичні тексти `legal/*.md`, їх читає окремий адаптер.
У Python їх нема: доступ лише через
порти `Prompts` і `Templates` за типізованим ключем; усі файли читаються на старті, відсутній — помилка з назвою файлу.
У образі вони лежать у `/app/prompts` і `/app/templates` (`JOBOFFER_PROMPTS_DIR`, `JOBOFFER_TEMPLATES_DIR`).

Інструкції MCP-сервера (`prompts/mcp/instructions.md`) — не довші за 1500 символів: Claude Code передає моделі лише перші
~2 КБ. Там лише загальна схема процесів; правила кроку лежать в описі його тулу (`prompts/mcp/tools/<тул>.md`, до 2000
символів) або в сценарії `get_scenario`. Нове правило пиши в опис тулу, не в інструкції; обидва ліміти перевіряє
`tests/acceptance/features/prompts_analysis.feature`.

Аналіз, CV і лист зберігають `model` і `prompt_version`. Назву моделі агент передає необов'язковим параметром `model` у
`save_analysis`, `save_cv`, `save_cover_letter`; без нього поле порожнє, збереження проходить. Версію промптів агент не
задає: сервер рахує її на старті з вмісту файлів виду (`application/prompt_versions.py`: правила й описи тулів
`prepare_*`/`save_*`), тож зміна такого файлу змінює версію. Новий файл, від якого залежить запис, додай до списку
ключів у тому модулі. Записи, зроблені до міграції 0041, лишаються з порожніми полями.

## Контексти

Новий контекст — по одному файлу на шар:

```
app/domain/<контекст>/                 ID, value objects, агрегат (версія, події)
app/application/contracts/<контекст>.py   команди й результати — примітиви
app/application/ports/<контекст>.py       репозиторій і unit of work контексту
app/application/<контекст>/use_cases.py   єдине місце правил
app/infrastructure/db/<контекст>/         таблиця й репозиторій
app/infrastructure/http/<контекст>.py     запит → команда → use case → відповідь
app/tests/acceptance/features/            правила (BDD, `# language: uk`)
```

## Транспортні тести

`app/tests/transport/` перевіряє лише транспорт; правила предметної області сюди не додавай: `use case → сценарій Gherkin`.

- Новий HTTP-маршрут — рядок у `ROUTES` (`test_http.py`); `test_every_route_of_the_app_is_in_a_table` звіряє таблицю з OpenAPI і падає, якщо рядка нема.
  Дані, яких сам HTTP не створює (аналіз, теми, листи), сідають методами `User` у `support.py` через use cases.
- Маршрути `/automation/*` (сервісний токен для n8n) стоять поза схемою OpenAPI (`include_in_schema=False`) і в `ROUTES` не входять; їхні тести — `test_automation_http.py` (привʼязка Telegram — `test_telegram_http.py`).
- Новий MCP-тул — рядок у `CASES` (`test_mcp.py`): виклик плюс посів іншими тулами; тест повноти звіряє таблицю зі справжнім `tools/list`.
- Опис чи схема тула змінилися навмисно: `UPDATE_SNAPSHOT=1 uv run pytest tests/transport/test_mcp_schema.py` і перегляньте diff `mcp_tools.snapshot.json`.
- Тести документів потребують `pdftotext` (poppler-utils) і pango з harfbuzz-subset; без них шість викликів документних тулів падають локально й проходять у CI.
