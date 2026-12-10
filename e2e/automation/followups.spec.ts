import { randomUUID } from "node:crypto";

import { expect, test } from "@playwright/test";

import {
  ADMIN_CHAT_ID, BLOCKED_CHAT_ID, apply, applicationStatus, callbackUpdate, callsTo, createUser, deleteUser, failSentMarks, followupState,
  issueLinkCode, linkChat, linkedChat, newChatId, postUpdate, resetFake, restoreSentMarks, runDaily, sql, startUpdate, type TelegramCall,
} from "./support";

// Усі сценарії ходять через справжній n8n зі справжніми воркфлоу з automation/n8n/ і справжній app; підмінено лише Telegram.
// Щоденний запуск обробляє всіх користувачів стека, тож тести йдуть по черзі (один воркер) і прибирають за собою.

/** Код привʼязки з неповторною частиною: база стека живе між прогонами. */
const uniqueCode = () => `e2e-${randomUUID()}`;

const TITLE = "Backend Engineer";
const COMPANY = "Acme Corp";

test.beforeEach(async () => {
  await resetFake();
});

async function reply(chatId: number): Promise<string> {
  await expect.poll(async () => (await callsTo(chatId, "sendMessage")).length, { timeout: 30_000 }).toBeGreaterThan(0);
  return (await callsTo(chatId, "sendMessage"))[0]!.body.text as string;
}

async function digestFor(email: string, chatId: number): Promise<TelegramCall> {
  linkChat(email, chatId);
  apply(email, TITLE, COMPANY, 8);
  await resetFake();
  expect(runDaily()).toBe(true);
  const sent = await callsTo(chatId, "sendMessage");
  expect(sent).toHaveLength(1);
  return sent[0]!;
}

test.describe("привʼязка чату: /start <код>", () => {
  test("чинний код привʼязує чат до користувача й бот підтверджує", async () => {
    const email = createUser("link");
    const chatId = newChatId();
    const code = uniqueCode();
    issueLinkCode(email, code, "live");
    await postUpdate(startUpdate(chatId, `/start ${code}`, "bohdan_k"));
    expect(await reply(chatId)).toContain("Telegram підключено");
    expect(linkedChat(email)).toEqual({ chatId, username: "bohdan_k" });
  });

  test("прострочений код: бот каже, що код прострочено, чат не привʼязано", async () => {
    const email = createUser("expired");
    const chatId = newChatId();
    const code = uniqueCode();
    issueLinkCode(email, code, "expired");
    await postUpdate(startUpdate(chatId, `/start ${code}`));
    expect(await reply(chatId)).toContain("Код прострочено або вже використано");
    expect(linkedChat(email)).toBeNull();
  });

  test("використаний код: бот каже, що код уже використано, чат не привʼязано", async () => {
    const email = createUser("used");
    const chatId = newChatId();
    const code = uniqueCode();
    issueLinkCode(email, code, "used");
    await postUpdate(startUpdate(chatId, `/start ${code}`));
    expect(await reply(chatId)).toContain("Код прострочено або вже використано");
    expect(linkedChat(email)).toBeNull();
  });

  test("чат уже в іншого користувача: бот відмовляє, власник чату не змінюється", async () => {
    const owner = createUser("owner");
    const other = createUser("other");
    const chatId = newChatId();
    linkChat(owner, chatId);
    const code = uniqueCode();
    issueLinkCode(other, code, "live");
    await postUpdate(startUpdate(chatId, `/start ${code}`));
    expect(await reply(chatId)).toContain("уже підключено до іншого користувача");
    expect(linkedChat(owner)?.chatId).toBe(chatId);
    expect(linkedChat(other)).toBeNull();
  });

  test("невідомий код: бот каже, що коду не знайдено", async () => {
    const chatId = newChatId();
    await postUpdate(startUpdate(chatId, `/start ${uniqueCode()}`));
    expect(await reply(chatId)).toContain("Невідомий код");
  });

  test("повідомлення без коду бот ігнорує", async () => {
    const chatId = newChatId();
    await postUpdate(startUpdate(chatId, "привіт"));
    await postUpdate(startUpdate(chatId, "/start"));
    await postUpdate(startUpdate(chatId, `/start ${uniqueCode()}`));
    expect(await reply(chatId)).toContain("Невідомий код");
    await new Promise((resolve) => setTimeout(resolve, 2_000));
    expect(await callsTo(chatId, "sendMessage")).toHaveLength(1);
  });
});

test.describe("щоденний дайджест", () => {
  test("подача 8 днів тому: одне повідомлення з вакансією, компанією, днями, посиланням і трьома кнопками", async () => {
    const email = createUser("daily");
    const chatId = newChatId();
    const message = await digestFor(email, chatId);
    const text = message.body.text as string;
    expect(text).toContain(TITLE);
    expect(text).toContain(COMPANY);
    expect(text).toContain("8 дн. тому");
    expect(text).toContain("https://jobs.e2e.example/vacancies/1");
    const buttons = (message.body.reply_markup.inline_keyboard as { text: string; callback_data: string }[][]).flat();
    const actionId = sql(`select a.action_id from followup_actions a join users u on u.id = a.user_id where u.email = '${email}'`);
    expect(buttons.map((b) => b.text)).toEqual(["Написав follow-up", "Відмова / мовчать", "Нагадати через 7 днів"]);
    expect(buttons.map((b) => b.callback_data)).toEqual([`f:${actionId}`, `r:${actionId}`, `s:${actionId}`]);
    expect(followupState(email)?.reminders).toBe(1);
  });

  test("повторний запуск того ж дня нічого не надсилає вдруге", async () => {
    const email = createUser("twice");
    const chatId = newChatId();
    await digestFor(email, chatId);
    await resetFake();
    expect(runDaily()).toBe(true);
    expect(await callsTo(chatId, "sendMessage")).toHaveLength(0);
    expect(followupState(email)?.reminders).toBe(1);
  });
});

