import { describe, expect, test } from "vitest";

import type { ReplyQuery } from "../domain/replies";
import type { RepliesApi } from "../ports/repliesApi";
import { createRepliesServices } from "./replies";

const QUERY: ReplyQuery = { queue: "matched", q: "", page: 1, perPage: 20 };

function failing(error: Error): RepliesApi {
  const fail = () => Promise.reject(error);
  return { board: fail, get: fail, preview: fail, review: fail };
}

describe("помилки", () => {
  test("незнана помилка не ковтається", async () => {
    const services = createRepliesServices(failing(new TypeError("bug")));

    await expect(services.board(QUERY)).rejects.toThrow("bug");
    await expect(services.get(1)).rejects.toThrow("bug");
    await expect(services.preview(1, "other", 1)).rejects.toThrow("bug");
    await expect(services.review(1, { type: "other", jobId: null })).rejects.toThrow("bug");
  });
});
