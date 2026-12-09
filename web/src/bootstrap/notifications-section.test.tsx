/** `/profile/notifications`: підключення Telegram — не підключено, очікуємо, підключено; помилки біля дій. */
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, test, vi } from "vitest";

import {
  BOT_LINK,
  CONNECTED,
  NOW,
  apiTelegram,
  notificationsBackend,
  type NotificationsBackend,
  type TelegramOverrides,
} from "./notificationsBackend";
import { json, renderClient } from "./testClient";
import { setViewport } from "./viewport";

const PENDING = apiTelegram({ status: "pending", expires_at: "2026-12-09T10:15:00Z" });

/** Лише інтервали й дата: проміси й затримки userEvent лишаються справжніми. Година — «зараз» бекенду. */
function clockAtNow() {
  vi.useFakeTimers({ toFake: ["setInterval", "clearInterval", "Date"] });
  vi.setSystemTime(new Date(NOW));
}

async function advance(ms: number) {
  await act(async () => {
    vi.advanceTimersByTime(ms);
  });
}

async function openSection(backend: NotificationsBackend, loaded = true) {
  setViewport("desktop");
  clockAtNow();
  renderClient("/profile/notifications", backend.fetchFn);
  await screen.findByRole("heading", { level: 1, name: "Сповіщення" });
  if (loaded) {
    await screen.findByRole("region", { name: "Telegram" });
  }
}

function telegram() {
  return within(screen.getByRole("region", { name: "Telegram" }));
}

function backendWith(initial = apiTelegram(), overrides: TelegramOverrides = {}) {
  return notificationsBackend(initial, overrides);
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("розділ", () => {
  test("має заголовок, назву вкладки й повернення до огляду", async () => {
    await openSection(backendWith());

    expect(screen.getByText("Профіль / Сповіщення")).toBeDefined();
    expect(document.title).toBe("Сповіщення · joboffer");
    expect(screen.getByRole("link", { name: "← Огляд профілю" }).getAttribute("href")).toBe("/profile");
  });

  test("поки вантажиться — статус", async () => {
    await openSection(backendWith(apiTelegram(), { "GET /api/profile/telegram": () => new Promise<Response>(() => undefined) }), false);

    expect(screen.getByRole("status", { name: "Завантажуємо сповіщення…" })).toBeDefined();
  });

  test("збій завантаження — повідомлення й «Спробувати ще раз»", async () => {
    const user = userEvent.setup();
    let fail = true;
    const backend = backendWith(apiTelegram(), { "GET /api/profile/telegram": () => (fail ? json(500, {}) : json(200, apiTelegram())) });
    await openSection(backend, false);

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("Не вдалося завантажити сповіщення.")).toBeDefined();
    fail = false;
    await user.click(within(alert).getByRole("button", { name: "Спробувати ще раз" }));

    expect(await screen.findByRole("button", { name: "Підключити Telegram" })).toBeDefined();
  });

  test("сесія завершилась — просять увійти знову, без повтору", async () => {
    await openSection(backendWith(apiTelegram(), { "GET /api/profile/telegram": () => json(401, {}) }), false);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Сесія завершилась. Увійди знову, щоб побачити сповіщення.");
    expect(within(alert).queryByRole("button")).toBeNull();
  });
});

