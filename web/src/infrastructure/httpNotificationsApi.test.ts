import { describe, expect, test, vi } from "vitest";

import {
  NotificationsNotConfiguredError,
  NotificationsUnauthorizedError,
  NotificationsUnavailableError,
} from "../domain/notificationsErrors";
import { createApiClient } from "./apiClient";
import { createHttpNotificationsApi } from "./httpNotificationsApi";

const STATE = { status: "connected", bot_configured: true, expires_at: null, username: "bohdan_k", followups_enabled: false };
const PENDING = { status: "pending", bot_configured: true, expires_at: "2026-12-09T10:15:00Z", username: null, followups_enabled: true };

/** Межа — fetch: відповідь або збій мережі. */
function apiWith(respond: (input: string, init: RequestInit | undefined) => Response | Promise<Response>) {
  const fetchFn = vi.fn<typeof fetch>((input, init) => Promise.resolve(respond(String(input), init)));
  const client = createApiClient(fetchFn, "/api");
  client.setCsrfToken("csrf-1");
  return { api: createHttpNotificationsApi(client), fetchFn };
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("стан", () => {
  test("GET /profile/telegram і відображення полів", async () => {
    const { api, fetchFn } = apiWith(() => json(200, STATE));

    expect(await api.state()).toEqual({ status: "connected", botConfigured: true, expiresAt: null, username: "bohdan_k", followupsEnabled: false });
    expect(fetchFn.mock.calls[0]?.[0]).toBe("/api/profile/telegram");
    expect(fetchFn.mock.calls[0]?.[1]?.method).toBe("GET");
  });

  test("очікування: строк коду", async () => {
    const { api } = apiWith(() => json(200, PENDING));

    expect(await api.state()).toMatchObject({ status: "pending", expiresAt: "2026-12-09T10:15:00Z", username: null });
  });

  test.each([
    ["сесія завершилась (401)", 401, {}, NotificationsUnauthorizedError],
    ["інший статус", 500, {}, NotificationsUnavailableError],
    ["503 без коду бота — це збій, а не «бот не налаштований»", 503, { code: "unavailable" }, NotificationsUnavailableError],
  ])("%s", async (_name, status, body, error) => {
    await expect(apiWith(() => json(status, body)).api.state()).rejects.toBeInstanceOf(error);
  });

  test("збій мережі — недоступно", async () => {
    const { api } = apiWith(() => Promise.reject(new TypeError("offline")));

    await expect(api.state()).rejects.toBeInstanceOf(NotificationsUnavailableError);
  });

  test.each([
    ["не обʼєкт", "рядок"],
    ["невідомий статус", { ...STATE, status: "linked" }],
    ["статус не рядок", { ...STATE, status: 1 }],
    ["нема bot_configured", { ...STATE, bot_configured: undefined }],
    ["імʼя не рядок", { ...STATE, username: 5 }],
    ["строк не рядок", { ...STATE, expires_at: 5 }],
    ["нема followups_enabled", { ...STATE, followups_enabled: "yes" }],
  ])("не за контрактом: %s", async (_name, body) => {
    await expect(apiWith(() => json(200, body)).api.state()).rejects.toBeInstanceOf(NotificationsUnavailableError);
  });
});

describe("код підключення", () => {
  test("POST /profile/telegram/link-code з CSRF, без тіла", async () => {
    const { api, fetchFn } = apiWith(() => json(200, { code: "abc", url: "https://t.me/joboffer_bot?start=abc", expires_at: "2026-12-09T10:15:00Z" }));

    expect(await api.createLinkCode()).toEqual({ code: "abc", url: "https://t.me/joboffer_bot?start=abc", expiresAt: "2026-12-09T10:15:00Z" });
    const init = fetchFn.mock.calls[0]?.[1];
    expect(fetchFn.mock.calls[0]?.[0]).toBe("/api/profile/telegram/link-code");
    expect(init?.method).toBe("POST");
    expect((init?.headers as Record<string, string>)["X-CSRF-Token"]).toBe("csrf-1");
    expect(init?.body).toBeUndefined();
  });

  test("503 telegram_not_configured — бота нема", async () => {
    const { api } = apiWith(() => json(503, { code: "telegram_not_configured", message: "Бот Telegram ще не налаштований." }));

    await expect(api.createLinkCode()).rejects.toBeInstanceOf(NotificationsNotConfiguredError);
  });

  test("401 і збої", async () => {
    await expect(apiWith(() => json(401, {})).api.createLinkCode()).rejects.toBeInstanceOf(NotificationsUnauthorizedError);
    await expect(apiWith(() => json(500, {})).api.createLinkCode()).rejects.toBeInstanceOf(NotificationsUnavailableError);
  });

  test.each([
    ["нема коду", { url: "u", expires_at: "t" }],
    ["нема посилання", { code: "c", expires_at: "t" }],
    ["нема строку", { code: "c", url: "u" }],
    ["не обʼєкт", []],
  ])("не за контрактом: %s", async (_name, body) => {
    await expect(apiWith(() => json(200, body)).api.createLinkCode()).rejects.toBeInstanceOf(NotificationsUnavailableError);
  });
});

describe("відключення й нагадування", () => {
  test("DELETE /profile/telegram повертає новий стан", async () => {
    const { api, fetchFn } = apiWith(() => json(200, { ...STATE, status: "not_connected", username: null }));

    expect(await api.disconnect()).toMatchObject({ status: "not_connected", username: null });
    expect(fetchFn.mock.calls[0]?.[0]).toBe("/api/profile/telegram");
    expect(fetchFn.mock.calls[0]?.[1]?.method).toBe("DELETE");
    expect((fetchFn.mock.calls[0]?.[1]?.headers as Record<string, string>)["X-CSRF-Token"]).toBe("csrf-1");
  });

  test.each([false, true])("PUT /profile/telegram/followups {enabled: %s}", async (enabled) => {
    const { api, fetchFn } = apiWith(() => json(200, { ...STATE, followups_enabled: enabled }));

    expect(await api.setFollowups(enabled)).toMatchObject({ followupsEnabled: enabled });
    const init = fetchFn.mock.calls[0]?.[1];
    expect(fetchFn.mock.calls[0]?.[0]).toBe("/api/profile/telegram/followups");
    expect(init?.method).toBe("PUT");
    expect(JSON.parse(String(init?.body))).toEqual({ enabled });
  });

  test("401 і збої обох дій", async () => {
    await expect(apiWith(() => json(401, {})).api.disconnect()).rejects.toBeInstanceOf(NotificationsUnauthorizedError);
    await expect(apiWith(() => json(500, {})).api.disconnect()).rejects.toBeInstanceOf(NotificationsUnavailableError);
    await expect(apiWith(() => json(401, {})).api.setFollowups(true)).rejects.toBeInstanceOf(NotificationsUnauthorizedError);
    await expect(apiWith(() => json(422, {})).api.setFollowups(true)).rejects.toBeInstanceOf(NotificationsUnavailableError);
  });
});
