import { describe, expect, test, vi } from "vitest";

import type { PromptsApi } from "../ports/promptsApi";
import { createPromptsServices } from "./prompts";

function servicesOver(load: PromptsApi["load"]) {
  return createPromptsServices({ load: vi.fn(load) });
}

describe("load", () => {
  test("несподівана помилка не ховається", async () => {
    await expect(servicesOver(() => Promise.reject(new TypeError("помилка програмування"))).load()).rejects.toThrow("помилка програмування");
  });
});
