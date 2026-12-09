import type { NotificationsProblem } from "../../application/notifications";

export const NOT_CONFIGURED = "Бот ще не налаштований";

/** Текст проблеми операції: `again` — що користувач зможе після нового входу, `unavailable` — загальний збій. */
export function problemText(problem: NotificationsProblem, again: string, unavailable: string): string {
  if (problem === "unauthorized") {
    return `Сесія завершилась. Увійди знову, щоб ${again}.`;
  }
  return problem === "not-configured" ? NOT_CONFIGURED : unavailable;
}
