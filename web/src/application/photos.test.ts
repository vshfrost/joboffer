import { describe, expect, test } from "vitest";

import type { PhotosApi } from "../ports/photosApi";
import { createPhotosServices } from "./photos";

const FRAME = new Blob(["jpeg"], { type: "image/jpeg" });

/** Порт, який відповідає заданим результатом чи кидає задану помилку. */
function failing(error: unknown): PhotosApi {
  const fail = () => Promise.reject(error);
  return { list: fail, upload: fail, remove: fail, imageUrl: (id) => `/api/photos/${id}.jpg` };
}

describe("завантаження галереї", () => {
  test("несподівана помилка не ховається", async () => {
    await expect(createPhotosServices(failing(new TypeError("баг"))).load()).rejects.toThrow("баг");
  });
});

describe("збереження кадру", () => {
  test("несподівана помилка не ховається", async () => {
    await expect(createPhotosServices(failing(new TypeError("баг"))).upload(FRAME, "")).rejects.toThrow("баг");
  });
});

describe("видалення", () => {
  test("несподівана помилка не ховається", async () => {
    await expect(createPhotosServices(failing(new TypeError("баг"))).remove(3)).rejects.toThrow("баг");
  });
});
