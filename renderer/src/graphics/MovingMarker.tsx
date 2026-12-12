import React from "react";
import { colors } from "../design/tokens";
import { wave } from "../motion/easing";
import type { Point } from "../motion/geometry";

export type MovingMarkerProps = {
  point: Point;
  frame: number;
  /** 0..1 visibility/scale. */
  appear?: number;
  color?: string;
  radius?: number;
  glowFilter?: string;
  /** 0..1 progress of a one-shot ring burst (e.g. on arrival); null for none. */
  burst?: number | null;
};

/** The active-position marker: glowing core with a gentle breathing halo. */
export const MovingMarker: React.FC<MovingMarkerProps> = ({
  point, frame, appear = 1, color = colors.amber, radius = 15, glowFilter, burst = null,
}) => {
  if (appear <= 0) return null;
  const breathe = 1 + 0.12 * wave(frame, 24);
  return (
    <g transform={`translate(${point.x} ${point.y}) scale(${appear})`}>
      {burst !== null && burst > 0 && burst < 1 ? (
        <circle r={radius + 70 * (1 - (1 - burst) ** 2)} fill="none" stroke={color}
          strokeWidth={5 * (1 - burst) + 1} opacity={1 - burst} />
      ) : null}
      <circle r={radius * 2.2 * breathe} fill={color} opacity={0.4} filter={glowFilter ? `url(#${glowFilter})` : undefined} />
      <circle r={radius * 1.7 * breathe} fill="none" stroke={color} strokeWidth={3} opacity={0.55} />
      <circle r={radius} fill={color} />
      <circle r={radius * 0.38} fill="#FFF7E6" />
    </g>
  );
};
