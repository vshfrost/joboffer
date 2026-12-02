import { expect, test } from "@playwright/test";

import { McpAgent } from "../support/mcp";
import { webUrl, createUser } from "../support/stack";
import { expectSvgServed, signIn } from "../support/ui";

test("агент: підключається через OAuth, додає вакансію й зберігає аналіз — у вебі видно оцінку, вимоги й прогалини", async ({ browser, page }) => {
  const user = createUser("agent");

  // До підключення профіль показує картку з адресою MCP і логотипами агентів зі статики образу web.
  await signIn(page, user);
  await page.goto("/profile");
  await expect(page.getByText(`${webUrl()}/mcp`)).toBeVisible();
  for (const logo of ["claude", "claudecode", "openai", "codex"]) {
    await expectSvgServed(page, `/agents/${logo}.svg`);
  }
  await expect(page.locator("[data-agent-logo]")).not.toHaveCount(0);

  const unauthorized = await fetch(`${webUrl()}/mcp`, {
    method: "POST",
    headers: { "content-type": "application/json", accept: "application/json, text/event-stream" },
    body: "{}",
  });
  expect(unauthorized.status).toBe(401);

  // Агент входить на екрані згоди логін-гейта в окремому контексті: сесія веба йому не потрібна.
  const gate = await browser.newContext();
  const agent = await McpAgent.connect(await gate.newPage(), user);
  await gate.close();

  const added = await agent.call<{ job_id: number; duplicate: boolean }>("add_job", {
    text: "Senior Python developer, remote. Потрібні Python, FastAPI, PostgreSQL; плюсом буде Kubernetes.",
    title: "Senior Python Developer",
    company: "Ріфт Лабс",
  });
  expect(added).toEqual({ job_id: 1, duplicate: false });

  const brief = await agent.call<{ job: { untrusted_job_text: string }; rubric: string }>("prepare_analysis", { job_id: added.job_id });
  expect(brief.job.untrusted_job_text).toContain("FastAPI");
  expect(brief.rubric).toContain("Score 0–100");

  const saved = await agent.call<{ score: number; filters_passed: boolean }>("save_analysis", {
    job_id: added.job_id,
    analysis: {
      score: 82,
      summary: "Бекенд-роль на Python у віддаленій команді",
      must_have: ["Python", "PostgreSQL"],
      nice_to_have: ["Kubernetes"],
      keywords: ["Python", "FastAPI", "PostgreSQL"],
      work_mode: "remote",
      reasons: ["збігається стек Python"],
      gaps: ["Kubernetes у продакшені"],
    },
  });
  expect(saved.score).toBe(82);
  expect(saved.filters_passed).toBe(true);

  await page.goto(`/vacancies/${added.job_id}`);
  await expect(page.getByRole("heading", { name: "Senior Python Developer" })).toBeVisible();
  await expect(page.getByText("82%")).toBeVisible();
  await expect(page.getByText("Бекенд-роль на Python у віддаленій команді")).toBeVisible();
  await expect(page.getByText("Проходить фільтри профілю")).toBeVisible();
  await expect(page.getByText("збігається стек Python")).toBeVisible();

  await page.getByRole("tab", { name: /Вимоги/ }).click();
  await expect(page.getByText("PostgreSQL").first()).toBeVisible();
  await page.getByRole("tab", { name: /Прогалини/ }).click();
  await expect(page.getByText("Kubernetes у продакшені")).toBeVisible();

  // Той самий агент бачить вакансію з оцінкою в списку, який віддає веб.
  const listed = await agent.call<{ jobs: { job_id: number; score: number | null }[] }>("list_jobs");
  expect(listed.jobs).toEqual([expect.objectContaining({ job_id: 1, score: 82 })]);

  // Після підключення агента перші кроки профілю це бачать.
  await page.goto("/profile");
  await expect(page.getByRole("heading", { name: "Агента підключено" })).toBeVisible();
});
