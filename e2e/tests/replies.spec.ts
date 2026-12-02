import { expect, test } from "@playwright/test";

import { McpAgent } from "../support/mcp";
import { createUser, sql } from "../support/stack";
import { signIn } from "../support/ui";

const SUBJECT = "Ваша заявка: Backend Engineer";

test("відповіді: подача, лист компанії в черзі, розбір змінює статус подачі", async ({ browser, page }) => {
  const user = createUser("replies");
  const gate = await browser.newContext();
  const agent = await McpAgent.connect(await gate.newPage(), user);
  await gate.close();
  await agent.call("add_job", { text: "Backend engineer, Python", title: "Backend Engineer", company: "Ріфт Лабс" });
  await agent.call("save_analysis", { job_id: 1, analysis: { score: 70, summary: "Бекенд-роль" } });

  await signIn(page, user);
  await page.goto("/replies");
  await expect(page.getByText("У цій черзі все розібрано")).toBeVisible();

  await page.goto("/vacancies/1");
  await page.getByRole("region", { name: "Подача" }).getByText("Подача", { exact: true }).click();
  await page.getByRole("button", { name: "Я подався" }).click();
  await page.getByLabel("Канал").selectOption({ label: "ATS або сайт компанії" });
  await page.getByRole("button", { name: "Зберегти подачу" }).click();
  await expect(page.getByText("Подачу збережено. Заявку роботодавцю не надсилали.")).toBeVisible();

  // Листи в стек приходять із Gmail (mailsync), якого в E2E нема: кладемо готовий розібраний лист у БД.
  sql(`insert into mail_messages (user_id, gmail_id, from_address, from_name, to_addresses, subject, received_at, category, sender_auth, untrusted_text, attachments)
       select id, 'e2e-' || gen_random_uuid(), 'hr@rift.example', 'HR Ріфт Лабс', array['inbox@example.com'], '${SUBJECT}', now(), 'company', 'verified',
              'Дякуємо за інтерес, але ми обрали іншого кандидата.', '[]'::jsonb from users where email = '${user.email}'`);
  sql(`insert into job_replies (user_id, mail_id, job_id, confidence, matched_by, suggested_type)
       select m.user_id, m.id, j.id, 'high', 'domain', 'rejection'
       from mail_messages m join users u on u.id = m.user_id join jobs j on j.user_id = u.id and j.job_number = 1
       where u.email = '${user.email}'`);

  await page.goto("/replies");
  await expect(page.getByRole("tab", { name: "До розбору · 1" })).toBeVisible();
  await page.getByRole("button", { name: new RegExp(SUBJECT) }).click();
  const details = page.getByRole("article", { name: "Деталі відповіді" });
  await expect(details.getByText("Дякуємо за інтерес, але ми обрали іншого кандидата.")).toBeVisible();
  await expect(details.getByRole("region", { name: "Зіставлення" }).getByText("#1 · Ріфт Лабс — Backend Engineer")).toBeVisible();
  await expect(details.getByLabel("Тип відповіді")).toHaveValue("rejection");
  await expect(details.getByText("Статус подачі: Подано → Відмова.")).toBeVisible();

  await details.getByRole("button", { name: "Підтвердити розбір" }).click();
  await page.getByRole("alertdialog", { name: "Позначити відповідь як відмову?" }).getByRole("button", { name: "Так, це відмова" }).click();
  await expect(page.getByRole("tab", { name: "До розбору · 0" })).toBeVisible();
  await page.getByRole("tab", { name: "Розібрані · 1" }).click();
  await expect(page.getByRole("button", { name: new RegExp(SUBJECT) })).toBeVisible();

  await page.goto("/vacancies/1");
  await expect(page.getByRole("region", { name: "Подача" }).getByText("Відмова").first()).toBeVisible();
});
