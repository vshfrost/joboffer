import { createContext, use, type ReactNode } from "react";

import type { NotificationsServices } from "../../application/notifications";

const NotificationsContext = createContext<NotificationsServices | null>(null);

export function NotificationsServicesProvider({ services, children }: { services: NotificationsServices; children: ReactNode }) {
  return <NotificationsContext value={services}>{children}</NotificationsContext>;
}

export function useNotificationsServices(): NotificationsServices {
  const services = use(NotificationsContext);
  if (services === null) {
    throw new Error("Сповіщення потребують NotificationsServicesProvider");
  }
  return services;
}
