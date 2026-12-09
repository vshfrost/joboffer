/** Підроблений бекенд сповіщень для тестів: `/api/profile/telegram` над станом у памʼяті, решта запитів — профіль (огляд його вантажить). */
import { vi } from "vitest";

import { FULL_PROFILE, profileBackend, type ApiProfile } from "./profileBackend";
import { json, type Handler } from "./testClient";

export interface ApiTelegram {
  status: "not_connected" | "pending" | "connected";
  bot_configured: boolean;
  expires_at: string | null;
  username: string | null;
  followups_enabled: boolean;
}

export const BOT_LINK = "https://t.me/joboffer_bot?start=";
/** «Зараз» для тестів із годинником: код, створений у цей момент, діє до 11:15 за Мадридом (UTC+1 узимку). */
export const NOW = "2026-12-09T10:00:00Z";
export const IN_15_MIN = "2026-12-09T10:15:00Z";

export function apiTelegram(overrides: Partial<ApiTelegram> = {}): ApiTelegram {
  return { status: "not_connected", bot_configured: true, expires_at: null, username: null, followups_enabled: true, ...overrides };
}

export const CONNECTED = apiTelegram({ status: "connected", username: "bohdan_k" });

/** Відповіді, що замінюють звичайні, за ключем «МЕТОД /шлях» (наприклад, `POST /api/profile/telegram/link-code`). */
export type TelegramOverrides = Record<string, Handler>;

export interface NotificationsBackend {
  fetchFn: typeof fetch;
  /** Стан Telegram на «сервері». */
  telegram: ApiTelegram;
  /** Усі запити до `/api/profile/telegram*` у порядку надходження. */
  requests: { method: string; path: string; body: unknown; csrf: string | null }[];
  /** «Бот підтвердив код»: стан стає підключеним. */
  confirmLink(username?: string | null): void;
}

export function notificationsBackend(
  initial: ApiTelegram = apiTelegram(),
  overrides: TelegramOverrides = {},
  profile: ApiProfile = FULL_PROFILE,
): NotificationsBackend {
  const base = profileBackend(profile);
  const backend: NotificationsBackend = {
    fetchFn: base.fetchFn,
    telegram: structuredClone(initial),
    requests: [],
    confirmLink(username = "bohdan_k") {
      backend.telegram = { ...backend.telegram, status: "connected", expires_at: null, username };
    },
  };
  let issued = 0;

  const routes: Record<string, Handler> = {
    "GET /api/profile/telegram": () => json(200, backend.telegram),
    "POST /api/profile/telegram/link-code": () => {
      issued += 1;
      const code = `code-${issued}`;
      backend.telegram = { ...backend.telegram, status: "pending", expires_at: IN_15_MIN };
      return json(200, { code, url: `${BOT_LINK}${code}`, expires_at: IN_15_MIN });
    },
    "DELETE /api/profile/telegram": () => {
      backend.telegram = { ...backend.telegram, status: "not_connected", expires_at: null, username: null };
      return json(200, backend.telegram);
    },
    "PUT /api/profile/telegram/followups": (init) => {
      const body = JSON.parse(String(init?.body)) as { enabled: boolean };
      backend.telegram = { ...backend.telegram, followups_enabled: body.enabled };
      return json(200, backend.telegram);
    },
  };

  const inner = base.fetchFn;
  backend.fetchFn = vi.fn<typeof fetch>((input, init) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.pathname : input.url;
    if (!url.startsWith("/api/profile/telegram")) {
      return inner(input, init);
    }
    const method = init?.method ?? "GET";
    const key = `${method} ${url}`;
    const headers = (init?.headers ?? {}) as Record<string, string>;
    backend.requests.push({
      method,
      path: url,
      body: init?.body === undefined ? undefined : (JSON.parse(String(init.body)) as unknown),
      csrf: headers["X-CSRF-Token"] ?? null,
    });
    const handler = overrides[key] ?? routes[key];
    if (handler === undefined) {
      return Promise.reject(new Error(`Непередбачений запит: ${key}`));
    }
    return Promise.resolve(handler(init));
  });
  return backend;
}
