import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { expect } from "@playwright/test";
import { fileURLToPath } from "node:url";

// Стек сценарію автоматизації піднімає scripts/ci.sh automation: postgres, app, n8n (зі своїм імпортом воркфлоу) і фейковий
// Telegram. Тут лише клієнт: docker compose для команд у контейнерах і HTTP до двох опублікованих портів.
const repo = fileURLToPath(new URL("../..", import.meta.url));
const COMPOSE = [
  "compose", "--env-file", "/dev/null", "-p", "joboffer-automation", "--profile", "automation",
  "-f", "infra/compose.yaml", "-f", "infra/compose.automation-test.yaml",
];

export const ADMIN_CHAT_ID = 424242;
export const BLOCKED_CHAT_ID = 666666;

function required(name: string): string {
  const value = process.env[name];
  if (value === undefined || value === "") {
    throw new Error(`${name} не задано: запускай через scripts/ci.sh automation`);
  }
  return value;
}

function compose(args: string[], input?: string): string {
  return execFileSync("docker", [...COMPOSE, ...args], { cwd: repo, input, encoding: "utf8", stdio: ["pipe", "pipe", "pipe"] });
}

export function sql(statement: string): string {
  return compose(["exec", "-T", "postgres", "psql", "-U", "joboffer", "-d", "joboffer", "-v", "ON_ERROR_STOP=1", "-At", "-c", statement]).trim();
}

const PASSWORD = "E2e-Passw0rd-123";

/** Користувач, створений командою оператора (`bootstrap.create_user`) у контейнері app. */
export function createUser(label: string): string {
  const email = `${label}-${randomUUID().slice(0, 8)}@example.com`;
  compose(["exec", "-T", "app", "python", "-m", "bootstrap.create_user", "--email", email, "--name", `Тестер ${label}`], `${PASSWORD}\n${PASSWORD}\n`);
  return email;
}

export function deleteUser(email: string): void {
  sql(`delete from users where email = '${email}'`);
}

/** Тільки для тесту: тригер у БД стека валить запис `sent_at`, тож POST /automation/followups/sent відповідає 500. Код app не чіпаємо. */
export function failSentMarks(): void {
  sql(`create or replace function e2e_fail_sent() returns trigger language plpgsql as $$
       begin if new.sent_at is not null then raise exception 'e2e: sent_at заблоковано'; end if; return new; end $$;
       drop trigger if exists e2e_fail_sent on followup_actions;
       create trigger e2e_fail_sent before update on followup_actions for each row execute function e2e_fail_sent()`);
}

/** Прибирає тригер з `failSentMarks`; викликати у `finally`. */
export function restoreSentMarks(): void {
  sql("drop trigger if exists e2e_fail_sent on followup_actions; drop function if exists e2e_fail_sent()");
}

let chatCounter = 0;
/** Унікальний chat_id, щоб тести не сходилися на одному чаті. */
export function newChatId(): number {
  chatCounter += 1;
  return 1_000_000_000 + Math.floor(Math.random() * 1_000_000) * 100 + chatCounter;
}

export function linkChat(email: string, chatId: number): void {
  sql(`insert into followup_channels (user_id, telegram_chat_id) select id, ${chatId} from users where email = '${email}'`);
}

/** Подача «N днів тому» за Мадридом: вакансія №1 користувача і подача зі статусом applied. */
export function apply(email: string, title: string, company: string, daysAgo: number): number {
  sql(`with u as (select id from users where email = '${email}'),
            j as (insert into jobs (id, user_id, job_number, source, title, company, text, created_at)
                  select gen_random_uuid(), u.id, 1, 'manual', '${title}', '${company}', 'Текст вакансії', now() - interval '${daysAgo} days' from u returning id, user_id)
       insert into applications (job_id, user_id, status, applied_on, channel, ats, status_changed_at)
       select id, user_id, 'applied', (now() at time zone 'Europe/Madrid')::date - ${daysAgo}, 'ats', 'other', now() - interval '${daysAgo} days' from j`);
  return 1;
}

export function applicationStatus(email: string): string {
  return sql(`select a.status from applications a join users u on u.id = a.user_id where u.email = '${email}'`);
}

export function followupState(email: string): { reminders: number; followedUp: boolean; snoozed: boolean } | null {
  const row = sql(`select s.reminders_sent || '|' || (s.followed_up_at is not null) || '|' || (s.snoozed_until is not null)
                   from followup_states s join users u on u.id = s.user_id where u.email = '${email}'`);
  if (row === "") return null;
  const [reminders, followedUp, snoozed] = row.split("|");
  return { reminders: Number(reminders), followedUp: followedUp === "true", snoozed: snoozed === "true" };
}

