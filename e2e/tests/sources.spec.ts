import { expect, test } from "@playwright/test";

import { createUser } from "../support/stack";
import { signIn } from "../support/ui";

const QUERY = "category=Python&remote";
const SOURCE = `DOU · ${QUERY}`;

test("джерела: додаєш RSS-стрічку, вимикаєш і вмикаєш, просиш оновлення, видаляєш", async ({ page }) => {
  await signIn(page, createUser("sources"));

  await page.getByRole("link", { name: "Джерела", exact: true }).click();
  await expect(page).toHaveURL(/\/sources$/);
  await expect(page.getByText("Джерел поки немає")).toBeVisible();

  await page.getByRole("link", { name: "Додати джерело" }).first().click();
  await page.getByRole("tab", { name: "RSS-стрічка" }).click();
  await page.getByLabel("Параметри запиту").fill("не коректно");
  await page.getByRole("button", { name: "Додати стрічку" }).click();
  await expect(page.getByText("Параметри стрічки — name=value через &, без пробілів (напр. category=Python&remote).")).toBeVisible();
  await expect(page).toHaveURL(/\/sources\/new/);

  await page.getByLabel("Параметри запиту").fill(QUERY);
  await page.getByRole("button", { name: "Додати стрічку" }).click();
  await expect(page.getByText("Джерело додано. Перший прогін ще не виконувався.")).toBeVisible();
  await expect(page.getByRole("tab", { name: "RSS-стрічки · 1" })).toBeVisible();
  await expect(page.getByRole("button", { name: SOURCE })).toBeVisible();

  await page.reload();
  await expect(page.getByRole("button", { name: SOURCE })).toBeVisible();
  // Єдине джерело розгорнуте одразу: кнопки керування під рукою.
  await expect(page.getByRole("button", { name: SOURCE })).toHaveAttribute("aria-expanded", "true");

  await page.getByRole("button", { name: "Вимкнути" }).click();
  await expect(page.getByText(`${SOURCE} вимкнено.`)).toBeVisible();
  await expect(page.getByRole("cell", { name: "Вимкнено", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Увімкнути" }).click();
  await expect(page.getByRole("button", { name: "Вимкнути" })).toBeVisible();

  await page.getByRole("button", { name: "Оновити зараз" }).click();
  await expect(page.getByText("Запит у черзі · очікує серверного прогону")).toBeVisible();
  await expect(page.getByText("1/2 ручних запитів за 30 хв")).toBeVisible();

  await page.getByRole("button", { name: "Видалити" }).click();
  await page.getByRole("button", { name: "Так, видалити" }).click();
  await expect(page.getByText("Джерел поки немає")).toBeVisible();
  await page.reload();
  await expect(page.getByText("Джерел поки немає")).toBeVisible();
});
