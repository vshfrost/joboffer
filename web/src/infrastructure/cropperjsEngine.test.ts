import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CropArea } from "../domain/photos";
import type { CropSession } from "../ports/cropper";
import { clampMatrix, createCropperjsEngine } from "./cropperjsEngine";

// jsdom не вміє розкладку й canvas, а cropperjs 2 на них стоїть. Двійник відтворює те, що в Chromium міряє справжній
// cropperjs: полотно 384 × 430 (пропорції рамки 858 : 960), фото 2000 × 1000, лівий край фото = w/2·(1 − a) + e.
const CANVAS = { width: 384, height: 430 };
const NATURAL = { width: 2000, height: 1000 };

interface Drawn {
  fills: { style: unknown; width: number; height: number }[];
  /** Що вже було намальовано на момент білої заливки: заливка має йти раніше за фото. */
  order: string[];
  size: CropArea | null;
  type: string | null;
  quality: number | null;
}

let drawn: Drawn;
let blobFails = false;

function matrixOf(element: HTMLElement): number[] {
  const parsed = /matrix\(([^)]+)\)/.exec(element.style.transform);
  return parsed?.[1] === undefined ? [1, 0, 0, 1, 0, 0] : parsed[1].split(",").map(Number);
}

function rect(left: number, top: number, width: number, height: number): DOMRect {
  return { left, top, width, height, x: left, y: top, right: left + width, bottom: top + height, toJSON: () => ({}) };
}

/** Двійник 2D-контексту: пише порядок «заливка → фото» і розміри заливки, решту викликів ковтає. */
function fakeContext(canvas: HTMLCanvasElement): CanvasRenderingContext2D {
  const store: Record<string, unknown> = {};
  const context = new Proxy(
    {},
    {
      get: (_, name: string) => {
        if (name === "fillRect") {
          return (_x: number, _y: number, width: number, height: number) => drawn.fills.push({ style: store.fillStyle, width, height });
        }
        if (name === "drawImage") {
          return () => drawn.order.push(`photo ${canvas.width}x${canvas.height}`);
        }
        return name in store ? store[name] : () => undefined;
      },
      set: (_, name: string, value: unknown) => {
        store[name] = value;
        if (name === "fillStyle") {
          drawn.order.push(`fill ${String(value)}`);
        }
        return true;
      },
    },
  );
  return context as unknown as CanvasRenderingContext2D;
}

beforeEach(() => {
  drawn = { fills: [], order: [], size: null, type: null, quality: null };
  blobFails = false;
  Object.defineProperty(HTMLImageElement.prototype, "naturalWidth", { configurable: true, get: () => NATURAL.width });
  Object.defineProperty(HTMLImageElement.prototype, "naturalHeight", { configurable: true, get: () => NATURAL.height });
  Object.defineProperty(HTMLImageElement.prototype, "complete", { configurable: true, get: () => true });
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(CANVAS.width);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(CANVAS.height);
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
    const element = this as HTMLElement & { x?: number; y?: number; width?: number; height?: number };
    switch (element.localName) {
      case "cropper-image": {
        const [a, , , d, e, f] = matrixOf(element);
        const width = NATURAL.width * (a ?? 1);
        const height = NATURAL.height * (d ?? 1);
        return rect((NATURAL.width - width) / 2 + (e ?? 0), (NATURAL.height - height) / 2 + (f ?? 0), width, height);
      }
      case "cropper-selection":
        return rect(element.x ?? 0, element.y ?? 0, element.width ?? 0, element.height ?? 0);
      default:
        return rect(0, 0, CANVAS.width, CANVAS.height);
    }
  });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(function (this: HTMLCanvasElement) {
    return fakeContext(this);
  } as never);
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation(function (
    this: HTMLCanvasElement,
    callback: BlobCallback,
    type?: string,
    quality?: number,
  ) {
    drawn.size = { width: this.width, height: this.height };
    drawn.type = type ?? null;
    drawn.quality = quality ?? null;
    callback(blobFails ? null : new Blob(["jpeg"], { type: type ?? "" }));
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  document.body.replaceChildren();
});

async function open(): Promise<{ session: CropSession; areas: CropArea[]; image: HTMLImageElement }> {
  const stage = document.createElement("div");
  document.body.append(stage);
  const image = document.createElement("img");
  image.src = "blob:photo";
  stage.append(image);
  const areas: CropArea[] = [];
  const session = await createCropperjsEngine().mount(image, (area) => areas.push(area));
  return { session, areas, image };
}

