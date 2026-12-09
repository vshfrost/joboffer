/** Захисні перевірки провайдерів сповіщень. */
import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { NotificationsProvider, useNotifications } from "./NotificationsProvider";
import { NotificationsServicesProvider, useNotificationsServices } from "./NotificationsServices";

// React друкує кинуту помилку хука в console.error: тут вона очікувана.
beforeEach(() => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});
afterEach(() => {
  vi.restoreAllMocks();
});

test("useNotificationsServices без провайдера", () => {
  expect(() => renderHook(() => useNotificationsServices())).toThrow("Сповіщення потребують NotificationsServicesProvider");
});

test("useNotifications без провайдера", () => {
  const unused = () => Promise.reject(new Error("не очікувано"));
  const services = { state: unused, createLinkCode: unused, disconnect: unused, setFollowups: unused };

  expect(() =>
    renderHook(() => useNotifications(), { wrapper: ({ children }) => <NotificationsServicesProvider services={services}>{children}</NotificationsServicesProvider> }),
  ).toThrow("Сповіщення потребують NotificationsProvider");
});

test("провайдер без сервісів теж не працює", () => {
  expect(() => renderHook(() => useNotifications(), { wrapper: ({ children }) => <NotificationsProvider>{children}</NotificationsProvider> })).toThrow(
    "Сповіщення потребують NotificationsServicesProvider",
  );
});
