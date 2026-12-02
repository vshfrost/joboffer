import { describe, expect, test, vi } from "vitest";

import { PrepNotFoundError, PrepUnauthorizedError, PrepUnavailableError, PrepValidationError } from "../domain/prepErrors";
import type { PrepApi } from "../ports/prepApi";
import { createApiClient } from "./apiClient";
import { createHttpPrepApi } from "./httpPrepApi";

const JOB = { job_id: 24, title: "Senior Backend Engineer", company: "Northstar", score: 86, gap: "Потрібна практика DDD." };
const ROW = {
  topic_id: 7,
  slug: "ddd-symfony",
  title: "DDD у Symfony",
  kind: "tech",
  summary: "Межі агрегатів.",
  status: "practicing",
  percent: 40,
  steps_done: 2,
  steps_total: 5,
  minutes_left: 180,
  deadline: "2026-11-03",
  priority: 165,
  jobs: [JOB],
  quiz: { total: 10, due: 4 },
};
const STEP = {
  step_id: 31,
  position: 1,
  kind: "learn",
  title: "Межі контекстів",
  minutes: 45,
  details: "Опиши bounded contexts.",
  resources: [{ title: "Bounded Context", url: "https://martinfowler.com/bliki/BoundedContext.html" }],
  done_at: "2026-10-25T08:00:00Z",
  done_on: "2026-10-25",
  note: "Склав карту контекстів.",
};
const PENDING = { ...STEP, step_id: 32, position: 2, kind: "check", resources: [], done_at: null, done_on: null, note: "" };
const TOPIC = { ...ROW, next_step_id: 32, steps: [STEP, PENDING] };

/** Межа — fetch: відповідь або збій мережі. */
function apiWith(respond: (input: string, init: RequestInit | undefined) => Response | Promise<Response>) {
  const fetchFn = vi.fn<typeof fetch>((input, init) => Promise.resolve(respond(String(input), init)));
  const client = createApiClient(fetchFn, "/api");
  client.setCsrfToken("csrf-1");
  return { api: createHttpPrepApi(client), fetchFn };
}

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("реєстр тем", () => {
  test("тема без дедлайну, а вакансія без назви й компанії зберігають null", async () => {
    const row = { ...ROW, deadline: null, jobs: [{ ...JOB, title: null, company: null }] };
    const { api } = apiWith(() => json(200, { topics: [row], quiz: { total: 0, due: 0 } }));

    const [topic] = (await api.topics()).topics;

    expect(topic?.deadline).toBeNull();
    expect(topic?.jobs[0]).toMatchObject({ title: null, company: null });
  });
});

describe("тема", () => {
  test("усі кроки виконано — next_step_id null", async () => {
    const { api } = apiWith(() => json(200, { ...TOPIC, next_step_id: null }));

    expect((await api.topic(7)).nextStepId).toBeNull();
  });

  test("теми нема чи вона чужа (404) — PrepNotFoundError", async () => {
    const { api } = apiWith(() => json(404, { code: "not_found", message: "Не знайдено", field_errors: [], correlation_id: "x" }));

    await expect(api.topic(99)).rejects.toBeInstanceOf(PrepNotFoundError);
  });
});

