import { describe, expect, it } from "vitest";
import { easings, envelope, progress, stagger, wave } from "../src/motion/easing";
import {
  halfEllipsePath, partialPolyline, pointAlong, pointAlongSides, polylineLength, seeded, slabSidePath,
} from "../src/motion/geometry";
import { instructionBars } from "../src/graphics/marks";

const square = [{ x: 0, y: 0 }, { x: 100, y: 0 }, { x: 100, y: 100 }, { x: 0, y: 100 }];

describe("easing and frame progress", () => {
  it("keeps every easing pinned at 0 and 1 and clamps outside", () => {
    for (const [name, ease] of Object.entries(easings)) {
      expect(ease(0), name).toBeCloseTo(0, 9);
      expect(ease(1), name).toBeCloseTo(1, 9);
      expect(ease(-3), name).toBeCloseTo(0, 9);
      expect(ease(4), name).toBeCloseTo(1, 9);
    }
  });

  it("is monotonic for non-overshooting easings", () => {
    for (const name of ["linear", "inOutCubic", "outCubic", "inCubic", "outQuad", "inOutSine"] as const) {
      let last = -1;
      for (let t = 0; t <= 1.0001; t += 0.01) {
        const v = easings[name](t);
        expect(v).toBeGreaterThanOrEqual(last - 1e-12);
        last = v;
      }
    }
  });

  it("maps frames to clamped progress, stagger and envelopes", () => {
    expect(progress(5, 10, 20)).toBe(0);
    expect(progress(15, 10, 20)).toBeCloseTo(0.5);
    expect(progress(25, 10, 20)).toBe(1);
    expect(progress(10, 10, 10)).toBe(1); // zero-length window completes at its end
    expect(stagger(20, 10, 2, 5, 10, easings.linear)).toBe(0);
    expect(stagger(25, 10, 2, 5, 10, easings.linear)).toBeCloseTo(0.5);
    expect(envelope(0, 10, 20, 30, 40)).toBe(0);
    expect(envelope(25, 10, 20, 30, 40)).toBe(1);
    expect(envelope(45, 10, 20, 30, 40)).toBe(0);
    expect(wave(0, 10)).toBeCloseTo(0);
    expect(wave(2.5, 10)).toBeCloseTo(1);
  });
});

describe("path geometry", () => {
  it("measures and walks open and closed polylines", () => {
    expect(polylineLength(square)).toBe(300);
    expect(polylineLength(square, true)).toBe(400);
    expect(pointAlong(square, 0, true).point).toEqual({ x: 0, y: 0 });
    expect(pointAlong(square, 0.25, true).point).toEqual({ x: 100, y: 0 });
    expect(pointAlong(square, 0.625, true)).toMatchObject({ point: { x: 50, y: 100 }, segment: 2 });
    expect(pointAlong(square, 1, true).point).toEqual({ x: 0, y: 0 });
  });

  it("draws partial polylines that end at the walked point", () => {
    expect(partialPolyline(square, 0, true)).toEqual([{ x: 0, y: 0 }]);
    expect(partialPolyline(square, 0.375, true)).toEqual([{ x: 0, y: 0 }, { x: 100, y: 0 }, { x: 100, y: 50 }]);
    expect(partialPolyline(square, 1, true)).toHaveLength(5);
  });

  it("positions a marker from per-side progress", () => {
    expect(pointAlongSides(square, [0, 0, 0, 0])).toEqual({ x: 0, y: 0 });
    expect(pointAlongSides(square, [1, 0.5, 0, 0])).toEqual({ x: 100, y: 50 });
    expect(pointAlongSides(square, [1, 1, 1, 1])).toEqual({ x: 0, y: 0 });
  });

  it("produces finite isometric path data", () => {
    for (const d of [halfEllipsePath({ x: 10, y: 20 }, 50, "front"), slabSidePath(100, 50, 90, 40, 60)]) {
      expect(d).not.toMatch(/NaN|Infinity/);
    }
  });

  it("is deterministic: seeded sequences and instruction bars repeat exactly", () => {
    const a = seeded(7), b = seeded(7);
    for (let i = 0; i < 20; i += 1) expect(a()).toBe(b());
    for (let row = 0; row < 12; row += 1) {
      const bars = instructionBars(2, row, 350);
      expect(bars).toEqual(instructionBars(2, row, 350));
      expect(bars.length).toBeGreaterThanOrEqual(2);
      const last = bars[bars.length - 1]!;
      expect(last.offset + last.length).toBeLessThanOrEqual(350 + 1e-9);
      expect(bars.every((bar) => bar.length > 0)).toBe(true);
    }
  });
});
