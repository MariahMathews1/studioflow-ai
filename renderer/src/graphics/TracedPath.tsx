import React from "react";
import { colors } from "../design/tokens";
import { type Point, partialPolyline, toPathData, vertices } from "../motion/geometry";

export type TracedPathProps = {
  points: readonly Point[];
  /** 0..1 fraction of the total length drawn. */
  progress: number;
  closed?: boolean;
  color?: string;
  width?: number;
  glowFilter?: string;
  /** Opacity of a faint dashed preview of the whole path (0 = hidden). */
  ghost?: number;
  /** Extra glow emphasis 0..1 (e.g. when the path completes). */
  emphasis?: number;
};

/** A path drawn progressively by length, with a soft glow underlay. */
export const TracedPath: React.FC<TracedPathProps> = ({
  points, progress, closed = false, color = colors.cyan, width = 9, glowFilter, ghost = 0, emphasis = 0,
}) => {
  const drawn = partialPolyline(points, progress, closed);
  const complete = closed && progress >= 1;
  const d = complete ? toPathData(points, true) : toPathData(drawn);
  return (
    <g>
      {ghost > 0 ? (
        <path d={toPathData(vertices(points, closed))} fill="none" stroke={color} strokeWidth={3}
          strokeDasharray="6 14" strokeLinecap="round" opacity={ghost} />
      ) : null}
      {drawn.length > 1 ? (
        <>
          {glowFilter ? <path d={d} fill="none" stroke={color} strokeWidth={width * (2.4 + 1.6 * emphasis)}
            strokeOpacity={0.32 + 0.3 * emphasis} strokeLinecap="round" strokeLinejoin="round"
            filter={`url(#${glowFilter})`} /> : null}
          <path d={d} fill="none" stroke={color} strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" />
        </>
      ) : null}
    </g>
  );
};
