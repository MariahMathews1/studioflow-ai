/**
 * Geometry for composition adapters: unit space → canvas pixels, using the same
 * catalog metrics the validators use, so what is validated is what is drawn.
 * Pure: no React or Remotion imports.
 */
import { ISO_TILT, type Point } from "../motion/geometry";
import { CATALOG } from "./catalog";

export type Box = { readonly x: number; readonly y: number; readonly width: number; readonly height: number };
type Unit = { readonly x: number; readonly y: number };
type UnitRect = Unit & { readonly width: number; readonly height: number };

const M = CATALOG.text_metrics;

export const toPx = (box: Box, p: Unit): Point => ({ x: box.x + p.x * box.width, y: box.y + p.y * box.height });

export const rectPx = (box: Box, r: UnitRect): Box =>
  ({ x: box.x + r.x * box.width, y: box.y + r.y * box.height, width: r.width * box.width, height: r.height * box.height });

export const center = (r: Box): Point => ({ x: r.x + r.width / 2, y: r.y + r.height / 2 });

/** Channel color for a role (catalog color_roles mirror the renderer palette; tested). */
export const roleColor = (role: string): string => {
  const color = CATALOG.color_roles[role];
  if (!color) throw new Error(`Unknown color role ${role}`);
  return color;
};

/** Where the segment from a rect's center toward `toward` leaves the rect, pushed out by `margin`. */
export function edgePoint(rect: Box, toward: Point, margin = 0): Point {
  const c = center(rect);
  const dx = toward.x - c.x, dy = toward.y - c.y;
  if (dx === 0 && dy === 0) return c;
  const scale = Math.min(dx === 0 ? Infinity : rect.width / 2 / Math.abs(dx), dy === 0 ? Infinity : rect.height / 2 / Math.abs(dy));
  const length = Math.hypot(dx, dy);
  return { x: c.x + dx * scale + (dx / length) * margin, y: c.y + dy * scale + (dy / length) * margin };
}

/** Flow stages spaced evenly with the catalog's fixed arrow gap (the validator's layout). */
export function flowLayout(box: Box, count: number, direction: "vertical" | "horizontal"): {
  nodes: Box[]; arrows: { from: Point; to: Point }[];
} {
  const gap = M.flow_gap_px;
  const vertical = direction === "vertical";
  const nodeW = vertical ? box.width : (box.width - (count - 1) * gap) / count;
  const nodeH = vertical ? (box.height - (count - 1) * gap) / count : box.height;
  const nodes = Array.from({ length: count }, (_, i) => ({
    x: vertical ? box.x : box.x + i * (nodeW + gap),
    y: vertical ? box.y + i * (nodeH + gap) : box.y,
    width: nodeW, height: nodeH,
  }));
  const arrows = nodes.slice(1).map((next, i) => {
    const prev = nodes[i]!;
    return vertical
      ? { from: { x: prev.x + nodeW / 2, y: prev.y + nodeH + 8 }, to: { x: next.x + nodeW / 2, y: next.y - 10 } }
      : { from: { x: prev.x + nodeW + 8, y: prev.y + nodeH / 2 }, to: { x: next.x - 10, y: next.y + nodeH / 2 } };
  });
  return { nodes, arrows };
}

/** The motion-graph plot area: the box inset for axis labels (catalog graph_inset_px). */
export const graphPlot = (box: Box): Box => {
  const i = M.graph_inset_px;
  return { x: box.x + i.left, y: box.y + i.top, width: box.width - i.left - i.right, height: box.height - i.top - i.bottom };
};

/** A piecewise-linear curve through evenly spaced samples (data, not an expression). */
export function sampledCurve(samples: readonly number[]): (t: number) => number {
  const n = samples.length - 1;
  return (t) => {
    const x = Math.min(1, Math.max(0, t)) * n;
    const i = Math.min(n - 1, Math.floor(x));
    return samples[i]! + (samples[i + 1]! - samples[i]!) * (x - i);
  };
}

/** Layer-stack geometry: largest exploded stack fits the box; layers sample the profile. */
export function stackGeometry(box: Box, profile: readonly number[], count: number, gapPx: number) {
  const half = box.width / 2;
  const curve = sampledCurve(profile);
  const maxRadius = Math.max(...profile) * half;
  const rim = maxRadius * ISO_TILT;
  const layerHeight = (box.height - 2 * rim - (count - 1) * gapPx) / count;
  const layers = Array.from({ length: count }, (_, i) => ({
    bottomRadius: curve(i / count) * half, topRadius: curve((i + 1) / count) * half,
  }));
  return { cx: box.x + half, baseY: box.y + box.height - rim, layerHeight, layers };
}

/** Coordinate-grid axis label anchors (Axes draws labels at these offsets from the tips). */
export const axisLabelRects = (box: Box, labels: { x: string; y: string }) => {
  const width = (text: string) => [...text].length * M.axis_label_font_px * M.average_char_em;
  return {
    x: { x: box.x + box.width - 12, y: box.y + box.height + 14, width: width(labels.x), height: 52 },
    y: { x: box.x - 54, y: box.y - 26, width: width(labels.y), height: 52 },
  };
};
