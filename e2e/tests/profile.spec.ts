import { expect, test } from "@playwright/test";

import { createUser } from "../support/stack";
import { signIn } from "../support/ui";

test("профіль: локації й формати зберігаються, контакти потрапляють в огляд, зміни переживають перезавантаження", async ({ page }) => {
  await signIn(page, createUser("profile"));

  await page.goto("/profile");
  await expect(page.getByText("Локації ще не додано")).toBeVisible();
  await page.getByRole("link", { name: "Керувати локаціями" }).click();
  await expect(page).toHaveURL(/\/profile\/locations$/);

  const general = page.getByRole("group", { name: "Загальні формати" });
  await general.getByLabel("Remote").check();
  await general.getByLabel("Hybrid").check();
  await page.getByRole("button", { name: "Додати локацію" }).click();
  await page.getByLabel("Місце").fill("Мадрид");
  await page.getByLabel("Синоніми").fill("Madrid");
  await page.getByRole("button", { name: "Зберегти зміни" }).click();
  await expect(page.getByText("Для місця «Мадрид» обери хоч один формат: remote, hybrid чи onsite.")).toBeVisible();

  const placeModes = page.getByRole("group", { name: "Формати місця" });
  await placeModes.getByLabel("Remote").check();
  await page.getByRole("button", { name: "Зберегти зміни" }).click();
  await expect(page.getByText("Збережено", { exact: true })).toBeVisible();

  await page.reload();
  await expect(page.getByLabel("Місце")).toHaveValue("Мадрид");
  await expect(page.getByLabel("Синоніми")).toHaveValue("Madrid");
  await expect(page.getByRole("group", { name: "Загальні формати" }).getByLabel("Hybrid")).toBeChecked();
  await expect(page.getByRole("group", { name: "Загальні формати" }).getByLabel("Офіс")).not.toBeChecked();
  await expect(page.getByRole("group", { name: "Формати місця" }).getByLabel("Remote")).toBeChecked();

  await page.goto("/profile/contacts");
  await page.getByLabel("Ім’я латиницею").fill("Ivan Tester");
  await page.getByLabel("Місто").fill("Madrid");
  await page.getByRole("button", { name: "Зберегти зміни" }).click();
  await expect(page.getByText("Збережено", { exact: true })).toBeVisible();

  await page.goto("/profile");
  await expect(page.getByText("Мадрид").first()).toBeVisible();
  await expect(page.getByText("Ivan Tester").first()).toBeVisible();
  await expect(page.getByText("Локації ще не додано")).toBeHidden();
});
