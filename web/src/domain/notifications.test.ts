import { describe, expect, test } from "vitest";

import { minutesLeft, summarizeTelegram, type TelegramState } from "./notifications";

const EXPIRES = "2026-12-09T10:15:00Z";
const at = (iso: string) => Date.parse(iso);

describe("minutesLeft", () => {
  test.each([
    ["10:00:00", 15],
    ["10:00:01", 15],
    ["10:14:01", 1],
    ["10:14:59", 1],
    ["10:15:00", 0],
    ["10:40:00", 0],
  ])("о %s лишилось %i хв", (time, minutes) => {
    expect(minutesLeft(EXPIRES, at(`2026-12-09T${time}Z`))).toBe(minutes);
  });
});

describe("summarizeTelegram", () => {
  const state = (overrides: Partial<TelegramState>): TelegramState => ({
    status: "not_connected",
    botConfigured: true,
    expiresAt: null,
    username: null,
    followupsEnabled: true,
    ...overrides,
  });

  test.each<[string, Partial<TelegramState>, string]>([
    ["не підключено", {}, "Telegram не підключено"],
    ["бот не налаштований", { botConfigured: false }, "Бот ще не налаштований"],
    ["очікуємо", { status: "pending", expiresAt: EXPIRES }, "Очікуємо підтвердження в Telegram"],
    ["підключено з імʼям", { status: "connected", username: "bohdan_k" }, "Telegram: @bohdan_k"],
    ["підключено без імені", { status: "connected" }, "Telegram підключено"],
    [
      "нагадування вимкнено",
      { status: "connected", username: "bohdan_k", followupsEnabled: false },
      "Telegram: @bohdan_k · нагадування вимкнено",
    ],
    ["нагадування вимкнено без імені", { status: "connected", followupsEnabled: false }, "Telegram підключено · нагадування вимкнено"],
  ])("%s", (_name, overrides, line) => {
    expect(summarizeTelegram(state(overrides))).toBe(line);
  });
});
