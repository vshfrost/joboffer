import { NotificationsUnavailableError } from "../domain/notificationsErrors";
import type { NotificationsApi } from "../ports/notificationsApi";
import type { ApiClient } from "./apiClient";

export function createHttpNotificationsApi(client: ApiClient): NotificationsApi {
  void client;
  const unused = () => Promise.reject(new NotificationsUnavailableError("не реалізовано"));
  return { state: unused, createLinkCode: unused, disconnect: unused, setFollowups: unused };
}
