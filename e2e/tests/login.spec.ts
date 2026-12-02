import { expect, test } from "@playwright/test";

import { createUser } from "../support/stack";
import { expectImageLoaded } from "../support/ui";

test("вхід паролем: хибний пароль відхилено, правильний відкриває вакансії, вихід закриває сесію", async ({ page }) => {
  const user = createUser("login");

  await page.goto("/vacancies");
  await expect(page).toHaveURL(/\/login/);
  await expectImageLoaded(page, "/brand/logo.svg");

  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Пароль").fill("Хибний-пароль-1!");
  await page.getByRole("button", { name: "Увійти" }).click();
  await expect(page.getByText("Невірний email або пароль")).toBeVisible();
  await expect(page).toHaveURL(/\/login/);

  await page.getByLabel("Пароль").fill(user.password);
  await page.getByRole("button", { name: "Увійти" }).click();
  await expect(page).toHaveURL(/\/vacancies$/);
  await expect(page.getByRole("heading", { name: "Вакансії" })).toBeVisible();
  await expect(page.getByText(user.name)).toBeVisible();
  await expectImageLoaded(page, "/brand/logo.svg");

  await page.reload();
  await expect(page).toHaveURL(/\/vacancies$/);

  await page.getByRole("button", { name: "Вийти" }).click();
  await expect(page).toHaveURL(/\/login/);
  await page.goto("/vacancies");
  await expect(page).toHaveURL(/\/login/);
});
