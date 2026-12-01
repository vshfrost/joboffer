import { expect, type Page } from "@playwright/test";

import type { TestUser } from "./stack";

/** Вхід через форму `/login`, як це робить користувач. */
export async function signIn(page: Page, user: TestUser): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Пароль").fill(user.password);
  await page.getByRole("button", { name: "Увійти" }).click();
  await expect(page).toHaveURL(/\/vacancies$/);
}

/** Картинка справді завантажилась (а не підмінена SPA-фолбеком `index.html`, як буває без статики бренду в образі web). */
export async function expectImageLoaded(page: Page, src: string): Promise<void> {
  const image = page.locator(`img[src="${src}"]`).first();
  await expect(image).toBeVisible();
  await expect.poll(() => image.evaluate((element) => (element as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
}

/** Файл віддано як SVG, а не SPA-фолбеком `index.html` (так буває, коли статика не потрапила в образ web). */
export async function expectSvgServed(page: Page, path: string): Promise<void> {
  const response = await page.request.get(path);
  expect(response.status()).toBe(200);
  expect(response.headers()["content-type"]).toContain("image/svg+xml");
  expect(await response.text()).toContain("<svg");
}