describe("не підключено", () => {
  test("пояснення й кнопка підключення", async () => {
    await openSection(backendWith());

    expect(telegram().getByText("Telegram не підключено.")).toBeDefined();
    expect(telegram().getByRole("button", { name: "Підключити Telegram" })).toBeDefined();
    expect(telegram().queryByRole("checkbox")).toBeNull();
  });

  test("підключення створює код (з CSRF) і показує посилання, строк і таймер", async () => {
    const user = userEvent.setup();
    const backend = backendWith();
    await openSection(backend);

    await user.click(telegram().getByRole("button", { name: "Підключити Telegram" }));

    const link = await telegram().findByRole("link", { name: "Відкрити Telegram" });
    expect(link.getAttribute("href")).toBe(`${BOT_LINK}code-1`);
    expect(link.getAttribute("target")).toBe("_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
    expect(telegram().getByText(`${BOT_LINK}code-1`)).toBeDefined();
    expect(telegram().getByText("Діє до 11:15 (Мадрид)")).toBeDefined();
    expect(telegram().getByRole("timer").textContent).toBe("Залишилось 15 хв");
    expect(telegram().queryByRole("button", { name: "Підключити Telegram" })).toBeNull();
    expect(backend.requests.filter((request) => request.method === "POST")).toEqual([
      { method: "POST", path: "/api/profile/telegram/link-code", body: undefined, csrf: "csrf-me" },
    ]);
  });

  test("подвійний клік не створює два коди", async () => {
    const user = userEvent.setup();
    const backend = backendWith();
    await openSection(backend);

    await user.dblClick(telegram().getByRole("button", { name: "Підключити Telegram" }));
    await telegram().findByRole("link", { name: "Відкрити Telegram" });

    expect(backend.requests.filter((request) => request.method === "POST")).toHaveLength(1);
  });

  test.each<[string, number, string]>([
    ["збій сервера", 500, "Не вдалося створити код. Спробуй ще раз."],
    ["сесія завершилась", 401, "Сесія завершилась. Увійди знову, щоб підключити Telegram."],
  ])("%s — повідомлення біля кнопки, кнопка лишається", async (_name, status, text) => {
    const user = userEvent.setup();
    await openSection(backendWith(apiTelegram(), { "POST /api/profile/telegram/link-code": () => json(status, {}) }));

    await user.click(telegram().getByRole("button", { name: "Підключити Telegram" }));

    expect((await telegram().findByRole("alert")).textContent).toBe(text);
    expect((telegram().getByRole("button", { name: "Підключити Telegram" }) as HTMLButtonElement).disabled).toBe(false);
  });
});

describe("бот не налаштований", () => {
  test("сервер каже, що бота нема — пояснення без кнопки", async () => {
    const backend = backendWith(apiTelegram({ bot_configured: false }));
    await openSection(backend);

    expect(telegram().getByText("Бот ще не налаштований")).toBeDefined();
    expect(telegram().queryByRole("button", { name: "Підключити Telegram" })).toBeNull();
    expect(backend.requests.filter((request) => request.method === "POST")).toEqual([]);
  });

  test("503 на створення коду — те саме пояснення біля кнопки", async () => {
    const user = userEvent.setup();
    const notConfigured = () => json(503, { code: "telegram_not_configured", message: "Бот Telegram ще не налаштований." });
    await openSection(backendWith(apiTelegram(), { "POST /api/profile/telegram/link-code": notConfigured }));

    await user.click(telegram().getByRole("button", { name: "Підключити Telegram" }));

    expect((await telegram().findByRole("alert")).textContent).toBe("Бот ще не налаштований");
  });
});

describe("очікуємо підтвердження", () => {
  async function pending(backend = backendWith()) {
    const user = userEvent.setup();
    await openSection(backend);
    await user.click(telegram().getByRole("button", { name: "Підключити Telegram" }));
    await telegram().findByRole("link", { name: "Відкрити Telegram" });
    return { user, backend };
  }

  test("копіює посилання", async () => {
    const writeText = vi.fn<(text: string) => Promise<void>>(() => Promise.resolve());
    vi.stubGlobal("navigator", { clipboard: { writeText } });
    const { user } = await pending();

    await user.click(telegram().getByRole("button", { name: "Копіювати посилання" }));

    expect(writeText).toHaveBeenCalledWith(`${BOT_LINK}code-1`);
    expect(await telegram().findByText("Посилання скопійовано.")).toBeDefined();
  });

  test("копіювання не вдалося — підказка", async () => {
    vi.stubGlobal("navigator", { clipboard: { writeText: () => Promise.reject(new Error("denied")) } });
    const { user } = await pending();

    await user.click(telegram().getByRole("button", { name: "Копіювати посилання" }));

    expect(await telegram().findByText("Не вдалося скопіювати — виділи посилання вручну.")).toBeDefined();
  });

  test("таймер іде хвилинами, а за строком код прострочено", async () => {
    await pending();

    await advance(5 * 60_000);
    expect(telegram().getByRole("timer").textContent).toBe("Залишилось 10 хв");

    await advance(10 * 60_000);
    expect(telegram().queryByRole("timer")).toBeNull();
    expect(telegram().getByText("Код прострочено. Створи новий.")).toBeDefined();
    expect(telegram().queryByRole("link", { name: "Відкрити Telegram" })).toBeNull();
    expect(telegram().queryByRole("button", { name: "Копіювати посилання" })).toBeNull();
    expect(telegram().getByRole("button", { name: "Створити новий код" })).toBeDefined();
  });

  test("«Перевірити»: ще не підтверджено — підказка", async () => {
    const { user, backend } = await pending();

    await user.click(telegram().getByRole("button", { name: "Перевірити" }));

    expect(await telegram().findByText("Поки не підтверджено. Відкрий посилання в Telegram і натисни Start.")).toBeDefined();
    expect(backend.requests.filter((request) => request.method === "GET")).toHaveLength(2);
    expect(telegram().getByRole("link", { name: "Відкрити Telegram" })).toBeDefined();
  });

  test("«Перевірити»: бот підтвердив — стан «підключено»", async () => {
    const { user, backend } = await pending();
    backend.confirmLink("bohdan_k");

    await user.click(telegram().getByRole("button", { name: "Перевірити" }));

    expect(await telegram().findByText("Підключено: @bohdan_k")).toBeDefined();
    expect(telegram().queryByRole("link", { name: "Відкрити Telegram" })).toBeNull();
    expect(telegram().queryByRole("timer")).toBeNull();
  });

  test("«Перевірити»: збій — повідомлення біля кнопки", async () => {
    let fail = false;
    const backend = backendWith(apiTelegram(), { "GET /api/profile/telegram": () => (fail ? json(500, {}) : json(200, backend.telegram)) });
    const { user } = await pending(backend);
    fail = true;

    await user.click(telegram().getByRole("button", { name: "Перевірити" }));

    expect((await telegram().findByRole("alert")).textContent).toBe("Не вдалося перевірити. Спробуй ще раз.");
    expect(telegram().getByRole("link", { name: "Відкрити Telegram" })).toBeDefined();
  });

  test("«Створити новий код» дає нове посилання; старе зникає", async () => {
    const { user, backend } = await pending();

    await user.click(telegram().getByRole("button", { name: "Створити новий код" }));

    await waitFor(() => expect(telegram().getByRole("link", { name: "Відкрити Telegram" }).getAttribute("href")).toBe(`${BOT_LINK}code-2`));
    expect(backend.requests.filter((request) => request.method === "POST")).toHaveLength(2);
  });

  test("після оновлення сторінки код уже не показати — лише новий", async () => {
    const user = userEvent.setup();
    await openSection(backendWith(PENDING));

    expect(telegram().getByText("Посилання вже не показати. Створи новий код.")).toBeDefined();
    expect(telegram().queryByRole("link", { name: "Відкрити Telegram" })).toBeNull();
    expect(telegram().getByText("Діє до 11:15 (Мадрид)")).toBeDefined();
    await user.click(telegram().getByRole("button", { name: "Створити новий код" }));

    expect((await telegram().findByRole("link", { name: "Відкрити Telegram" })).getAttribute("href")).toBe(`${BOT_LINK}code-1`);
  });
});

describe("підключено", () => {
  test("показує імʼя й нагадування", async () => {
    await openSection(backendWith(CONNECTED));

    expect(telegram().getByText("Підключено: @bohdan_k")).toBeDefined();
    expect(telegram().getByRole("checkbox", { name: "Нагадування про відгуки в Telegram" }).getAttribute("aria-checked")).toBe("true");
    expect(telegram().queryByRole("button", { name: "Підключити Telegram" })).toBeNull();
  });

  test("без імені користувача — просто «Підключено»", async () => {
    await openSection(backendWith(apiTelegram({ status: "connected" })));

    expect(telegram().getByText("Підключено")).toBeDefined();
  });

  test("вимикає й вмикає нагадування", async () => {
    const user = userEvent.setup();
    const backend = backendWith(CONNECTED);
    await openSection(backend);
    const toggle = () => telegram().getByRole("checkbox", { name: "Нагадування про відгуки в Telegram" });

    await user.click(toggle());
    await waitFor(() => expect(toggle().getAttribute("aria-checked")).toBe("false"));
    await user.click(toggle());
    await waitFor(() => expect(toggle().getAttribute("aria-checked")).toBe("true"));

    expect(backend.requests.filter((request) => request.method === "PUT")).toEqual([
      { method: "PUT", path: "/api/profile/telegram/followups", body: { enabled: false }, csrf: "csrf-me" },
      { method: "PUT", path: "/api/profile/telegram/followups", body: { enabled: true }, csrf: "csrf-me" },
    ]);
  });

  test("збій перемикача — повідомлення біля нього, значення не змінилось", async () => {
    const user = userEvent.setup();
    await openSection(backendWith(CONNECTED, { "PUT /api/profile/telegram/followups": () => json(500, {}) }));

    await user.click(telegram().getByRole("checkbox", { name: "Нагадування про відгуки в Telegram" }));

    expect((await telegram().findByRole("alert")).textContent).toBe("Не вдалося змінити налаштування. Спробуй ще раз.");
    expect(telegram().getByRole("checkbox", { name: "Нагадування про відгуки в Telegram" }).getAttribute("aria-checked")).toBe("true");
  });
});

describe("відключення", () => {
  async function openDialog(backend = backendWith(CONNECTED)) {
    const user = userEvent.setup();
    await openSection(backend);
    await user.click(telegram().getByRole("button", { name: "Відключити" }));
    return { user, backend, dialog: within(await screen.findByRole("alertdialog", { name: "Відключити Telegram?" })) };
  }

  test("без підтвердження нічого не відбувається", async () => {
    const { user, backend, dialog } = await openDialog();

    expect(dialog.getByText("Нагадування перестануть надходити. Підключити знову можна будь-коли.")).toBeDefined();
    await user.click(dialog.getByRole("button", { name: "Скасувати" }));

    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
    expect(backend.requests.filter((request) => request.method === "DELETE")).toEqual([]);
    expect(telegram().getByText("Підключено: @bohdan_k")).toBeDefined();
  });

  test("підтвердження відключає (з CSRF) і повертає кнопку підключення", async () => {
    const { user, backend, dialog } = await openDialog();

    await user.click(dialog.getByRole("button", { name: "Відключити" }));

    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
    expect(await telegram().findByRole("button", { name: "Підключити Telegram" })).toBeDefined();
    expect(backend.requests.filter((request) => request.method === "DELETE")).toEqual([
      { method: "DELETE", path: "/api/profile/telegram", body: undefined, csrf: "csrf-me" },
    ]);
  });

  test("збій — повідомлення в діалозі, діалог лишається", async () => {
    const { user, dialog } = await openDialog(backendWith(CONNECTED, { "DELETE /api/profile/telegram": () => json(500, {}) }));

    await user.click(dialog.getByRole("button", { name: "Відключити" }));

    expect((await dialog.findByRole("alert")).textContent).toBe("Не вдалося відключити. Спробуй ще раз.");
    expect(screen.getByRole("alertdialog")).toBeDefined();
  });

  test("діалог, відкритий знову, не тримає стару помилку", async () => {
    const { user, dialog } = await openDialog(backendWith(CONNECTED, { "DELETE /api/profile/telegram": () => json(401, {}) }));
    await user.click(dialog.getByRole("button", { name: "Відключити" }));
    expect((await dialog.findByRole("alert")).textContent).toBe("Сесія завершилась. Увійди знову, щоб відключити Telegram.");
    await user.click(dialog.getByRole("button", { name: "Скасувати" }));
    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());

    await user.click(telegram().getByRole("button", { name: "Відключити" }));

    expect(within(await screen.findByRole("alertdialog")).queryByRole("alert")).toBeNull();
  });
});
