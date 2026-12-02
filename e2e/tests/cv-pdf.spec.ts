import { expect, request, test } from "@playwright/test";

import { McpAgent } from "../support/mcp";
import { createUser, webUrl } from "../support/stack";
import { signIn } from "../support/ui";

const CV = {
  headline: { text: "Backend Engineer", fact_ids: [1] },
  summary: { text: "Backend developer з досвідом Python, FastAPI і PostgreSQL.", fact_ids: [1, 2] },
  sections: [
    {
      name: "Experience",
      entries: [
        {
          heading: { text: "Backend developer · Acme", fact_ids: [1] },
          meta: { text: "2020 - 2025", fact_ids: [1] },
          bullets: [{ text: "Сервіси на Python і FastAPI", fact_ids: [1] }],
        },
      ],
    },
    {
      name: "Skills",
      entries: [
        {
          heading: { text: "Мови й бази", fact_ids: [2] },
          bullets: [
            { text: "Python", fact_ids: [2] },
            { text: "FastAPI", fact_ids: [2] },
            { text: "PostgreSQL", fact_ids: [2] },
          ],
        },
      ],
    },
  ],
};

test("CV: факти підтверджує користувач, агент зберігає CV, PDF відкривається лише з сесією", async ({ browser, page }) => {
  const user = createUser("cv");
  const gate = await browser.newContext();
  const agent = await McpAgent.connect(await gate.newPage(), user);
  await gate.close();

  await agent.call("save_original_cv", { text: "Іван Тестер\nBackend developer, Acme 2020-2025. Python, FastAPI, PostgreSQL.", file_name: "cv.txt" });
  await agent.call("save_facts", {
    facts: [
      { kind: "experience", text: "Backend developer в Acme, 2020–2025: сервіси на Python і FastAPI" },
      { kind: "skill", text: "Python, FastAPI, PostgreSQL" },
    ],
  });
  await agent.call("add_job", { text: "Senior Python developer. Потрібні Python, FastAPI, PostgreSQL.", title: "Python Developer", company: "Ріфт Лабс" });
  await agent.call("save_analysis", {
    job_id: 1,
    analysis: { score: 80, summary: "Бекенд на Python", must_have: ["Python"], keywords: ["Python", "FastAPI", "PostgreSQL"] },
  });

  // Поки факти не підтверджені, CV на них не спирається.
  await expect(agent.call("save_cv", { job_id: 1, cv: CV })).rejects.toThrow(/Факти не підтверджені: #1, #2/);

  await signIn(page, user);
  await page.goto("/facts");
  await expect(page.getByText("Оригінальний CV · cv.txt")).toBeVisible();
  await expect(page.getByText("2 факти потребують перевірки")).toBeVisible();
  for (const fact of [1, 2]) {
    await page.getByRole("button", { name: `Підтвердити факт ${fact}` }).click();
    await expect(page.getByRole("button", { name: `Підтвердити факт ${fact}` })).toBeHidden();
  }
  await expect(page.getByText("Потребує перевірки", { exact: true })).toHaveCount(0);

  await page.goto("/profile/contacts");
  await page.getByLabel("Ім’я латиницею").fill("Ivan Tester");
  await page.getByLabel("Email").fill("ivan.tester@example.com");
  await page.getByRole("button", { name: "Зберегти зміни" }).click();
  await expect(page.getByText("Збережено", { exact: true })).toBeVisible();

  const check = await agent.call<{ passed: boolean }>("check_cv", { job_id: 1, cv: CV });
  expect(check.passed).toBe(true);
  const saved = await agent.call<{ document_id: number; version: number; pdf_url: string }>("save_cv", { job_id: 1, cv: CV });
  expect(saved).toMatchObject({ document_id: 1, version: 1, pdf_url: `${webUrl()}/api/documents/1/pdf` });

  await page.goto("/vacancies/1");
  await expect(page.getByText("v1 · остання")).toBeVisible();
  await expect(page.getByText("ATS: перевірку пройдено")).toBeVisible();
  const open = page.getByRole("link", { name: "CV, версія 1: відкрити PDF у новій вкладці" });
  await expect(open).toHaveAttribute("href", "/api/documents/1/pdf");

  // PDF рендерить образ app (WeasyPrint): справжній файл, а не помилка чи HTML.
  const pdf = await page.request.get("/api/documents/1/pdf");
  expect(pdf.status()).toBe(200);
  expect(pdf.headers()["content-type"]).toContain("application/pdf");
  const bytes = await pdf.body();
  expect(bytes.subarray(0, 5).toString("latin1")).toBe("%PDF-");
  expect(bytes.length).toBeGreaterThan(2000);

  const anonymous = await request.newContext({ baseURL: webUrl() });
  expect((await anonymous.get("/api/documents/1/pdf")).status()).toBe(401);
  await anonymous.dispose();
});
