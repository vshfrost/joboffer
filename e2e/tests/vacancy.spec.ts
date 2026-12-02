import { expect, test, type Page } from "@playwright/test";

import { createUser } from "../support/stack";
import { signIn } from "../support/ui";

// Форма пошуку перемонтовується після оновлення URL (key={filters.query}) і скидає чернетку,
// тож наступне введення можна робити лише після відповіді списку на цей запит.
async function searchFor(page: Page, query: string) {
  await page.getByRole("searchbox").fill(query);
  await Promise.all([
    page.waitForResponse((r) => r.url().includes("/jobs?") && new URL(r.url()).searchParams.get("query") === query),
    page.getByRole("button", { name: "Знайти" }).click(),
  ]);
}

const TEXT = "Шукаємо Senior Python-розробника на віддалену роботу. Потрібні Python, FastAPI і PostgreSQL.";

test("вакансія: додаєш у формі, бачиш у списку, відкриваєш і знаходиш пошуком", async ({ page }) => {
  await signIn(page, createUser("vacancy"));

  await page.getByRole("link", { name: "Додати вакансію" }).click();
  await expect(page).toHaveURL(/\/vacancies\/new$/);

  await page.getByRole("button", { name: "Додати" }).click();
  await expect(page.getByText("Встав текст опису вакансії.")).toBeVisible();
  await expect(page).toHaveURL(/\/vacancies\/new$/);

  await page.getByLabel("Текст опису").fill(TEXT);
  await page.getByLabel("Назва", { exact: true }).fill("Senior Python Developer");
  await page.getByLabel("Компанія").fill("Ріфт Лабс");
  await page.getByRole("button", { name: "Додати" }).click();

  await expect(page).toHaveURL(/\/vacancies\/\d+$/);
  await expect(page.getByRole("heading", { name: "Senior Python Developer" })).toBeVisible();
  await expect(page.getByText("Ріфт Лабс").first()).toBeVisible();

  await expect(page.getByText(TEXT)).toBeVisible();

  await page.getByRole("link", { name: "Усі вакансії" }).click();
  await expect(page).toHaveURL(/\/vacancies/);
  const row = page.getByRole("link", { name: /Senior Python Developer/ });
  await expect(row).toBeVisible();
  await expect(page.getByText("Показано 1 вакансію")).toBeVisible();

  await searchFor(page, "Ріфт");
  await expect(row).toBeVisible();
  await searchFor(page, "немає-такої-вакансії");
  await expect(row).toBeHidden();

  await page.getByRole("searchbox").fill("");
  await page.getByRole("button", { name: "Знайти" }).click();
  await row.click();
  await expect(page).toHaveURL(/\/vacancies\/\d+/);
});
