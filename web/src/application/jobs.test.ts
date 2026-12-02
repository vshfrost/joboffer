import { describe, expect, test } from "vitest";

import type { JobAnalysis } from "../domain/analysis";
import type { AddedJob, Job, JobList, JobsQuery } from "../domain/jobs";
import type { JobsApi } from "../ports/jobsApi";
import { createJobsServices } from "./jobs";

const LIST: JobList = {
  items: [
    { id: 1, source: "manual", url: null, title: "Dev", company: "Acme", createdAt: "2026-10-20T10:00:00Z", needsText: false, dismissed: false, score: null, filtersPassed: null, workMode: null, triageScore: null, triageVerdict: null, triageReason: null, status: null, isNew: false },
  ],
  sources: ["manual"],
  counts: { inProgress: 0, appliedUnreviewed: 0, needsText: false },
};
const JOB: Job = {
  id: 1,
  source: "manual",
  url: null,
  title: "Dev",
  company: "Acme",
  location: null,
  text: "Опис",
  createdAt: "2026-10-20T10:00:00Z",
  needsText: false,
  dismissedAt: null,
  dismissReason: null,
  triage: null,
};
const ANALYSIS: JobAnalysis = {
  id: 1,
  score: 0,
  summary: "Коротко",
  mustHave: [],
  niceToHave: [],
  keywords: [],
  seniority: null,
  workMode: null,
  location: null,
  languages: [],
  salaryMinEur: null,
  salaryMaxEur: null,
  relocation: null,
  reasons: [],
  gaps: [],
  filtersPassed: true,
  flags: [],
  updatedAt: "2026-10-22T09:00:00Z",
  staleSince: null,
};
const ADDED: AddedJob = { id: 7, outcome: "created" };
const INPUT = { text: "Опис", url: "", title: "", company: "" };
const QUERY: JobsQuery = { query: "", days: "", source: "", needsText: false, dismissed: false, triageVerdict: "", workMode: "", status: "", stage: "", limit: 200 };

/** Порт, що кидає `failure` з будь-якого виклику (або віддає дані, якщо нічого не кидати). */
function api(failure?: Error): JobsApi {
  const settle = <T>(value: T) => (failure === undefined ? Promise.resolve(value) : Promise.reject(failure));
  return {
    list: () => settle(LIST),
    get: () => settle(JOB),
    getAnalysis: () => settle(ANALYSIS),
    dismiss: () => settle(undefined),
    restore: () => settle(undefined),
    add: () => settle(ADDED),
  };
}

describe("збережений аналіз", () => {
  test("несподівана помилка не ковтається", async () => {
    await expect(createJobsServices(api(new TypeError("bug"))).loadAnalysis(1)).rejects.toBeInstanceOf(TypeError);
  });
});

describe("список вакансій", () => {
  test("несподівана помилка не ковтається", async () => {
    await expect(createJobsServices(api(new RangeError("bug"))).list(QUERY)).rejects.toThrow("bug");
  });
});

describe("вакансія", () => {
  test("несподівана помилка не ковтається", async () => {
    await expect(createJobsServices(api(new RangeError("bug"))).load(1)).rejects.toThrow("bug");
  });
});

describe("приховування", () => {
  test("несподівана помилка не ковтається", async () => {
    await expect(createJobsServices(api(new RangeError("bug"))).dismiss([1], "x")).rejects.toThrow("bug");
  });
});

describe("повернення", () => {
  test("несподівана помилка не ковтається", async () => {
    await expect(createJobsServices(api(new RangeError("bug"))).restore(1)).rejects.toThrow("bug");
  });
});

describe("додавання", () => {
  test("несподівана помилка не ковтається", async () => {
    await expect(createJobsServices(api(new RangeError("bug"))).add(INPUT)).rejects.toThrow("bug");
  });
});
