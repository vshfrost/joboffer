import { describe, expect, test, vi } from "vitest";

import {
  DocumentsForbiddenError,
  DocumentsNotFoundError,
  DocumentsUnauthorizedError,
  DocumentsUnavailableError,
} from "../domain/documentsErrors";
import { createApiClient } from "./apiClient";
import { createHttpDocumentsApi } from "./httpDocumentsApi";

const LINT = {
  passed: false,
  pages: 3,
  issues: [{ code: "pages", message: "3 сторінок, а можна до 2 — скороти." }],
  keywords: { covered: ["Python"], missing: ["Kafka", "Go"], percent: 33 },
};
const ITEM = {
  document_id: 3,
  job_id: 7,
  kind: "cv",
  version: 2,
  created_at: "2026-10-22T09:40:00Z",
  file_name: "Alex_Example_CV.pdf",
  pdf_available: true,
  photo_id: null,
  lint: LINT,
};

/** Межа — fetch: відповідь або збій мережі. */
function apiWith(respond: (input: string, init: RequestInit | undefined) => Response | Promise<Response>) {
  const fetchFn = vi.fn<typeof fetch>((input, init) => Promise.resolve(respond(String(input), init)));
  return { api: createHttpDocumentsApi(createApiClient(fetchFn, "/api"), "/api"), fetchFn };
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const listing = (items: unknown[]) => json(200, { items });

describe("список версій", () => {
  test("порожній список", async () => {
    const { api } = apiWith(() => listing([]));

    expect(await api.list(7)).toEqual([]);
  });

  test("версія без звіту: lint = null, а не нулі", async () => {
    const { api } = apiWith(() => listing([{ ...ITEM, lint: null }]));

    expect((await api.list(7))[0]?.lint).toBeNull();
  });

  test("звіт без покриття ключових слів: keywords = null", async () => {
    const { api } = apiWith(() => listing([{ ...ITEM, lint: { ...LINT, keywords: null } }]));

    expect((await api.list(7))[0]?.lint?.keywords).toBeNull();
  });

  test("PDF версії недоступний", async () => {
    const { api } = apiWith(() => listing([{ ...ITEM, pdf_available: false }]));

    expect((await api.list(7))[0]?.pdfAvailable).toBe(false);
  });

  test.each([
    [401, DocumentsUnauthorizedError],
    [403, DocumentsForbiddenError],
    [404, DocumentsNotFoundError],
    [500, DocumentsUnavailableError],
    [502, DocumentsUnavailableError],
  ])("відповідь %i → %o", async (status, error) => {
    const { api } = apiWith(() => json(status, { code: "x", message: "y", field_errors: [] }));

    await expect(api.list(7)).rejects.toBeInstanceOf(error);
  });

  test("мережа недоступна", async () => {
    const fetchFn = vi.fn<typeof fetch>(() => Promise.reject(new TypeError("offline")));
    const api = createHttpDocumentsApi(createApiClient(fetchFn, "/api"), "/api");

    await expect(api.list(7)).rejects.toBeInstanceOf(DocumentsUnavailableError);
  });

  test.each([
    ["немає items", {}],
    ["items не масив", { items: "x" }],
    ["елемент не обʼєкт", { items: [1] }],
    ["document_id не ціле", { items: [{ ...ITEM, document_id: "3" }] }],
    ["невідомий kind", { items: [{ ...ITEM, kind: "pdf" }] }],
    ["created_at не рядок", { items: [{ ...ITEM, created_at: 5 }] }],
    ["pdf_available не булеве", { items: [{ ...ITEM, pdf_available: "yes" }] }],
    ["photo_id не ціле", { items: [{ ...ITEM, photo_id: "4" }] }],
    ["photo_id відсутній", { items: [{ ...ITEM, photo_id: undefined }] }],
    ["lint не обʼєкт", { items: [{ ...ITEM, lint: "ok" }] }],
    ["passed не булеве", { items: [{ ...ITEM, lint: { ...LINT, passed: "yes" } }] }],
    ["issues не масив", { items: [{ ...ITEM, lint: { ...LINT, issues: "x" } }] }],
    ["issue без message", { items: [{ ...ITEM, lint: { ...LINT, issues: [{ code: "pages" }] } }] }],
    ["issue не обʼєкт", { items: [{ ...ITEM, lint: { ...LINT, issues: ["x"] } }] }],
    ["keywords не обʼєкт", { items: [{ ...ITEM, lint: { ...LINT, keywords: "x" } }] }],
    ["covered не масив рядків", { items: [{ ...ITEM, lint: { ...LINT, keywords: { covered: [1], missing: [], percent: 0 } } }] }],
    ["percent не ціле", { items: [{ ...ITEM, lint: { ...LINT, keywords: { covered: [], missing: [], percent: "5" } } }] }],
  ])("не за контрактом: %s → недоступно", async (_, body) => {
    const { api } = apiWith(() => json(200, body));

    await expect(api.list(7)).rejects.toBeInstanceOf(DocumentsUnavailableError);
  });

  test("збій не з Error — теж «недоступно»", async () => {
    const client = { request: () => Promise.reject("boom"), setCsrfToken: () => {} };
    const api = createHttpDocumentsApi(client, "/api");

    await expect(api.list(7)).rejects.toThrow("Мережа недоступна");
  });

  test("тіло не JSON", async () => {
    const { api } = apiWith(() => new Response("<html>", { status: 200 }));

    await expect(api.list(7)).rejects.toBeInstanceOf(DocumentsUnavailableError);
  });
});