describe("«виконано» з нотаткою", () => {
  test("нотатка задовга (422) — PrepValidationError із текстом біля поля note", async () => {
    const field_errors = [{ field: "note", message: "Нотатка — до 2000 символів." }];
    const { api } = apiWith(() => json(422, { code: "invalid_value", message: "Нотатка задовга.", field_errors, correlation_id: "x" }));

    const error = await api.completeStep(32, "x").catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(PrepValidationError);
    expect((error as PrepValidationError).message).toBe("Нотатка задовга.");
    expect((error as PrepValidationError).fieldErrors).toEqual({ note: "Нотатка — до 2000 символів." });
  });

  test("422 без повідомлення дає загальний текст, а перший текст поля переважає", async () => {
    const field_errors = [
      { field: "note", message: "Перший." },
      { field: "note", message: "Другий." },
    ];
    const { api } = apiWith(() => json(422, { code: "invalid_value", field_errors }));

    const error = (await api.completeStep(32, "x").catch((caught: unknown) => caught)) as PrepValidationError;

    expect(error.message).toBe("Нотатка не пройшла перевірку");
    expect(error.fieldErrors).toEqual({ note: "Перший." });
  });

  test.each([
    ["без field_errors", { code: "invalid_request", message: "Крива форма." }],
    ["порожні field_errors", { code: "invalid_request", message: "Крива форма.", field_errors: [] }],
    ["крива помилка поля", { code: "invalid_request", message: "Крива форма.", field_errors: [{ field: "note" }] }],
    ["помилка поля — не обʼєкт", { code: "invalid_request", message: "Крива форма.", field_errors: ["note"] }],
    ["тіло — не обʼєкт", "Крива форма."],
  ])("422, у якому %s, — збій контракту, а не помилка поля", async (_name, body) => {
    const { api } = apiWith(() => json(422, body));

    await expect(api.completeStep(32, "x")).rejects.toBeInstanceOf(PrepUnavailableError);
  });

  test("кроку нема (404) — PrepNotFoundError", async () => {
    const { api } = apiWith(() => json(404, { code: "not_found" }));

    await expect(api.completeStep(99, "")).rejects.toBeInstanceOf(PrepNotFoundError);
  });
});

describe("«тема готова»", () => {
  test("теми нема (404) — PrepNotFoundError", async () => {
    const { api } = apiWith(() => json(404, { code: "not_found" }));

    await expect(api.setReady(99, false)).rejects.toBeInstanceOf(PrepNotFoundError);
  });
});

describe("підготовка до вакансії і пакет до інтерв'ю (для блоків вакансії)", () => {
  test("без тем готовність null — не нуль", async () => {
    const { api } = apiWith(() => json(200, { readiness: null, topics: [] }));

    expect(await api.jobPrep(24)).toEqual({ readiness: null, topics: [] });
  });

  test("вакансії нема (404) — PrepNotFoundError", async () => {
    const { api } = apiWith(() => json(404, { code: "not_found" }));

    await expect(api.jobPrep(99)).rejects.toBeInstanceOf(PrepNotFoundError);
  });

  test("пакета нема (404) — PrepNotFoundError", async () => {
    const { api } = apiWith(() => json(404, { code: "not_found" }));

    await expect(api.interviewKit(24)).rejects.toBeInstanceOf(PrepNotFoundError);
  });
});

describe("збої", () => {
  const CALLS: [string, (api: PrepApi) => Promise<unknown>][] = [
    ["topics", (api) => api.topics()],
    ["topic", (api) => api.topic(7)],
    ["completeStep", (api) => api.completeStep(32, "")],
    ["setReady", (api) => api.setReady(7, true)],
    ["jobPrep", (api) => api.jobPrep(24)],
    ["interviewKit", (api) => api.interviewKit(24)],
  ];

  test.each(CALLS)("%s: без сесії (401) — PrepUnauthorizedError", async (_name, call) => {
    const { api } = apiWith(() => json(401, { code: "not_authenticated" }));

    await expect(call(api)).rejects.toBeInstanceOf(PrepUnauthorizedError);
  });

  test.each(CALLS)("%s: помилка сервера (500) — PrepUnavailableError", async (_name, call) => {
    const { api } = apiWith(() => json(500, { code: "internal" }));

    await expect(call(api)).rejects.toBeInstanceOf(PrepUnavailableError);
  });

  test.each(CALLS)("%s: збій мережі — PrepUnavailableError", async (_name, call) => {
    const { api } = apiWith(() => Promise.reject(new TypeError("network")));

    await expect(call(api)).rejects.toBeInstanceOf(PrepUnavailableError);
  });

  test("реєстр: 404 — не «нема», а збій (реєстр завжди існує)", async () => {
    const { api } = apiWith(() => json(404, { code: "not_found" }));

    await expect(api.topics()).rejects.toBeInstanceOf(PrepUnavailableError);
  });
});

describe("відповідь не за контрактом — PrepUnavailableError", () => {

  test("відповідь без JSON-тіла — теж збій контракту", async () => {
    const { api } = apiWith(() => new Response("<html>", { status: 200 }));

    await expect(api.topic(7)).rejects.toBeInstanceOf(PrepUnavailableError);
  });
});
