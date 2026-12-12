import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import type { Scene } from "../../data/schema";
import { colors, fontFamily } from "../../design/tokens";
import {
  AnimatedText, Canvas, CodeSnippet, GlowFilters, IllustrationPanel, TechLabel, codeLength, templateTokens,
} from "../../graphics";
import { clamp, easings, mix, progress, stagger, wave } from "../../motion/easing";
import type { Point } from "../../motion/geometry";
import { beatText, localBeats } from "../../storyboard/beats";
import {
  AXES3, AXIS_KEYS, CODE, DIAGRAMS, DIAGRAM_PANEL_HEIGHT, FIELD_COLORS, LINE, MAPPING_ROWS, REFERENCE_X, axisPoint,
  samplePoint, type AxisKey,
} from "./scene04Config";

const ID = "s04";

/** Splits "E: extrusion position" into ["E", "extrusion position"]. */
const mapping = (text: string): [string, string] => {
  const index = text.indexOf(":");
  return index < 0 ? [text, ""] : [text.slice(0, index).trim(), text.slice(index + 1).trim()];
};

/** Splits "Origin → target" into its two ends. */
const ends = (text: string): [string, string] => {
  const [a = "", b = ""] = text.split("→").map((s) => s.trim());
  return [a, b];
};

/**
 * Scene 04: the symbolic G1 template is typed and unpacked (X/Y/Z with matching
 * axes, then E and F), then two matching 1-D diagrams contrast an absolute reference
 * (fixed origin → target) with a relative one (current position → target). The
 * arrows are reference measurements, not travel paths: the current marker never moves.
 */
