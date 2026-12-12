import React from "react";
import { colors } from "../design/tokens";
import { type Point, ISO_TILT, halfEllipsePath, slabSidePath } from "../motion/geometry";

export type IsoSlabProps = {
  cx: number; topY: number; bottomY: number; topRadius: number; bottomRadius: number;
  sideFill?: string; topFill?: string; stroke?: string; strokeWidth?: number; opacity?: number; glowFilter?: string;
  glow?: number;
};

/** One horizontal cylinder slab (a "layer") in isometric view: side band plus top face. */
export const IsoSlab: React.FC<IsoSlabProps> = ({
  cx, topY, bottomY, topRadius, bottomRadius, sideFill = colors.surfaceRaised, topFill = colors.surface,
  stroke = colors.line, strokeWidth = 3, opacity = 1, glowFilter, glow = 0,
}) => (
  <g opacity={opacity}>
    {glowFilter && glow > 0 ? (
      <ellipse cx={cx} cy={topY} rx={topRadius * 1.08} ry={topRadius * ISO_TILT * 1.08} fill={stroke}
        opacity={0.45 * glow} filter={`url(#${glowFilter})`} />
    ) : null}
    <path d={slabSidePath(cx, topY, bottomY, topRadius, bottomRadius)} fill={sideFill} stroke={stroke}
      strokeWidth={strokeWidth} strokeLinejoin="round" />
    <ellipse cx={cx} cy={topY} rx={topRadius} ry={topRadius * ISO_TILT} fill={topFill} stroke={stroke}
      strokeWidth={strokeWidth} />
  </g>
);

export type LatheProfile = (t: number) => number;

export type IsoLatheProps = {
  /** Centre of the base circle. */
  base: Point;
  height: number;
  /** Radius in px at height fraction t (0 = base, 1 = top). */
  profile: LatheProfile;
  /** 0..1 reveal from the base upward. */
  draw?: number;
  rings?: number;
  meridians?: number;
  /** Rotation of the meridian wires in radians (spins the wireframe). */
  rotation?: number;
  color?: string;
  clipId: string;
  /** Height fractions where bright slice contours are drawn. */
  sliceLines?: readonly number[];
  sliceColor?: string;
  /** Height fraction of a translucent cutting plane, or null. */
  plane?: number | null;
  opacity?: number;
};

const SAMPLES = 36;

/** Wireframe surface of revolution (e.g. a vase) with optional slice contours and cutting plane. */
export const IsoLathe: React.FC<IsoLatheProps> = ({
  base, height, profile, draw = 1, rings = 6, meridians = 8, rotation = 0, color = colors.cyan, clipId,
  sliceLines = [], sliceColor = colors.amber, plane = null, opacity = 1,
}) => {
  const yAt = (t: number) => base.y - t * height;
  const ts = Array.from({ length: SAMPLES + 1 }, (_, i) => i / SAMPLES);
  const side = (sign: 1 | -1) => ts.map((t) => `${(base.x + sign * profile(t)).toFixed(2)} ${yAt(t).toFixed(2)}`);
  const right = side(1), left = side(-1);
  const r0 = profile(0), r1 = profile(1);
  const silhouette = [
    `M ${left[0]}`,
    `A ${r0} ${r0 * ISO_TILT} 0 0 0 ${right[0]}`,
    ...right.slice(1).map((p) => `L ${p}`),
    `A ${r1} ${r1 * ISO_TILT} 0 0 0 ${left[SAMPLES]}`,
    ...left.slice(0, SAMPLES).reverse().map((p) => `L ${p}`),
    "Z",
  ].join(" ");
  const maxR = Math.max(...ts.map(profile));
  const clipTop = base.y + maxR * ISO_TILT + 4 - draw * (height + maxR * ISO_TILT * 2 + 8);
  const wire = (angle: number) => ts.map((t) => {
    const r = profile(t);
    return `${(base.x + r * Math.cos(angle)).toFixed(2)} ${(yAt(t) + r * ISO_TILT * Math.sin(angle)).toFixed(2)}`;
  });
  const ringTs = Array.from({ length: Math.max(0, rings - 1) }, (_, i) => (i + 1) / rings);
  return (
    <g opacity={opacity}>
      <clipPath id={clipId}>
        <rect x={base.x - maxR * 2} y={clipTop} width={maxR * 4} height={height * 2 + maxR * 2} />
      </clipPath>
      <g clipPath={`url(#${clipId})`}>
        <path d={silhouette} fill={color} fillOpacity={0.07} />
        {/* Far-side wires first, faint and dashed. */}
        {ringTs.map((t) => (
          <path key={`rb${t}`} d={halfEllipsePath({ x: base.x, y: yAt(t) }, profile(t), "back")} fill="none"
            stroke={color} strokeOpacity={0.28} strokeWidth={2} strokeDasharray="5 9" />
        ))}
        {Array.from({ length: meridians }, (_, j) => rotation + (j * 2 * Math.PI) / meridians)
          .filter((a) => Math.sin(a) <= 0)
          .map((a, j) => <path key={`mb${j}`} d={`M ${wire(a).join(" L ")}`} fill="none" stroke={color}
            strokeOpacity={0.22} strokeWidth={2} strokeDasharray="5 9" />)}
        {plane !== null ? (
          <ellipse cx={base.x} cy={yAt(plane)} rx={maxR * 1.45} ry={maxR * 1.45 * ISO_TILT} fill={sliceColor}
            fillOpacity={0.16} stroke={sliceColor} strokeWidth={3} strokeOpacity={0.85} />
        ) : null}
        {/* Near-side wires. */}
        {Array.from({ length: meridians }, (_, j) => rotation + (j * 2 * Math.PI) / meridians)
          .filter((a) => Math.sin(a) > 0)
          .map((a, j) => <path key={`mf${j}`} d={`M ${wire(a).join(" L ")}`} fill="none" stroke={color}
            strokeOpacity={0.35 + 0.5 * Math.sin(a)} strokeWidth={2.5} />)}
        {ringTs.map((t) => (
          <path key={`rf${t}`} d={halfEllipsePath({ x: base.x, y: yAt(t) }, profile(t), "front")} fill="none"
            stroke={color} strokeOpacity={0.6} strokeWidth={2.5} />
        ))}
        {sliceLines.map((t) => (
          <path key={`s${t}`} d={halfEllipsePath({ x: base.x, y: yAt(t) }, profile(t), "front")} fill="none"
            stroke={sliceColor} strokeWidth={3.5} strokeLinecap="round" />
        ))}
        <path d={silhouette} fill="none" stroke={color} strokeWidth={4} strokeLinejoin="round" />
        <ellipse cx={base.x} cy={yAt(1)} rx={r1} ry={r1 * ISO_TILT} fill={colors.background} fillOpacity={0.85}
          stroke={color} strokeWidth={4} />
      </g>
    </g>
  );
};