const photo = () => document.querySelector("cropper-image") as HTMLElement & { $getTransform(): number[] };

describe("кадрування на cropperjs 2", () => {
  it("спершу фото вміщається під рамку: область — вся висота фото в пропорціях рамки", async () => {
    const { areas } = await open();

    expect(areas.at(-1)).toEqual({ width: 894, height: 1000 });
    expect(photo().$getTransform()[0]).toBeCloseTo(0.387, 3);
  });

  it("збільшення звужує область у рамці", async () => {
    const { session, areas } = await open();

    session.zoom(1);

    expect(areas.at(-1)).toEqual({ width: 813, height: 909 });
  });

  it("зменшити менше за «фото вміщається» не виходить: рамка не вилазить за фото", async () => {
    const { session, areas } = await open();

    for (let step = 0; step < 30; step += 1) {
      session.zoom(-1);
    }

    expect(areas.at(-1)).toEqual({ width: 894, height: 1000 });
    expect(photo().$getTransform()[0]).toBeCloseTo(0.387, 3);
  });

  it("зсув рухає фото під рамкою на задані екранні пікселі", async () => {
    const { session } = await open();
    const before = photo().$getTransform()[4] as number;

    session.move(-10, 0);

    expect(photo().$getTransform()[4]).toBeCloseTo(before - 10, 3);
  });

  it("зсув не виводить край фото за рамку, а по вертикалі фото й так впритул", async () => {
    const { session } = await open();
    const top = photo().$getTransform()[5];

    session.move(5000, 5000);

    // Лівий край фото став на лівий край рамки (19 px); вертикаль не зрушила.
    const [a, , , , e, f] = photo().$getTransform() as [number, number, number, number, number, number];
    expect(NATURAL.width / 2 * (1 - a) + e).toBeCloseTo(19.2, 0);
    expect(f).toBeCloseTo(top as number, 3);
  });

  it("кадр — JPEG зі сторонами області, зменшеної до 900 px, якість 0.92", async () => {
    const { session } = await open();

    const blob = await session.frame();

    expect(blob.type).toBe("image/jpeg");
    expect(drawn.size).toEqual({ width: 804, height: 900 });
    expect(drawn.type).toBe("image/jpeg");
    expect(drawn.quality).toBe(0.92);
  });

  it("під фото в кадрі лежить біла заливка: прозорість PNG не стає чорною", async () => {
    const { session } = await open();

    await session.frame();

    expect(drawn.order.indexOf("fill #fff")).toBeGreaterThanOrEqual(0);
    expect(drawn.order.indexOf("fill #fff")).toBeLessThan(drawn.order.findIndex((entry) => entry.startsWith("photo")));
    expect(drawn.fills.some((fill) => fill.style === "#fff" && fill.width === 804 && fill.height === 900)).toBe(true);
  });

  it("canvas не віддав кадр: помилка «Кадр не вдалося підготувати»", async () => {
    const { session } = await open();
    blobFails = true;

    await expect(session.frame()).rejects.toThrow("Кадр не вдалося підготувати");
  });

  it("другий редактор на тому ж фото знищує перший, а destroy можна кликати двічі", async () => {
    const { session: first, image } = await open();
    const second = await createCropperjsEngine().mount(image, () => undefined);

    expect(document.querySelectorAll("cropper-canvas")).toHaveLength(2);
    first.destroy();
    first.destroy();
    second.destroy();

    expect(document.querySelectorAll("cropper-canvas")).toHaveLength(0);
  });
});

describe("clampMatrix", () => {
  const natural = { width: 2000, height: 1000 };
  const frame = { x: 19, y: 22, width: 346, height: 387 };

  it("масштаб не менший за той, при якому фото покриває рамку", () => {
    expect(clampMatrix([0.1, 0, 0, 0.1, 0, 0], natural, frame)[0]).toBeCloseTo(0.387, 3);
  });

  it("допустима матриця лишається як є", () => {
    expect(clampMatrix([0.5, 0, 0, 0.5, -600, -300], natural, frame)).toEqual([0.5, 0, 0, 0.5, -600, -300]);
  });

  it("зсув обмежений краями рамки з обох боків", () => {
    const scale = 0.5;
    const edge = (natural.width / 2) * (1 - scale);
    expect(clampMatrix([scale, 0, 0, scale, 9999, 0], natural, frame)[4]).toBeCloseTo(frame.x - edge, 3);
    expect(clampMatrix([scale, 0, 0, scale, -9999, 0], natural, frame)[4]).toBeCloseTo(frame.x + frame.width - scale * natural.width - edge, 3);
  });
});