export function linkedChat(email: string): { chatId: number; username: string } | null {
  const row = sql(`select coalesce(c.telegram_chat_id::text, '') || '|' || coalesce(c.telegram_username, '')
                   from followup_channels c join users u on u.id = c.user_id where u.email = '${email}'`);
  if (row === "" || row.startsWith("|")) return null;
  const [chatId, username] = row.split("|");
  return { chatId: Number(chatId), username: username ?? "" };
}

/** Код привʼязки, виданий користувачу: у базі лише sha256-дайджест, як у застосунку. */
export function issueLinkCode(email: string, code: string, state: "live" | "expired" | "used"): void {
  const expires = state === "expired" ? "now() - interval '1 minute'" : "now() + interval '15 minutes'";
  const used = state === "used" ? "now()" : "null";
  sql(`insert into telegram_link_codes (code_digest, user_id, expires_at, used_at)
       select encode(sha256(convert_to('${code}', 'UTF8')), 'hex'), id, ${expires}, ${used} from users where email = '${email}'`);
}

// --- фейковий Telegram ---

export interface TelegramCall {
  method: string;
  body: Record<string, any>;
  /** Номер повідомлення, який фейк видав у відповідь на sendMessage. */
  message_id?: number;
}

/**
 * Без повторного використання зʼєднань. `runDaily` блокує подію Node (execFileSync) довше за keepAliveTimeout сервера (5 с):
 * сервер закриває простій, а клієнт цього не встигає побачити й шле наступний запит у мертвий сокет («fetch failed, other side closed»).
 */
const NO_REUSE = { connection: "close" };

const fakeUrl = () => `http://127.0.0.1:${required("JOBOFFER_FAKE_TELEGRAM_PORT")}`;
const n8nUrl = () => `http://127.0.0.1:${required("JOBOFFER_N8N_PORT")}`;

export async function fakeState(): Promise<{ requests: TelegramCall[]; webhook: { url: string; secret_token: string } }> {
  return (await fetch(`${fakeUrl()}/__requests`, { headers: NO_REUSE })).json();
}

export async function resetFake(): Promise<void> {
  await fetch(`${fakeUrl()}/__requests`, { method: "DELETE", headers: NO_REUSE });
}

/** Виклики бота, адресовані в чат (sendMessage, editMessageText) чи з методом без чату (answerCallbackQuery). */
export async function callsTo(chatId: number, method: string): Promise<TelegramCall[]> {
  return (await fakeState()).requests.filter((call) => call.method === method && Number(call.body.chat_id) === chatId);
}

/** Оновлення від Telegram: на адресу, яку n8n зареєстрував у фейку через setWebhook, із його секретним заголовком. */
export async function postUpdate(update: Record<string, unknown>): Promise<void> {
  // n8n реєструє вебхук Telegram-тригера (setWebhook) при старті активних воркфлоу.
  await expect.poll(async () => (await fakeState()).webhook.url, { message: "n8n має зареєструвати вебхук у Telegram (setWebhook)", timeout: 10_000 }).not.toBe("");
  const { webhook } = await fakeState();
  const target = new URL(webhook.url);
  const response = await fetch(`${n8nUrl()}${target.pathname}`, {
    method: "POST",
    headers: { ...NO_REUSE, "content-type": "application/json", "x-telegram-bot-api-secret-token": webhook.secret_token },
    body: JSON.stringify(update),
  });
  if (!response.ok) throw new Error(`вебхук n8n відповів ${response.status}`);
}

let updateCounter = 0;
export function startUpdate(chatId: number, text: string, username = "tester"): Record<string, unknown> {
  updateCounter += 1;
  return {
    update_id: updateCounter,
    message: { message_id: updateCounter, from: { id: chatId, is_bot: false, first_name: "Тестер", username }, chat: { id: chatId, type: "private" }, date: 0, text },
  };
}

export function callbackUpdate(chatId: number, message: TelegramCall, data: string): Record<string, unknown> {
  updateCounter += 1;
  return {
    update_id: updateCounter,
    callback_query: {
      id: `cb-${updateCounter}`,
      from: { id: chatId, is_bot: false, first_name: "Тестер" },
      message: { message_id: message.message_id, chat: { id: chatId, type: "private" }, date: 0, text: message.body.text, reply_markup: message.body.reply_markup },
      chat_instance: "e2e",
      data,
    },
  };
}

/** Запуск щоденного воркфлоу з CLI n8n (його розклад — 10:00 за Мадридом — у тесті не чекаємо). Повертає, чи він завершився без помилки. */
export function runDaily(): boolean {
  try {
    compose(["exec", "-T", "n8n", "n8n", "execute", "--id=joboffer-daily"]);
    return true;
  } catch {
    return false;
  }
}