export type LayerState = "pending" | "active" | "done";

export type LayerStackProps = {
  cx: number;
  /** Screen y of the bottom rim centre of the lowest layer. */
  baseY: number;
  /** Bottom and top radius of each layer, lowest first. */
  layers: readonly { bottomRadius: number; topRadius: number }[];
  layerHeight: number;
  /** Extra vertical separation between layers (0 = compact solid). */
  gap: number;
  /** Number of layers built; a fractional part drops the next layer into place. */
  built: number;
  stateOf?: (index: number) => LayerState;
  /** Optional 0..1 crossfade of a layer to the active style (continuous highlight); pilot leaves it unset. */
  activeAmount?: (index: number) => number;
  glowFilter?: string;
};

const LAYER_STYLE = {
  pending: { stroke: colors.cyan, side: colors.surfaceRaised, top: "#2A3A55", glow: 0 },
  active: { stroke: colors.amber, side: "#3A2E1A", top: "#5C4313", glow: 1 },
  done: { stroke: colors.cyan, side: "#163848", top: "#1C4D5E", glow: 0 },
} as const;

/** Isometric stack of slabs that builds upward and can separate into an exploded view. */
export const LayerStack: React.FC<LayerStackProps> = ({
  cx, baseY, layers, layerHeight, gap, built, stateOf = () => "pending", activeAmount, glowFilter,
}) => (
  <g>
    {layers.map((layer, index) => {
      const enter = Math.min(1, Math.max(0, built - index));
      if (enter <= 0) return null;
      const drop = (1 - enter) ** 2 * 60;
      const bottomY = baseY - index * (layerHeight + gap) - drop;
      const style = LAYER_STYLE[stateOf(index)];
      const active = activeAmount ? Math.min(1, Math.max(0, activeAmount(index))) : 0;
      const slab = (s: (typeof LAYER_STYLE)[LayerState], opacity: number, glow: number) => (
        <IsoSlab cx={cx} bottomY={bottomY} topY={bottomY - layerHeight} topRadius={layer.topRadius}
          bottomRadius={layer.bottomRadius} sideFill={s.side} topFill={s.top} stroke={s.stroke}
          opacity={opacity} glowFilter={glowFilter} glow={glow} />
      );
      return (
        <g key={index}>
          {slab(style, enter, style.glow)}
          {active > 0 ? slab(LAYER_STYLE.active, enter * active, active) : null}
        </g>
      );
    })}
  </g>
);

/** Layer rims sampled from a lathe profile, so a compact stack matches the model's silhouette. */
export function layersFromProfile(profile: LatheProfile, count: number) {
  return Array.from({ length: count }, (_, i) => ({ bottomRadius: profile(i / count), topRadius: profile((i + 1) / count) }));
}
