import { describe, expect, test } from "vitest";

import type { Application } from "../domain/applications";
import type { ApplicationsApi } from "../ports/applicationsApi";
import { createApplicationsServices } from "./applications";

const APPLICATION: Application = {
  jobId: 7,
  status: "applied",
  appliedOn: "2026-10-22",
  channel: "email",
  ats: null,
  companyDomains: [],
  companyEmails: [],
  statusChangedAt: "2026-10-22T09:00:00Z",
  allowedTransitions: ["replied", "interview", "offer", "rejected", "withdrawn"],
};
const INPUT = { channel: "email", appliedOn: "2026-10-22", ats: "", companyDomains: [], companyEmails: [] };

function services(overrides: Partial<ApplicationsApi>) {
  const api: ApplicationsApi = {
    get: () => Promise.resolve(APPLICATION),
    save: () => Promise.resolve(APPLICATION),
    setStatus: () => Promise.resolve(APPLICATION),
    ...overrides,
  };
  return createApplicationsServices(api);
}

const failing = (error: Error) => () => Promise.reject(error);

describe("load", () => {
  test("невідома помилка не ковтається", async () => {
    await expect(services({ get: failing(new TypeError("bug")) }).load(7)).rejects.toThrow("bug");
  });
});

describe.each([
  ["save", (s: ReturnType<typeof services>) => s.save(7, INPUT), "save" as const],
  ["move", (s: ReturnType<typeof services>) => s.move(7, "replied"), "setStatus" as const],
])("%s", (_name, run, method) => {
  test("невідома помилка не ковтається", async () => {
    await expect(run(services({ [method]: failing(new TypeError("bug")) }))).rejects.toThrow("bug");
  });
});