test.describe("кнопки під дайджестом", () => {
  test("«Відмова / мовчать» ставить подачі статус rejected і оновлює повідомлення", async () => {
    const email = createUser("reject");
    const chatId = newChatId();
    const message = await digestFor(email, chatId);
    const actionId = sql(`select a.action_id from followup_actions a join users u on u.id = a.user_id where u.email = '${email}'`);
    await resetFake();
    await postUpdate(callbackUpdate(chatId, message, `r:${actionId}`));
    await expect.poll(() => applicationStatus(email), { timeout: 30_000 }).toBe("rejected");
    await expect.poll(async () => (await callsTo(chatId, "editMessageText")).length, { timeout: 30_000 }).toBe(1);
    const edited = (await callsTo(chatId, "editMessageText"))[0]!;
    expect(edited.body.text).toContain(TITLE);
    expect(edited.body.text).toContain("✅ Записано");
    expect(edited.body.message_id).toBe(message.message_id);
    expect(edited.body.reply_markup.inline_keyboard).toEqual([]);
  });

  test("«Написав follow-up» записує дію й лишає статус applied", async () => {
    const email = createUser("followed");
    const chatId = newChatId();
    const message = await digestFor(email, chatId);
    const actionId = sql(`select a.action_id from followup_actions a join users u on u.id = a.user_id where u.email = '${email}'`);
    await postUpdate(callbackUpdate(chatId, message, `f:${actionId}`));
    await expect.poll(() => followupState(email)?.followedUp, { timeout: 30_000 }).toBe(true);
    expect(applicationStatus(email)).toBe("applied");
  });

  test("«Нагадати через 7 днів» відкладає нагадування", async () => {
    const email = createUser("snooze");
    const chatId = newChatId();
    const message = await digestFor(email, chatId);
    const actionId = sql(`select a.action_id from followup_actions a join users u on u.id = a.user_id where u.email = '${email}'`);
    await postUpdate(callbackUpdate(chatId, message, `s:${actionId}`));
    await expect.poll(() => followupState(email)?.snoozed, { timeout: 30_000 }).toBe(true);
    expect(applicationStatus(email)).toBe("applied");
  });

  test("повторне натискання тієї ж кнопки нічого не міняє, бот каже, що дію вже виконано", async () => {
    const email = createUser("again");
    const chatId = newChatId();
    const message = await digestFor(email, chatId);
    const actionId = sql(`select a.action_id from followup_actions a join users u on u.id = a.user_id where u.email = '${email}'`);
    await postUpdate(callbackUpdate(chatId, message, `r:${actionId}`));
    await expect.poll(() => applicationStatus(email), { timeout: 30_000 }).toBe("rejected");
    await expect.poll(async () => (await callsTo(chatId, "editMessageText")).length, { timeout: 30_000 }).toBe(1);
    await postUpdate(callbackUpdate(chatId, message, `s:${actionId}`));
    await expect.poll(async () => (await callsTo(chatId, "editMessageText")).length, { timeout: 30_000 }).toBe(2);
    expect((await callsTo(chatId, "editMessageText"))[1]!.body.text).toContain("уже виконано");
    expect(followupState(email)?.snoozed).toBe(false);
    expect(applicationStatus(email)).toBe("rejected");
  });
});

test.describe("збій у щоденному воркфлоу", () => {
  test("чат, що заблокував бота: іншим дайджест іде, цей не позначено надісланим, адмін отримує повідомлення про збій", async () => {
    const good = createUser("good");
    const blocked = createUser("blocked");
    const goodChat = newChatId();
    linkChat(good, goodChat);
    apply(good, TITLE, COMPANY, 8);
    linkChat(blocked, BLOCKED_CHAT_ID);
    apply(blocked, TITLE, COMPANY, 9);
    await resetFake();
    try {
      runDaily();
      await expect.poll(async () => (await callsTo(ADMIN_CHAT_ID, "sendMessage")).length, { timeout: 30_000 }).toBe(1);
      expect((await callsTo(ADMIN_CHAT_ID, "sendMessage"))[0]!.body.text).toContain("joboffer: щоденний follow-up");
      expect(await callsTo(goodChat, "sendMessage")).toHaveLength(1);
      expect(followupState(good)?.reminders).toBe(1);
      expect(followupState(blocked)).toBeNull();
    } finally {
      deleteUser(blocked);
    }
  });

  test("joboffer не прийняв позначку sent: воркфлоу завершується помилкою, нічого не позначено, адмін усе одно знає про заблокований чат", async () => {
    const good = createUser("sentfail");
    const blocked = createUser("sentfail-blocked");
    const goodChat = newChatId();
    linkChat(good, goodChat);
    apply(good, TITLE, COMPANY, 8);
    linkChat(blocked, BLOCKED_CHAT_ID);
    apply(blocked, TITLE, COMPANY, 9);
    await resetFake();
    failSentMarks();
    try {
      expect(runDaily()).toBe(false);
      expect(await callsTo(goodChat, "sendMessage")).toHaveLength(1);
      expect(followupState(good)).toBeNull();
      const adminMessages = await callsTo(ADMIN_CHAT_ID, "sendMessage");
      expect(adminMessages).toHaveLength(1);
      expect(adminMessages[0]!.body.text).toContain(String(BLOCKED_CHAT_ID));
    } finally {
      restoreSentMarks();
      deleteUser(blocked);
      deleteUser(good);
    }
  });
});