export const Scene04Coordinates: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const beats = localBeats(scene); // The binding guarantees exactly six beats.
  const b1 = beats[0]!, b2 = beats[1]!, b3 = beats[2]!, b4 = beats[3]!, b5 = beats[4]!, b6 = beats[5]!;
  const duration = scene.end_frame - scene.start_frame;
  const s2 = frame - b2.start, s3 = frame - b3.start, s4 = frame - b4.start, s5 = frame - b5.start, s6 = frame - b6.start;

  // Slide-up exit into Scene 05.
  const exit = progress(frame, duration - 10, duration, easings.inCubic);

  // Beats 1–3: the template.
  const tokens = templateTokens(beatText(b1, 1));
  const typed = codeLength([tokens]) * progress(frame, 22, 70);
  const codeIn = progress(frame, 12, 24, easings.outCubic);
  const toHeader = progress(s2, 0, 16, easings.inOutCubic);
  const codeOut = progress(s4, 0, 14, easings.inCubic);
  const codeY = mix(CODE.centerY, CODE.headerY, toHeader) - 60 * codeOut;
  const axesIn = progress(s2, 4, 22, easings.outCubic) * (1 - progress(s3, 0, 12, easings.inCubic));
  const axisLit = (key: AxisKey) => {
    const start = { X: 14, Y: 36, Z: 54 }[key];
    return s2 < 0 || s3 >= 12 ? 0 : progress(s2, start, start + 8, easings.outCubic);
  };
  const axisFocus = (key: AxisKey) => {
    const order = AXIS_KEYS.indexOf(key);
    const next = AXIS_KEYS[order + 1];
    const end = next ? { X: 14, Y: 36, Z: 54 }[next] : 999;
    return axisLit(key) * (s2 < end ? 1 : 0.55);
  };
  const mapIn = MAPPING_ROWS.map((_, i) => progress(s3, i === 0 ? 8 : 44, i === 0 ? 22 : 58, easings.outCubic)
    * (1 - codeOut));
  const highlight = (key: string) => {
    if (key === "X" || key === "Y" || key === "Z") return axisFocus(key);
    const row = MAPPING_ROWS.findIndex((r) => r.key === key);
    return row >= 0 ? mapIn[row]! : 0;
  };

  // Beats 4–6: the two reference diagrams.
  const diagramsIn = DIAGRAMS.map((_, i) => stagger(s4, 6, i, 8, 16));
  const lineDraw = progress(s4, 14, 40, easings.inOutCubic);
  const pointsIn = (["origin", "current", "target"] as const).map((_, i) => stagger(s4, 40, i, 10, 12, easings.outBack));
  const arrowDraw = [progress(s5, 8, 36, easings.inOutCubic), progress(s6, 8, 36, easings.inOutCubic)];
  const modeIn = [progress(s5, 0, 12, easings.outCubic), progress(s6, 0, 12, easings.outCubic)];
  // Focus: the relative diagram waits dimmed during beat 5; the absolute one dims during beat 6.
  const focus = [1 - 0.4 * progress(s6, 0, 12), 1 - 0.55 * progress(s5, 0, 10) * (1 - progress(s6, 0, 10))];

  return (
    <AbsoluteFill style={{ opacity: 1 - exit, transform: `translateY(${-90 * exit}px)` }}>
      <Canvas>
        <defs><GlowFilters prefix={ID} /></defs>
        {axesIn > 0 ? <AxesDiagram appear={axesIn} lit={axisLit} focus={axisFocus} frame={frame}
          labels={beatText(b2, 0).split(/\s+/)} /> : null}
        {MAPPING_ROWS.map((row, i) => mapIn[i]! > 0 ? (
          <MappingIcon key={row.key} which={row.key} center={{ x: 905, y: row.y }} appear={mapIn[i]!} frame={s3} />
        ) : null)}
        {s4 >= 0 ? DIAGRAMS.map((diagram, i) => (
          <ReferenceDiagram key={diagram.mode} index={i} appear={diagramsIn[i]!} lineDraw={lineDraw} pointsIn={pointsIn}
            arrow={arrowDraw[i]!} modeIn={modeIn[i]!} focus={focus[i]!} frame={frame}
            title={beatText(i === 0 ? b5 : b6, 0)} ends={ends(beatText(i === 0 ? b5 : b6, 1))} />
        )) : null}
      </Canvas>

      {/* Template and its attribution (beats 1–3). */}
      {codeOut < 1 ? (
        <>
          <TechLabel text={beatText(b1, 0)} x={CODE.x} y={codeY - 52} anchor="left" tone="source" size={40}
            appear={progress(frame, 6, 18, easings.outCubic) * (1 - codeOut)} />
          <CodeSnippet x={CODE.x} y={codeY} width={CODE.width} lines={[tokens]} typed={typed} frame={frame}
            fontSize={CODE.fontSize} appear={codeIn * (1 - codeOut)} caption="SYMBOLIC TEMPLATE" showCaret={s2 < 0}
            dimOthers={s2 >= 0 ? 0.6 : 0}
            highlight={(token) => {
              const amount = token.key ? highlight(token.key) : 0;
              return amount > 0 && token.key ? { color: FIELD_COLORS[token.key] ?? colors.cyan, amount } : null;
            }} />
        </>
      ) : null}
      {MAPPING_ROWS.map((row, i) => {
        const [key, meaning] = mapping(beatText(b3, i));
        return mapIn[i]! > 0 ? (
          <MappingCard key={row.key} y={row.y} appear={mapIn[i]!} fieldKey={key} meaning={meaning}
            color={FIELD_COLORS[key] ?? colors.cyan} />
        ) : null;
      })}
      {s4 >= 0 ? <AnimatedText text={beatText(b4, 0)} frame={s4} fps={fps} top={250} size={84} emphasis={1}
        underline={[14, 28]} /> : null}
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ beat 2 */

const AxesDiagram: React.FC<{
  appear: number; lit: (k: AxisKey) => number; focus: (k: AxisKey) => number; frame: number; labels: readonly string[];
}> = ({ appear, lit, focus, frame, labels }) => {
  const { floor, point } = samplePoint();
  const o = AXES3.origin;
  const component = (key: AxisKey) => axisPoint(key, AXES3.sample[key]);
  return (
    <g opacity={appear}>
      {/* Faint floor plane between X and Y. */}
      <path d={`M ${o.x} ${o.y} L ${axisPoint("X", 1).x} ${axisPoint("X", 1).y} L ${axisPoint("X", 1).x + axisPoint("Y", 1).x - o.x} ${axisPoint("X", 1).y + axisPoint("Y", 1).y - o.y} L ${axisPoint("Y", 1).x} ${axisPoint("Y", 1).y} Z`}
        fill={colors.surface} opacity={0.55} stroke={colors.line} strokeWidth={2} />
      {AXIS_KEYS.map((key, i) => {
        const tip = axisPoint(key, appear);
        const color = FIELD_COLORS[key]!;
        const on = lit(key);
        const label = axisPoint(key, 1.16);
        return (
          <g key={key}>
            <line x1={o.x} y1={o.y} x2={tip.x} y2={tip.y} stroke={colors.muted} strokeWidth={6} strokeLinecap="round" />
            <line x1={o.x} y1={o.y} x2={o.x + (tip.x - o.x) * on} y2={o.y + (tip.y - o.y) * on} stroke={color}
              strokeWidth={10} strokeLinecap="round" opacity={0.4 + 0.6 * focus(key)} />
            <text x={label.x} y={label.y + 20} textAnchor="middle" fontFamily={fontFamily} fontSize={64} fontWeight={700}
              fill={on > 0.05 ? color : colors.muted}>{labels[i] ?? key}</text>
            {/* The sample point's component along this axis. */}
            {on > 0 ? (
              <circle cx={component(key).x} cy={component(key).y} r={12 + 3 * wave(frame, 20)} fill={color}
                opacity={on} />
            ) : null}
          </g>
        );
      })}
      {/* Projection of an illustrative point onto the axes. */}
      <g stroke={colors.text} strokeWidth={3} strokeDasharray="6 10" opacity={0.55 * Math.max(lit("X"), lit("Y"), lit("Z"))}>
        <line x1={point.x} y1={point.y} x2={floor.x} y2={floor.y} />
        <line x1={floor.x} y1={floor.y} x2={component("X").x} y2={component("X").y} />
        <line x1={floor.x} y1={floor.y} x2={component("Y").x} y2={component("Y").y} />
        <line x1={point.x} y1={point.y} x2={component("Z").x} y2={component("Z").y} />
      </g>
      <circle cx={point.x} cy={point.y} r={18} fill={colors.text} opacity={Math.max(lit("X"), lit("Y"), lit("Z"))} />
      <circle cx={o.x} cy={o.y} r={10} fill={colors.text} />
    </g>
  );
};

/* ------------------------------------------------------------------ beat 3 */

const MappingCard: React.FC<{ y: number; appear: number; fieldKey: string; meaning: string; color: string }> = ({
  y, appear, fieldKey, meaning, color,
}) => (
  <div style={{
    position: "absolute", left: 72, top: y - 95, width: 936, height: 190, borderRadius: 28,
    background: "rgba(15, 23, 42, 0.86)", border: `2px solid ${colors.line}`, opacity: appear,
    transform: `translateX(${(1 - appear) * -40}px)`, display: "flex", alignItems: "center", gap: 26, paddingLeft: 36,
  }}>
    <div style={{ width: 120, height: 120, borderRadius: 24, display: "flex", alignItems: "center", justifyContent: "center",
      fontSize: 76, fontWeight: 700, color, background: `${color}22`, boxShadow: `inset 0 0 0 3px ${color}, 0 0 30px ${color}44` }}>
      {fieldKey}
    </div>
    <div style={{ fontSize: 56, color: colors.muted, fontWeight: 700 }}>→</div>
    <div style={{ fontSize: 52, fontWeight: 700, color: colors.text, maxWidth: 470, lineHeight: 1.1 }}>{meaning}</div>
  </div>
);

/** Small animated glyphs: E → filament leaving a nozzle as a growing bead; F → a speed gauge. */
const MappingIcon: React.FC<{ which: string; center: Point; appear: number; frame: number }> = ({ which, center, appear, frame }) => {
  if (which === "E") {
    const bead = clamp((frame - 10) / 40);
    return (
      <g transform={`translate(${center.x} ${center.y})`} opacity={appear}>
        <line x1={0} y1={-70} x2={0} y2={-30} stroke={colors.purple} strokeWidth={6} strokeLinecap="round" />
        <rect x={-26} y={-34} width={52} height={30} rx={6} fill={colors.surface} stroke={colors.amber} strokeWidth={3} />
        <path d="M -14 -4 L 14 -4 L 0 18 Z" fill={colors.amber} />
        <line x1={-60} y1={44} x2={-60 + 120 * bead} y2={44} stroke={colors.amber} strokeWidth={12} strokeLinecap="round" />
        <line x1={-70} y1={56} x2={70} y2={56} stroke={colors.line} strokeWidth={4} strokeLinecap="round" />
      </g>
    );
  }
  const needle = -150 + 120 * easings.inOutSine(clamp((frame - 46) / 20));
  const rad = (needle * Math.PI) / 180;
  return (
    <g transform={`translate(${center.x} ${center.y + 24})`} opacity={appear}>
      <path d="M -62 0 A 62 62 0 0 1 62 0" fill="none" stroke={colors.line} strokeWidth={10} strokeLinecap="round" />
      <path d={`M -62 0 A 62 62 0 0 1 ${(62 * Math.cos(rad)).toFixed(2)} ${(62 * Math.sin(rad)).toFixed(2)}`} fill="none"
        stroke={colors.cyan} strokeWidth={10} strokeLinecap="round" />
      <line x1={0} y1={0} x2={52 * Math.cos(rad)} y2={52 * Math.sin(rad)} stroke={colors.text} strokeWidth={6} strokeLinecap="round" />
      <circle r={9} fill={colors.text} />
    </g>
  );
};

/* -------------------------------------------------------------- beats 4–6 */

type RefKey = keyof typeof REFERENCE_X;
const REF_COLORS: Record<RefKey, string> = { origin: colors.purple, current: colors.amber, target: colors.cyan };
const REF_LABELS: Record<RefKey, string> = { origin: "Origin", current: "Current", target: "Target" };

const ReferenceDiagram: React.FC<{
  index: number; appear: number; lineDraw: number; pointsIn: readonly number[]; arrow: number; modeIn: number;
  focus: number; frame: number; title: string; ends: [string, string];
}> = ({ index, appear, lineDraw, pointsIn, arrow, modeIn, focus, frame, title, ends: [fromText, toText] }) => {
  const diagram = DIAGRAMS[index]!;
  const y = diagram.axisY;
  const from = diagram.from as RefKey;
  const color = REF_COLORS[from];
  const x0 = REFERENCE_X[from];
  const x1 = REFERENCE_X.target;
  const arrowY = y - 92;
  const tip = x0 + (x1 - x0) * arrow;
  const emphasis = arrow > 0 ? 1 - progress(arrow, 0.85, 1) * 0.4 : modeIn;
  return (
    <g opacity={appear * focus}>
      <IllustrationPanel x={72} y={diagram.panelY} width={936} height={DIAGRAM_PANEL_HEIGHT} appear={appear}
        accent={modeIn > 0 ? color : colors.muted} />
      {/* Axis */}
      <line x1={LINE.left} y1={y} x2={LINE.left + (LINE.right - LINE.left) * lineDraw} y2={y} stroke={colors.muted}
        strokeWidth={6} strokeLinecap="round" />
      {lineDraw > 0.95 ? <path d={`M ${LINE.right - 18} ${y - 12} L ${LINE.right} ${y} L ${LINE.right - 18} ${y + 12}`}
        fill="none" stroke={colors.muted} strokeWidth={6} strokeLinecap="round" strokeLinejoin="round" /> : null}
      {(Object.keys(REFERENCE_X) as RefKey[]).map((key, i) => (
        <ReferencePoint key={key} kind={key} x={REFERENCE_X[key]} y={y} appear={pointsIn[i]!}
          pulse={key === from ? emphasis * (modeIn > 0 ? 1 : 0) : 0} frame={frame} />
      ))}
      {/* Title and reference text appear with the mode's beat. */}
      {modeIn > 0 ? (
        <g opacity={modeIn} fontFamily={fontFamily}>
          <text x={110} y={diagram.panelY + 76} fill={color} fontSize={60} fontWeight={700}>{title}</text>
          <text x={970} y={diagram.panelY + 74} textAnchor="end" fill={colors.text} fontSize={44} fontWeight={600}>
            <tspan fill={color}>{fromText}</tspan> → <tspan fill={colors.cyan}>{toText}</tspan>
          </text>
        </g>
      ) : null}
      {/* Reference measurement: start bar, dimension line, arrowhead at the target. */}
      {arrow > 0 ? (
        <g stroke={color} strokeLinecap="round" strokeLinejoin="round" fill="none">
          <line x1={x0} y1={arrowY - 22} x2={x0} y2={arrowY + 22} strokeWidth={7} />
          <line x1={x0} y1={arrowY + 24} x2={x0} y2={y - 26} strokeWidth={3} strokeDasharray="3 9" />
          <line x1={x0} y1={arrowY} x2={tip} y2={arrowY} strokeWidth={8} />
          <path d={`M ${tip - 22} ${arrowY - 14} L ${tip} ${arrowY} L ${tip - 22} ${arrowY + 14}`} strokeWidth={8} />
          {arrow >= 1 ? <line x1={x1} y1={arrowY + 24} x2={x1} y2={y - 26} strokeWidth={3} strokeDasharray="3 9" /> : null}
        </g>
      ) : null}
    </g>
  );
};

const ReferencePoint: React.FC<{ kind: RefKey; x: number; y: number; appear: number; pulse: number; frame: number }> = ({
  kind, x, y, appear, pulse, frame,
}) => {
  if (appear <= 0) return null;
  const color = REF_COLORS[kind];
  const ring = pulse > 0 ? 34 + 8 * (0.5 + 0.5 * wave(frame, 16)) : 0;
  return (
    <g transform={`translate(${x} ${y}) scale(${appear})`}>
      {ring > 0 ? <circle r={ring} fill="none" stroke={color} strokeWidth={4} opacity={0.8 * pulse} /> : null}
      {kind === "origin" ? (
        <g>
          <rect x={-17} y={-17} width={34} height={34} rx={4} fill={color} transform="rotate(45)" />
          <line x1={0} y1={-40} x2={0} y2={40} stroke={color} strokeWidth={4} opacity={0.6} />
        </g>
      ) : kind === "current" ? (
        <g>
          <path d="M -20 -46 L 20 -46 L 0 -12 Z" fill={color} />
          <circle r={11} fill={color} />
          <circle r={4} fill="#FFF7E6" />
        </g>
      ) : (
        <g stroke={color} strokeWidth={4} strokeLinecap="round" fill="none">
          <circle r={20} />
          <line x1={-34} x2={-24} y1={0} y2={0} /><line x1={24} x2={34} y1={0} y2={0} />
          <line y1={-34} y2={-24} x1={0} x2={0} /><line y1={24} y2={34} x1={0} x2={0} />
          <circle r={6} fill={color} stroke="none" />
        </g>
      )}
      <text y={74} textAnchor="middle" fontFamily={fontFamily} fontSize={40} fontWeight={600}
        fill={pulse > 0 ? color : colors.text}>{REF_LABELS[kind]}</text>
    </g>
  );
};
