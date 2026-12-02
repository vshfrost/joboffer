import { afterEach, describe, expect, test, vi } from "vitest";

import type { SourcesApi } from "../ports/sourcesApi";
import { createSourcesServices } from "./sources";

afterEach(() => {
  vi.restoreAllMocks();
});

/** Порт, у якого кожен метод кидає `error` (або віддає значення). */
function failing(error: unknown): SourcesApi {
  const fail = () => Promise.reject(error);
  return { overview: fail, add: fail, setEnabled: fail, remove: fail, requestRefresh: fail, filtered: fail, dismiss: fail };
}

describe("проблеми", () => {
  test("невідома помилка не ковтається", async () => {
    const services = createSourcesServices(failing(new TypeError("баг")));

    await expect(services.overview()).rejects.toThrow("баг");
    await expect(services.add({ kind: "feed", source: "dou", query: "q" })).rejects.toThrow("баг");
    await expect(services.setEnabled("feed", "f", true)).rejects.toThrow("баг");
    await expect(services.remove("feed", "f")).rejects.toThrow("баг");
    await expect(services.requestRefresh()).rejects.toThrow("баг");
    await expect(services.filtered()).rejects.toThrow("баг");
    await expect(services.dismiss([1])).rejects.toThrow("баг");
  });

});
