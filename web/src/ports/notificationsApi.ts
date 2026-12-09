import type { LinkCode, TelegramState } from "../domain/notifications";

/** API сповіщень. Помилки — з `domain/notificationsErrors`. */
export interface NotificationsApi {
  /** Стан підключення. Кидає NotificationsUnauthorizedError або NotificationsUnavailableError. */
  state(): Promise<TelegramState>;
  /** Новий код (попередній невикористаний скасовується). Кидає ще NotificationsNotConfiguredError, якщо бота нема. */
  createLinkCode(): Promise<LinkCode>;
  /** Відключає чат; повертає новий стан. */
  disconnect(): Promise<TelegramState>;
  /** Вмикає чи вимикає нагадування; повертає новий стан. */
  setFollowups(enabled: boolean): Promise<TelegramState>;
}
