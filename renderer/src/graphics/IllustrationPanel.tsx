import React from "react";
import { colors, fontFamily } from "../design/tokens";

export type IllustrationPanelProps = {
  x: number; y: number; width: number; height: number;
  /** 0..1 entrance (fade + corner brackets sliding in). */
  appear: number;
  accent?: string;
  title?: string;
  /** Small three-axis viewport gizmo in the lower-left corner (a "digital space" cue). */
  gizmo?: boolean;
  radius?: number;
};

/** Technical illustration container: translucent surface, hairline border, corner brackets. */
export const IllustrationPanel: React.FC<IllustrationPanelProps> = ({
  x, y, width, height, appear, accent = colors.cyan, title, gizmo = false, radius = 28,
}) => {
  const bracket = 34;
  const inset = (1 - appear) * 22;
  const corners: [number, number, number, number][] = [
    [x - inset, y - inset, 1, 1], [x + width + inset, y - inset, -1, 1],
    [x - inset, y + height + inset, 1, -1], [x + width + inset, y + height + inset, -1, -1],
  ];
  return (
    <g opacity={appear}>
      <rect x={x} y={y} width={width} height={height} rx={radius} fill={colors.surface} fillOpacity={0.5}
        stroke={colors.line} strokeWidth={2} />
      {corners.map(([cx, cy, sx, sy], i) => (
        <path key={i} d={`M ${cx} ${cy + sy * bracket} L ${cx} ${cy + sy * 8} Q ${cx} ${cy} ${cx + sx * 8} ${cy} L ${cx + sx * bracket} ${cy}`}
          fill="none" stroke={accent} strokeWidth={4} strokeLinecap="round" strokeOpacity={0.9} />
      ))}
      {title ? (
        <text x={x + 30} y={y + 50} fill={colors.muted} fontFamily={fontFamily} fontSize={26} fontWeight={600}
          letterSpacing={3}>{title}</text>
      ) : null}
      {gizmo ? (
        <g transform={`translate(${x + 46} ${y + height - 46})`} strokeWidth={4} strokeLinecap="round">
          <line x1={0} y1={0} x2={34} y2={14} stroke={colors.cyan} />
          <line x1={0} y1={0} x2={-30} y2={14} stroke={colors.purple} />
          <line x1={0} y1={0} x2={0} y2={-36} stroke={colors.amber} />
          <circle r={5} fill={colors.text} />
        </g>
      ) : null}
    </g>
  );
};
