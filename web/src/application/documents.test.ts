import { describe, expect, test } from "vitest";

import type { DocumentsApi } from "../ports/documentsApi";
import { createDocumentsServices } from "./documents";

function servicesOver(list: DocumentsApi["list"]) {
  return createDocumentsServices({ list, pdfUrl: (id) => `/api/documents/${id}/pdf` });
}

describe("завантаження документів вакансії", () => {
  test("несподівана помилка не ковтається", async () => {
    const services = servicesOver(() => Promise.reject(new RangeError("баг")));

    await expect(services.load(7)).rejects.toThrow("баг");
  });
});
