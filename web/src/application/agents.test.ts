import { describe, expect, test, vi } from "vitest";

import type {  } from "../domain/agents";
import type { AgentsApi } from "../ports/agentsApi";
import { createAgentsServices } from "./agents";

function servicesOver(list: AgentsApi["list"]) {
  return createAgentsServices({ list: vi.fn(list) });
}

describe("load", () => {
  test("несподівана помилка не ховається", async () => {
    await expect(servicesOver(() => Promise.reject(new TypeError("помилка програмування"))).load()).rejects.toThrow("помилка програмування");
  });
});
