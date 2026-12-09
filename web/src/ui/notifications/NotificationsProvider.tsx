import { createContext, use, type ReactNode } from "react";

import type { NotificationsProblem } from "../../application/notifications";
import type { LinkCode, TelegramState } from "../../domain/notifications";

export type TelegramLoad = { status: "loading" } | { status: "error"; problem: NotificationsProblem } | { status: "ready"; state: TelegramState };

/** Результат дії: `message` — готовий текст для показу біля кнопки. */
export type ActionResult = { ok: true } | { ok: false; message: string };

interface NotificationsContextValue {
  load: TelegramLoad;
  reload(): void;
  /** Код, створений у цьому візиті: сервер віддає його лише раз, після перезавантаження сторінки його нема. */
  link: LinkCode | null;
  /** Створює новий код і переводить стан у «очікуємо». */
  connect(): Promise<ActionResult>;
  /** Перечитує стан із сервера («Перевірити»). */
  check(): Promise<ActionResult>;
  disconnect(): Promise<ActionResult>;
  setFollowups(enabled: boolean): Promise<ActionResult>;
}

const NotificationsContext = createContext<NotificationsContextValue | null>(null);

/** Стан Telegram на час візиту в профіль: картка огляду й розділ «Сповіщення» ділять його. */
export function NotificationsProvider({ children }: { children: ReactNode }) {
  const idle = () => Promise.resolve<ActionResult>({ ok: true });
  const value: NotificationsContextValue = {
    load: { status: "loading" },
    reload: () => undefined,
    link: null,
    connect: idle,
    check: idle,
    disconnect: idle,
    setFollowups: idle,
  };
  return <NotificationsContext value={value}>{children}</NotificationsContext>;
}

export function useNotifications(): NotificationsContextValue {
  const value = use(NotificationsContext);
  if (value === null) {
    throw new Error("Сповіщення потребують NotificationsProvider");
  }
  return value;
}
