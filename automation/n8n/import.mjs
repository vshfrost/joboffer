// Імпорт воркфлоу й credentials у n8n. Запускається в контейнері n8n-import (див. infra/compose.yaml) і вручну:
//   docker compose --profile automation -f infra/compose.yaml run --rm n8n-import
// Credentials збираються в тимчасовий файл із оточення цього контейнера й видаляються одразу після імпорту;
// у репо й у воркфлоу токенів нема. Після повторного імпорту перезапусти n8n (docker compose restart n8n).
import { execFileSync } from "node:child_process";
import { mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const WORKFLOWS = new URL("./workflows/", import.meta.url).pathname;

function need(name) {
  const value = process.env[name];
  if (value === undefined || value === "") {
    console.error(`задай ${name} в infra/.env`);
    process.exit(1);
  }
  return value;
}

function n8n(...args) {
  execFileSync("n8n", args, { stdio: "inherit" });
}

const automationToken = need("JOBOFFER_AUTOMATION_TOKEN");
const botToken = need("JOBOFFER_TELEGRAM_BOT_TOKEN");
const telegramBase = process.env.JOBOFFER_TELEGRAM_API_BASE_URL || "https://api.telegram.org";

// id фіксовані: воркфлоу посилаються на credentials саме за ними.
const credentials = [
  {
    id: "joboffer-automation",
    name: "joboffer: сервісний токен автоматизації",
    type: "httpHeaderAuth",
    data: { name: "Authorization", value: `Bearer ${automationToken}` },
  },
  {
    id: "joboffer-telegram",
    name: "joboffer: Telegram-бот",
    type: "telegramApi",
    data: { accessToken: botToken, baseUrl: telegramBase },
  },
];

const dir = mkdtempSync(join(tmpdir(), "n8n-credentials-"));
try {
  const file = join(dir, "credentials.json");
  writeFileSync(file, JSON.stringify(credentials), { mode: 0o600 });
  n8n("import:credentials", `--input=${file}`);
} finally {
  rmSync(dir, { recursive: true, force: true });
}

// Звичайний режим n8n не вміє --activeState=fromJson (лише queue), тож імпортуємо як є, а потім вмикаємо воркфлоу
// з "active": true у JSON (link і daily; callback викликає link, error — воркфлоу помилок). Зміни набирають чинності
// після (пере)запуску сервера n8n.
n8n("import:workflow", "--separate", `--input=${WORKFLOWS}`);
for (const file of readdirSync(WORKFLOWS).filter((f) => f.endsWith(".json")).sort()) {
  const workflow = JSON.parse(readFileSync(join(WORKFLOWS, file), "utf8"));
  if (workflow.active) n8n("update:workflow", `--id=${workflow.id}`, "--active=true");
}
console.log("воркфлоу й credentials імпортовано");
