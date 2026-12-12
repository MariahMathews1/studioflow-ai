/** 2-D geometry for paths, markers and isometric projection. Pure: no React. */
import { clamp } from "./easing";

export type Point = { x: number; y: number };

export const lerpPoint = (a: Point, b: Point, t: number): Point => ({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t });
export const distance = (a: Point, b: Point): number => Math.hypot(b.x - a.x, b.y - a.y);
export const quadPoint = (a: Point, control: Point, b: Point, t: number): Point =>
  lerpPoint(lerpPoint(a, control, t), lerpPoint(control, b, t), t);

/** The vertices of a polyline, repeating the first at the end when closed. */
export function vertices(points: readonly Point[], closed = false): Point[] {
  return closed && points.length > 1 ? [...points, points[0]!] : [...points];
}

export function polylineLength(points: readonly Point[], closed = false): number {
  const v = vertices(points, closed);
  let total = 0;
  for (let i = 1; i < v.length; i += 1) total += distance(v[i - 1]!, v[i]!);
  return total;
}

export type PathPosition = { point: Point; segment: number; angle: number };

/** Position at fraction t (0..1) of the polyline's total length. */
export function pointAlong(points: readonly Point[], t: number, closed = false): PathPosition {
  const v = vertices(points, closed);
  if (v.length === 0) throw new Error("pointAlong needs at least one point");
  if (v.length === 1) return { point: v[0]!, segment: 0, angle: 0 };
  const target = clamp(t) * polylineLength(points, closed);
  let walked = 0;
  for (let i = 1; i < v.length; i += 1) {
    const a = v[i - 1]!, b = v[i]!;
    const length = distance(a, b);
    if (walked + length >= target - 1e-9 || i === v.length - 1) {
      const local = length === 0 ? 0 : clamp((target - walked) / length);
      return { point: lerpPoint(a, b, local), segment: i - 1, angle: Math.atan2(b.y - a.y, b.x - a.x) };
    }
    walked += length;
  }
  /* c8 ignore next */
  return { point: v[v.length - 1]!, segment: v.length - 2, angle: 0 };
}

/** The part of a polyline drawn by fraction t of its length (complete vertices + the moving end). */
export function partialPolyline(points: readonly Point[], t: number, closed = false): Point[] {
  const v = vertices(points, closed);
  if (v.length < 2 || t <= 0) return v.slice(0, Math.min(1, v.length));
  if (t >= 1) return v;
  const { point, segment } = pointAlong(points, t, closed);
  return [...v.slice(0, segment + 1), point];
}

/** Position along a polyline where each side has its own 0..1 progress (sides done in order). */
export function pointAlongSides(points: readonly Point[], sideProgress: readonly number[], closed = true): Point {
  const v = vertices(points, closed);
  let current = v[0]!;
  sideProgress.forEach((p, i) => {
    if (p > 0 && v[i + 1]) current = lerpPoint(v[i]!, v[i + 1]!, clamp(p));
  });
  return current;
}

export const toPathData = (points: readonly Point[], closed = false): string =>
  points.map((p, i) => `${i ? "L" : "M"} ${p.x.toFixed(2)} ${p.y.toFixed(2)}`).join(" ") + (closed ? " Z" : "");

/* ---------------------------------------------------------------- isometric */

/** Vertical squash for horizontal circles; 0.5 is classic 2:1 isometric. */
export const ISO_TILT = 0.4;

/** Screen point of a point on a horizontal circle (angle in radians, 0 = right, +π/2 = nearest the viewer). */
export function ellipsePoint(center: Point, radius: number, angle: number, tilt = ISO_TILT): Point {
  return { x: center.x + radius * Math.cos(angle), y: center.y + radius * tilt * Math.sin(angle) };
}

/** SVG arc for half of a horizontal circle: the near (front) or far (back) half. */
export function halfEllipsePath(center: Point, radius: number, half: "front" | "back", tilt = ISO_TILT): string {
  const ry = radius * tilt;
  const left = `${(center.x - radius).toFixed(2)} ${center.y.toFixed(2)}`;
  const right = `${(center.x + radius).toFixed(2)} ${center.y.toFixed(2)}`;
  return half === "front"
    ? `M ${left} A ${radius.toFixed(2)} ${ry.toFixed(2)} 0 0 0 ${right}`
    : `M ${left} A ${radius.toFixed(2)} ${ry.toFixed(2)} 0 0 1 ${right}`;
}

/**
 * Side face of a horizontal cylinder slab between two heights (screen y of each rim
 * centre), outlining the near half of both rims.
 */
export function slabSidePath(cx: number, topY: number, bottomY: number, topRadius: number, bottomRadius: number,
  tilt = ISO_TILT): string {
  const f = (n: number) => n.toFixed(2);
  return [
    `M ${f(cx - topRadius)} ${f(topY)}`,
    `L ${f(cx - bottomRadius)} ${f(bottomY)}`,
    `A ${f(bottomRadius)} ${f(bottomRadius * tilt)} 0 0 0 ${f(cx + bottomRadius)} ${f(bottomY)}`,
    `L ${f(cx + topRadius)} ${f(topY)}`,
    `A ${f(topRadius)} ${f(topRadius * tilt)} 0 0 1 ${f(cx - topRadius)} ${f(topY)}`,
    "Z",
  ].join(" ");
}

/**
 * Deterministic pseudo-random sequence in [0, 1) (no Math.random: renders must be
 * reproducible frame by frame).
 */
export function seeded(seed: number): () => number {
  let state = (seed * 2654435761) >>> 0 || 1;
  return () => {
    state ^= state << 13; state >>>= 0;
    state ^= state >>> 17;
    state ^= state << 5; state >>>= 0;
    return state / 4294967296;
  };
}
