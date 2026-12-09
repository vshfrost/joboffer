/** Картка «Сповіщення» в огляді профілю: стан Telegram одним рядком і перехід у розділ. */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, test, vi } from "vitest";

import { CONNECTED, NOW, apiTelegram, notificationsBackend, type NotificationsBackend, type TelegramOverrides } from "./notificationsBackend";
import { json, renderClient } from "./testClient";
import { setViewport } from "./viewport";

async function openOverview(initial = apiTelegram(), overrides: TelegramOverrides = {}): Promise<NotificationsBackend> {
  setViewport("desktop");
  const backend = notificationsBackend(initial, overrides);
  renderClient("/profile", backend.fetchFn);
  await screen.findByRole("link", { name: /Кар’єрна ціль/ });
  return backend;
}

function card() {
  const element = screen.getByRole("heading", { level: 2, name: "Сповіщення" }).closest("li");
  if (element === null) {
    throw new Error("Картка «Сповіщення» не в списку");
  }
  return within(element);
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("картка «Сповіщення»", () => {
  test("стоїть після «Пошти» й веде в розділ", async () => {
    await openOverview();

    const titles = screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent);
    expect(titles.slice(-2)).toEqual(["Пошта", "Сповіщення"]);
    expect(card().getByRole("link").getAttribute("href")).toBe("/profile/notifications");
    expect(card().getByText("Нагадування про відгуки в Telegram")).toBeDefined();
    expect(card().getByText("Налаштувати сповіщення")).toBeDefined();
  });

  test.each<[string, ReturnType<typeof apiTelegram>, string]>([
    ["не підключено", apiTelegram(), "Telegram не підключено"],
    ["бота нема", apiTelegram({ bot_configured: false }), "Бот ще не налаштований"],
    ["очікуємо", apiTelegram({ status: "pending", expires_at: "2026-12-09T10:15:00Z" }), "Очікуємо підтвердження в Telegram"],
    ["підключено з імʼям", CONNECTED, "Telegram: @bohdan_k"],
    ["підключено без імені", apiTelegram({ status: "connected" }), "Telegram підключено"],
    ["нагадування вимкнено", { ...CONNECTED, followups_enabled: false }, "Telegram: @bohdan_k · нагадування вимкнено"],
  ])("%s", async (_name, initial, line) => {
    await openOverview(initial);

    expect(await card().findByText(line)).toBeDefined();
  });

  test("поки вантажиться — статус", async () => {
    await openOverview(apiTelegram(), { "GET /api/profile/telegram": () => new Promise<Response>(() => undefined) });

    expect(card().getByRole("status", { name: "Завантажуємо сповіщення…" })).toBeDefined();
  });

  test("збій — коротке пояснення, решта огляду працює", async () => {
    await openOverview(apiTelegram(), { "GET /api/profile/telegram": () => json(500, {}) });
    expect(await card().findByText("Не вдалося завантажити сповіщення.")).toBeDefined();
    expect(screen.getByRole("link", { name: /Кар’єрна ціль/ })).toBeDefined();
  });

  test("сесія завершилась — просять увійти знову", async () => {
    await openOverview(apiTelegram(), { "GET /api/profile/telegram": () => json(401, {}) });

    expect(await card().findByText("Сесія завершилась. Увійди знову.")).toBeDefined();
  });

  test("стан із розділу видно в картці після повернення, без нового запиту", async () => {
    // Код діє до фіксованого моменту бекенду: без годинника тест залежав би від дня, коли його запустили.
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval", "Date"] });
    vi.setSystemTime(new Date(NOW));
    const user = userEvent.setup();
    const backend = await openOverview();
    await card().findByText("Telegram не підключено");

    await user.click(card().getByRole("link"));
    await user.click(await screen.findByRole("button", { name: "Підключити Telegram" }));
    await screen.findByRole("link", { name: "Відкрити Telegram" });
    await user.click(screen.getByRole("link", { name: "← Огляд профілю" }));

    expect(await card().findByText("Очікуємо підтвердження в Telegram")).toBeDefined();
    await waitFor(() => expect(backend.requests.filter((request) => request.method === "GET")).toHaveLength(1));
  });
});
