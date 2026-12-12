import React from "react";
import { colors, fontFamily } from "../design/tokens";
import { type Point, pointAlong } from "../motion/geometry";
import { MovingMarker } from "./MovingMarker";
import { TracedPath } from "./TracedPath";

export type MechanicalIllustrationProps = {
  /** Bounding box the unit-space (0..1) geometry is mapped into. */
  x: number; y: number; width: number; height: number;
  /** Outline polylines in unit space (machine structure, generic line art). */
  outline: readonly (readonly Point[])[];
  /** Movement path in unit space, traced by the moving part. */
  path: readonly Point[];
  /** 0..1 outline draw-on. */
  draw: number;
  /** 0..1 fraction of the path traced. */
  progress: number;
  frame: number;
  pathColor?: string;
  glowFilter?: string;
  softFilter?: string;
  /** Labels in unit space with an optional leader to a unit-space anchor. */
  labels?: readonly { text: string; at: Point; to?: Point; appear: number }[];
};

const toBox = (box: { x: number; y: number; width: number; height: number }, p: Point): Point =>
  ({ x: box.x + p.x * box.width, y: box.y + p.y * box.height });

/**
 * Generic labeled-mechanism illustration: structure outline drawn on, and a moving
 * part tracing an abstract movement path. Geometry is supplied by the caller in unit
 * space, so it asserts no particular mechanism.
 */
export const MechanicalIllustration: React.FC<MechanicalIllustrationProps> = ({
  x, y, width, height, outline, path, draw, progress, frame, pathColor = colors.cyan, glowFilter, softFilter, labels = [],
}) => {
  const box = { x, y, width, height };
  const points = path.map((p) => toBox(box, p));
  const head = points.length ? pointAlong(points, progress).point : null;
  return (
    <g>
      {outline.map((line, i) => (
        <path key={i} d={line.map((p, j) => `${j ? "L" : "M"} ${toBox(box, p).x} ${toBox(box, p).y}`).join(" ")} fill="none"
          stroke={colors.line} strokeWidth={8} strokeLinecap="round" strokeLinejoin="round" pathLength={1}
          strokeDasharray={1} strokeDashoffset={1 - draw} />
      ))}
      <TracedPath points={points} progress={progress} color={pathColor} width={8} glowFilter={glowFilter}
        ghost={0.25 * draw} />
      {head && progress > 0 ? <MovingMarker point={head} frame={frame} radius={13} glowFilter={softFilter} /> : null}
      {labels.map((label, i) => {
        const at = toBox(box, label.at);
        const to = label.to ? toBox(box, label.to) : null;
        return (
          <g key={i} opacity={label.appear}>
            {to ? <line x1={at.x} y1={at.y + 12} x2={to.x} y2={to.y} stroke={colors.muted} strokeWidth={3}
              strokeDasharray="2 8" strokeLinecap="round" /> : null}
            <text x={at.x} y={at.y} textAnchor="middle" fill={colors.text} fontFamily={fontFamily} fontWeight={600}
              fontSize={40}>{label.text}</text>
          </g>
        );
      })}
    </g>
  );
};
