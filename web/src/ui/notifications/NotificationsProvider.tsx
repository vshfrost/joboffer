import { createContext, use, useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import type { NotificationsProblem, StateOutcome } from "../../application/notifications";
import type { LinkCode, TelegramState } from "../../domain/notifications";
import { useNotificationsServices } from "./NotificationsServices";
import { problemText } from "./texts";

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
  const services = useNotificationsServices();
  const [state, setState] = useState<TelegramState | null>(null);
  const [problem, setProblem] = useState<NotificationsProblem | null>(null);
  const [link, setLink] = useState<LinkCode | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    void services.state().then((outcome) => {
      if (cancelled) {
        return;
      }
      if (outcome.ok) {
        setState(outcome.state);
      } else {
        setProblem(outcome.kind);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [services, attempt]);

  const reload = useCallback(() => {
    setProblem(null);
    setAttempt((current) => current + 1);
  }, []);

  const finish = useCallback((outcome: StateOutcome, again: string, unavailable: string): ActionResult => {
    if (!outcome.ok) {
      return { ok: false, message: problemText(outcome.kind, again, unavailable) };
    }
    setState(outcome.state);
    return { ok: true };
  }, []);

  const connect = useCallback(async (): Promise<ActionResult> => {
    const outcome = await services.createLinkCode();
    if (!outcome.ok) {
      return { ok: false, message: problemText(outcome.kind, "підключити Telegram", "Не вдалося створити код. Спробуй ще раз.") };
    }
    setLink(outcome.link);
    setState((current) => current && { ...current, status: "pending", expiresAt: outcome.link.expiresAt });
    return { ok: true };
  }, [services]);

  const check = useCallback(
    async () => finish(await services.state(), "перевірити підключення", "Не вдалося перевірити. Спробуй ще раз."),
    [services, finish],
  );
  const disconnect = useCallback(
    async () => finish(await services.disconnect(), "відключити Telegram", "Не вдалося відключити. Спробуй ще раз."),
    [services, finish],
  );
  const setFollowups = useCallback(
    async (enabled: boolean) => finish(await services.setFollowups(enabled), "змінити налаштування", "Не вдалося змінити налаштування. Спробуй ще раз."),
    [services, finish],
  );

  const value = useMemo<NotificationsContextValue>(() => {
    const load: TelegramLoad = state !== null ? { status: "ready", state } : problem !== null ? { status: "error", problem } : { status: "loading" };
    return { load, reload, link, connect, check, disconnect, setFollowups };
  }, [state, problem, link, reload, connect, check, disconnect, setFollowups]);

  return <NotificationsContext value={value}>{children}</NotificationsContext>;
}

export function useNotifications(): NotificationsContextValue {
  const value = use(NotificationsContext);
  if (value === null) {
    throw new Error("Сповіщення потребують NotificationsProvider");
  }
  return value;
}
