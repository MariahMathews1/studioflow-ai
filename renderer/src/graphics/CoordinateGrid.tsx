import React from "react";
import { colors, fontFamily } from "../design/tokens";
import { clamp } from "../motion/easing";
import type { Point } from "../motion/geometry";

export type CoordinateGridProps = {
  x: number; y: number; width: number; height: number; cell: number;
  /** 0..1: lines sweep in, staggered across the grid. */
  draw: number;
  majorEvery?: number;
  color?: string;
  opacity?: number;
};

/** Square-cell grid whose lines grow in with a diagonal stagger. */
export const CoordinateGrid: React.FC<CoordinateGridProps> = ({
  x, y, width, height, cell, draw, majorEvery = 0, color = colors.line, opacity = 1,
}) => {
  const columns = Math.round(width / cell);
  const rows = Math.round(height / cell);
  const spread = 0.6;
  const lineDraw = (i: number, n: number) => clamp((draw * (1 + spread) - (i / Math.max(1, n)) * spread) / 1);
  const lines: React.ReactNode[] = [];
  for (let i = 0; i <= columns; i += 1) {
    const d = lineDraw(i, columns);
    if (d <= 0) continue;
    const major = majorEvery > 0 && i % majorEvery === 0;
    lines.push(<line key={`v${i}`} x1={x + i * cell} y1={y + height} x2={x + i * cell} y2={y + height - height * d}
      stroke={color} strokeWidth={major ? 3 : 2} strokeOpacity={major ? 0.9 : 0.6} />);
  }
  for (let j = 0; j <= rows; j += 1) {
    const d = lineDraw(j, rows);
    if (d <= 0) continue;
    const major = majorEvery > 0 && j % majorEvery === 0;
    lines.push(<line key={`h${j}`} x1={x} y1={y + height - j * cell} x2={x + width * d} y2={y + height - j * cell}
      stroke={color} strokeWidth={major ? 3 : 2} strokeOpacity={major ? 0.9 : 0.6} />);
  }
  return <g opacity={opacity}>{lines}</g>;
};

/** Screen position of a grid coordinate (column, row counted up from the bottom-left). */
export const gridPoint = (grid: { x: number; y: number; height: number; cell: number }, column: number, row: number): Point =>
  ({ x: grid.x + column * grid.cell, y: grid.y + grid.height - row * grid.cell });

export type AxesProps = {
  origin: Point; xLength: number; yLength: number;
  /** 0..1 draw-on progress for both axes. */
  draw: number;
  labels?: { x?: string; y?: string };
  color?: string;
};

/** X (right) and Y (up) axes with arrowheads and optional letter labels. */
export const Axes: React.FC<AxesProps> = ({ origin, xLength, yLength, draw, labels, color = colors.muted }) => {
  const head = (tip: Point, dir: "x" | "y") => dir === "x"
    ? `M ${tip.x - 18} ${tip.y - 11} L ${tip.x} ${tip.y} L ${tip.x - 18} ${tip.y + 11}`
    : `M ${tip.x - 11} ${tip.y + 18} L ${tip.x} ${tip.y} L ${tip.x + 11} ${tip.y + 18}`;
  const xTip = { x: origin.x + xLength * draw, y: origin.y };
  const yTip = { x: origin.x, y: origin.y - yLength * draw };
  const show = clamp((draw - 0.85) / 0.15);
  return (
    <g stroke={color} strokeWidth={4} strokeLinecap="round" strokeLinejoin="round" fill="none">
      <line x1={origin.x} y1={origin.y} x2={xTip.x} y2={xTip.y} />
      <line x1={origin.x} y1={origin.y} x2={yTip.x} y2={yTip.y} />
      <g opacity={show}>
        <path d={head(xTip, "x")} />
        <path d={head(yTip, "y")} />
        {labels?.x ? <text x={xTip.x - 12} y={xTip.y + 54} fill={color} stroke="none" fontFamily={fontFamily}
          fontSize={40} fontWeight={700}>{labels.x}</text> : null}
        {labels?.y ? <text x={yTip.x - 54} y={yTip.y + 14} fill={color} stroke="none" fontFamily={fontFamily}
          fontSize={40} fontWeight={700}>{labels.y}</text> : null}
      </g>
    </g>
  );
};
