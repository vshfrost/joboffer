import { describe, expect, test } from "vitest";

import type { MailQuery } from "../domain/mail";
import type { MailApi } from "../ports/mailApi";
import { createMailServices } from "./mail";

const QUERY: MailQuery = { q: "", kind: "", page: 1, perPage: 20 };

function failing(error: unknown): MailApi {
  const fail = () => Promise.reject(error);
  return { list: fail, get: fail, settings: fail, requestSync: fail, rotate: fail };
}

describe("проблеми, спільні для всіх операцій", () => {
  test("несподівана помилка не ковтається", async () => {
    await expect(createMailServices(failing(new TypeError("баг"))).list(QUERY)).rejects.toThrow("баг");
  });
});
