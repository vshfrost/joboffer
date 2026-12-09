/** Причини, з яких операція зі сповіщеннями не вдалась. Порт кидає їх, application перетворює на результат. */

/** Сесія завершилась (401). */
export class NotificationsUnauthorizedError extends Error {}

/** На сервері не задано бота Telegram (503, `telegram_not_configured`). */
export class NotificationsNotConfiguredError extends Error {}

/** Сервер недоступний, відповів помилкою чи не за контрактом. */
export class NotificationsUnavailableError extends Error {}
