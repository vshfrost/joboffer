import { describe, expect, test } from "vitest";

import type {  } from "../domain/prep";
import type { PrepApi } from "../ports/prepApi";
import { createPrepServices, type PrepServices } from "./prep";

/** Порт, у якого кожен метод кидає `error`. */
function failing(error: unknown): PrepApi {
  const fail = () => Promise.reject(error);
  return { topics: fail, topic: fail, completeStep: fail, setReady: fail, jobPrep: fail, interviewKit: fail };
}

const CALLS: [string, (services: PrepServices) => Promise<{ ok: boolean }>][] = [
  ["topics", (services) => services.topics()],
  ["topic", (services) => services.topic(7)],
  ["completeStep", (services) => services.completeStep(31, "")],
  ["setReady", (services) => services.setReady(7, true)],
  ["jobPrep", (services) => services.jobPrep(24)],
  ["interviewKit", (services) => services.interviewKit(24)],
];

describe("проблеми", () => {
  test.each(CALLS)("%s: непередбачена помилка не ховається", async (_name, call) => {
    await expect(call(createPrepServices(failing(new RangeError("баг"))))).rejects.toThrow("баг");
  });
});
