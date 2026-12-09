import type { LinkCode, TelegramState, TelegramStatus } from "../domain/notifications";
import {
  NotificationsNotConfiguredError,
  NotificationsUnauthorizedError,
  NotificationsUnavailableError,
} from "../domain/notificationsErrors";
import type { NotificationsApi } from "../ports/notificationsApi";
import type { ApiClient, ApiResponse } from "./apiClient";

const CONTRACT = "Відповідь сервера не за контрактом";
const NOT_CONFIGURED = "telegram_not_configured";
const STATUSES: readonly string[] = ["not_connected", "pending", "connected"] satisfies TelegramStatus[];

export function createHttpNotificationsApi(client: ApiClient): NotificationsApi {
  async function call(method: string, path: string, body?: unknown): Promise<ApiResponse> {
    let response: ApiResponse;
    try {
      response = await client.request(method, path, body);
    } catch (error) {
      throw new NotificationsUnavailableError(error instanceof Error ? error.message : "Мережа недоступна");
    }
    if (response.status === 401) {
      throw new NotificationsUnauthorizedError("Сесія завершилась");
    }
    return response;
  }

  async function stateFrom(method: string, path: string, body?: unknown): Promise<TelegramState> {
    const response = await call(method, path, body);
    if (response.status !== 200) {
      throw new NotificationsUnavailableError(`Сповіщення: відповідь ${response.status}`);
    }
    return readState(response.body);
  }

  return {
    state: () => stateFrom("GET", "/profile/telegram"),
    disconnect: () => stateFrom("DELETE", "/profile/telegram"),
    setFollowups: (enabled) => stateFrom("PUT", "/profile/telegram/followups", { enabled }),

    async createLinkCode() {
      const response = await call("POST", "/profile/telegram/link-code");
      if (response.status === 503 && field(response.body, "code") === NOT_CONFIGURED) {
        throw new NotificationsNotConfiguredError("Бот не налаштований");
      }
      if (response.status !== 200) {
        throw new NotificationsUnavailableError(`Код підключення: відповідь ${response.status}`);
      }
      return readLinkCode(response.body);
    },
  };
}

function field(body: unknown, name: string): unknown {
  return typeof body === "object" && body !== null && !Array.isArray(body) ? (body as Record<string, unknown>)[name] : undefined;
}

function readState(body: unknown): TelegramState {
  const status = field(body, "status");
  const botConfigured = field(body, "bot_configured");
  const expiresAt = field(body, "expires_at");
  const username = field(body, "username");
  const followupsEnabled = field(body, "followups_enabled");
  if (
    typeof status !== "string" ||
    !STATUSES.includes(status) ||
    typeof botConfigured !== "boolean" ||
    !(expiresAt === null || typeof expiresAt === "string") ||
    !(username === null || typeof username === "string") ||
    typeof followupsEnabled !== "boolean"
  ) {
    throw new NotificationsUnavailableError(CONTRACT);
  }
  return { status: status as TelegramStatus, botConfigured, expiresAt, username, followupsEnabled };
}

function readLinkCode(body: unknown): LinkCode {
  const code = field(body, "code");
  const url = field(body, "url");
  const expiresAt = field(body, "expires_at");
  if (typeof code !== "string" || typeof url !== "string" || typeof expiresAt !== "string") {
    throw new NotificationsUnavailableError(CONTRACT);
  }
  return { code, url, expiresAt };
}
