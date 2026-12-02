import { describe, expect, test } from "vitest";

import type { Profile } from "../domain/profile";
import type { ProfileApi } from "../ports/profileApi";
import { createProfileServices } from "./profile";

const PROFILE: Profile = {
  target: { roles: ["SRE"], seniority: [], minSalaryEur: null, targetDomains: [] },
  locations: { workModes: [], locations: [], includeUnknownMode: true, relocation: false },
  rules: { titleKeywords: [], titleExclude: [], stopWords: [] },
  contacts: { fullName: "", email: "", phone: "", linkedinUrl: "", city: "", githubUrl: "", workAuthorization: "" },
};

/** Порт, що завжди кидає `failure` (або віддає профіль, якщо нічого не кидати). */
function api(failure?: Error): ProfileApi {
  return {
    get() {
      return failure === undefined ? Promise.resolve(PROFILE) : Promise.reject(failure);
    },
    save() {
      return failure === undefined ? Promise.resolve(PROFILE) : Promise.reject(failure);
    },
  };
}

describe("завантаження профілю", () => {
  test("несподівана помилка не ковтається", async () => {
    await expect(createProfileServices(api(new RangeError("bug"))).load()).rejects.toThrow("bug");
  });
});

describe("збереження розділу", () => {
  const target = PROFILE.target;

  test("несподівана помилка не ковтається", async () => {
    await expect(createProfileServices(api(new RangeError("bug"))).save("target", target)).rejects.toThrow("bug");
  });
});
