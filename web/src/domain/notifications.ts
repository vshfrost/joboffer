/** Сповіщення: підключення Telegram. Код і посилання бачить лише користувач, що його створив. */

export type TelegramStatus = "not_connected" | "pending" | "connected";

export interface TelegramState {
  status: TelegramStatus;
  /** false — на сервері не задано імʼя бота: підключення неможливе. */
  botConfigured: boolean;
  /** ISO-момент, до якого діє код; лише для `pending`. */
  expiresAt: string | null;
  /** Без «@»; `null` — чат підключено без імені користувача. */
  username: string | null;
  followupsEnabled: boolean;
}

/** Одноразовий код і посилання на бота. Сервер віддає код лише раз, у відповідь на створення. */
export interface LinkCode {
  code: string;
  url: string;
  expiresAt: string;
}

const MINUTE_MS = 60_000;

/** Скільки повних хвилин (вгору) лишилось до `expiresAt`; 0 — код уже прострочено. */
export function minutesLeft(expiresAt: string, now: number): number {
  return Math.max(0, Math.ceil((Date.parse(expiresAt) - now) / MINUTE_MS));
}

/** Рядок картки в огляді профілю. */
export function summarizeTelegram(state: TelegramState): string {
  if (state.status === "connected") {
    const who = state.username === null ? "Telegram підключено" : `Telegram: @${state.username}`;
    return state.followupsEnabled ? who : `${who} · нагадування вимкнено`;
  }
  if (!state.botConfigured) {
    return "Бот ще не налаштований";
  }
  return state.status === "pending" ? "Очікуємо підтвердження в Telegram" : "Telegram не підключено";
}
