import type { LinkCode, TelegramState } from "../domain/notifications";
import {
  NotificationsNotConfiguredError,
  NotificationsUnauthorizedError,
} from "../domain/notificationsErrors";
import type { NotificationsApi } from "../ports/notificationsApi";

export type NotificationsProblem = "unauthorized" | "unavailable" | "not-configured";

export type StateOutcome = { ok: true; state: TelegramState } | { ok: false; kind: NotificationsProblem };
export type LinkCodeOutcome = { ok: true; link: LinkCode } | { ok: false; kind: NotificationsProblem };

export interface NotificationsServices {
  state(): Promise<StateOutcome>;
  createLinkCode(): Promise<LinkCodeOutcome>;
  disconnect(): Promise<StateOutcome>;
  setFollowups(enabled: boolean): Promise<StateOutcome>;
}

function problemOf(error: unknown): NotificationsProblem {
  if (error instanceof NotificationsUnauthorizedError) {
    return "unauthorized";
  }
  if (error instanceof NotificationsNotConfiguredError) {
    return "not-configured";
  }
  // Адаптер кидає лише три причини; будь-що інше для користувача — теж «недоступно».
  return "unavailable";
}

export function createNotificationsServices(api: NotificationsApi): NotificationsServices {
  async function stateOutcome(run: () => Promise<TelegramState>): Promise<StateOutcome> {
    try {
      return { ok: true, state: await run() };
    } catch (error) {
      return { ok: false, kind: problemOf(error) };
    }
  }

  return {
    state: () => stateOutcome(() => api.state()),
    disconnect: () => stateOutcome(() => api.disconnect()),
    setFollowups: (enabled) => stateOutcome(() => api.setFollowups(enabled)),
    async createLinkCode() {
      try {
        return { ok: true, link: await api.createLinkCode() };
      } catch (error) {
        return { ok: false, kind: problemOf(error) };
      }
    },
  };
}
