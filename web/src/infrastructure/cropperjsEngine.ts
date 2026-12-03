import type { CropperImage, CropperSelection } from "cropperjs";

import type { CropArea } from "../domain/photos";
import { ASPECT_RATIO, frameSize } from "../domain/photos";
import type { CropperEngine, CropSession } from "../ports/cropper";

/** Крок зуму кнопки чи клавіші (частка від поточного масштабу). */
const ZOOM_STEP = 0.1;
const JPEG_QUALITY = 0.92;
/** Яку частку полотна займає рамка. */
const FRAME_COVERAGE = 0.9;
/** Допуск на дробові пікселі, щоб рамка не «стрибала» через похибку округлення. */
const EPSILON = 0.01;

/**
 * Шаблон cropperjs 2: полотно, фото і нерухома рамка (без ручок і руху). Потяг по полотну рухає фото, колесо й щипок зумлять його.
 * Полотно заповнює блок з потрібними пропорціями, тож розмір рамки задаємо в коді (`placeFrame`).
 */
const TEMPLATE =
  '<cropper-canvas style="width:100%;height:100%">' +
  "<cropper-image translatable scalable></cropper-image>" +
  "<cropper-shade hidden></cropper-shade>" +
  '<cropper-handle action="move" plain></cropper-handle>' +
  `<cropper-selection aspect-ratio="${ASPECT_RATIO}" outlined>` +
  '<cropper-grid role="grid" bordered covered></cropper-grid>' +
  '<cropper-handle action="move" plain></cropper-handle>' +
  "</cropper-selection>" +
  "</cropper-canvas>";

interface Box {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** Матриця `cropper-image` без нахилу й повороту: `[a, 0, 0, a, e, f]`; фото лежить у полотні розміром зі свої натуральні пікселі. */
export type Matrix = [number, number, number, number, number, number];

/**
 * Найближча допустима матриця: фото покриває рамку повністю (менше за «вміщається під рамку» не зменшується,
 * за край фото рамка не виходить). Центр обертання фото — його середина, тож лівий край = `w/2·(1 − a) + e`.
 */
export function clampMatrix(matrix: readonly number[], natural: CropArea, frame: Box): Matrix {
  const minScale = Math.max(frame.width / natural.width, frame.height / natural.height);
  const scale = Math.max(matrix[0] ?? 1, minScale);
  const clamp = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high);
  const edge = (size: number) => (size / 2) * (1 - scale);
  const e = clamp(
    matrix[4] ?? 0,
    frame.x + frame.width - scale * natural.width - edge(natural.width),
    frame.x - edge(natural.width),
  );
  const f = clamp(
    matrix[5] ?? 0,
    frame.y + frame.height - scale * natural.height - edge(natural.height),
    frame.y - edge(natural.height),
  );
  return [scale, 0, 0, scale, e, f];
}

function same(a: readonly number[], b: readonly number[]): boolean {
  return a.every((value, index) => Math.abs(value - (b[index] ?? NaN)) < EPSILON);
}

/**
 * Редактор кадрування на cropperjs 2 (веб-компоненти). Рамка стоїть, зумиться й рухається фото:
 * як у v1. cropperjs вантажиться, коли користувач уперше обрав файл.
 */
export function createCropperjsEngine(): CropperEngine {
  // Один редактор на `<img>`: React у dev-режимі монтує ефект двічі, а cropperjs додає шаблон поруч з `<img>`.
  // Попередній знищується перед новим.
  const live = new WeakMap<HTMLImageElement, CropSession>();
  return {
    async mount(image, onArea) {
      const { default: Cropper } = await import("cropperjs");
      live.get(image)?.destroy();
      const cropper = new Cropper(image, { template: TEMPLATE });
      const photo = cropper.getCropperImage() as CropperImage;
      const selection = cropper.getCropperSelection() as CropperSelection;
      const found = cropper.getCropperCanvas();
      if (found === null) {
        throw new Error("Редактор кадрування не створив полотно");
      }
      const canvas: HTMLElement = found;
      const natural = (): CropArea => ({ width: photo.$image.naturalWidth, height: photo.$image.naturalHeight });
      const box = (): Box => ({ x: selection.x, y: selection.y, width: selection.width, height: selection.height });
      /** Область у натуральних пікселях: екранний розмір рамки, поділений на масштаб фото. */
      const report = (scale: number) =>
        onArea({ width: Math.round(selection.width / scale), height: Math.round(selection.height / scale) });
      let fixing = false;
      let destroyed = false;

      /** Підганяє матрицю під рамку; повертає `true`, якщо довелось змінити. */
      function fit(matrix: readonly number[]): boolean {
        const fixed = clampMatrix(matrix, natural(), box());
        if (same(fixed, matrix)) {
          report(fixed[0]);
          return false;
        }
        fixing = true;
        try {
          photo.$setTransform(fixed);
        } finally {
          fixing = false;
        }
        report(fixed[0]);
        return true;
      }

      // Подія йде до застосування матриці й скасовна: недопустиму замінюємо найближчою допустимою.
      photo.addEventListener("transform", (event) => {
        if (fixing) {
          return;
        }
        const { matrix } = (event as CustomEvent<{ matrix: number[] }>).detail;
        if (fit(matrix)) {
          event.preventDefault();
        }
      });

      /** Рамка — потрібна частка полотна по центру. */
      function placeFrame() {
        const width = Math.min(canvas.clientWidth * FRAME_COVERAGE, canvas.clientHeight * FRAME_COVERAGE * ASPECT_RATIO);
        const height = width / ASPECT_RATIO;
        selection.$change((canvas.clientWidth - width) / 2, (canvas.clientHeight - height) / 2, width, height);
        fit(photo.$getTransform());
      }

      await photo.$ready();
      placeFrame();
      // Полотно змінило розмір (поворот екрана): рамка й фото підлаштовуються.
      const observer = new ResizeObserver(() => !destroyed && placeFrame());
      observer.observe(canvas);

      /** Центр рамки в координатах фото на екрані: `$zoom` рахує від лівого верхнього кута фото. */
      function zoomAnchor(): [number, number] {
        const rect = photo.getBoundingClientRect();
        const frame = selection.getBoundingClientRect();
        return [frame.left + frame.width / 2 - rect.left, frame.top + frame.height / 2 - rect.top];
      }

      const session: CropSession = {
        zoom: (direction) => photo.$zoom(direction * ZOOM_STEP, ...zoomAnchor()),
        move: (dx, dy) => photo.$move(dx, dy),
        async frame() {
          const scale = photo.$getTransform()[0] ?? 1;
          const size = frameSize({ width: Math.round(selection.width / scale), height: Math.round(selection.height / scale) });
          const picture = await selection.$toCanvas({
            width: size.width,
            height: size.height,
            // Прозорі пікселі PNG/WebP лягають на білий: JPEG прозорості не має.
            beforeDraw(context, target) {
              context.fillStyle = "#fff";
              context.fillRect(0, 0, target.width, target.height);
            },
          });
          return new Promise((resolve, reject) => {
            picture.toBlob(
              (blob) => (blob === null ? reject(new Error("Кадр не вдалося підготувати")) : resolve(blob)),
              "image/jpeg",
              JPEG_QUALITY,
            );
          });
        },
        destroy() {
          if (destroyed) {
            return;
          }
          destroyed = true;
          observer.disconnect();
          if (live.get(image) === session) {
            live.delete(image);
          }
          cropper.destroy();
        },
      };
      live.set(image, session);
      return session;
    },
  };
}
