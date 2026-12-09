import type { LinkCode, TelegramState } from "../domain/notifications";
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

export function createNotificationsServices(api: NotificationsApi): NotificationsServices {
  void api;
  const unused = () => Promise.resolve({ ok: false, kind: "unavailable" } as const);
  return { state: unused, createLinkCode: unused, disconnect: unused, setFollowups: unused };
}
