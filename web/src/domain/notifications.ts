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

/** Скільки повних хвилин (вгору) лишилось до `expiresAt`; 0 — код уже прострочено. */
export function minutesLeft(expiresAt: string, now: number): number {
  void [expiresAt, now];
  return 0;
}

/** Рядок картки в огляді профілю. */
export function summarizeTelegram(state: TelegramState): string {
  void state;
  return "";
}
