/**
 * Component adapters: one per catalog component type, mapping validated props plus the
 * element's animation state onto the existing graphics primitives. Adapters only
 * translate (unit space → pixels, operations → primitive progress props); all drawing
 * stays in src/graphics. Each returns an SVG part (drawn in a full-frame canvas) and/or
 * an HTML part (for the HTML primitives), painted in that order within the element.
 */
import React from "react";
import {
  AnimatedText, Arrow, Axes, CodeSnippet, CoordinateGrid, DiagramNode, IllustrationPanel, LayerStack,
  MechanicalIllustration, MotionGraph, Motor, MovingMarker, TechLabel, TimingTicks, TracedPath,
} from "../graphics";
import { codeLength } from "../graphics/code";
import { colors, fontFamily } from "../design/tokens";
import { pointAlong } from "../motion/geometry";
import type { ComponentType } from "../storyboard/components";
import { CATALOG } from "./catalog";
import { center, edgePoint, flowLayout, graphPlot, rectPx, roleColor, sampledCurve, stackGeometry, toPx } from "./layout";
import { type Element, type ElementState, staggered } from "./timeline";
import { headlineLines } from "./validate";

export type AdapterInput<T extends ComponentType = ComponentType> = {
  readonly element: Element & { component: Extract<Element["component"], { type: T }> };
  readonly state: ElementState;
  /** Scene-local frame. */
  readonly frame: number;
  readonly fps: number;
  /** Prefix of this element's SVG filter ids (`${id}-glow`, `${id}-soft`). */
  readonly id: string;
};

export type AdapterOutput = { readonly svg?: React.ReactNode; readonly html?: React.ReactNode };
type Adapter<T extends ComponentType> = (input: AdapterInput<T>) => AdapterOutput;

/* --------------------------------------------------------------- adapters */

const animatedText: Adapter<"animated_text"> = ({ element, state, frame, fps }) => {
  const { box, component: c } = element;
  const size = CATALOG.text_styles[c.text_style];
  const enter = state.window("enter")!; // entrance is required to be "enter" for this type
  const words = c.text.split(" ").length;
  const lines = headlineLines(c.text, size, box.width) ?? 1;
  const textHeight = lines * size * CATALOG.text_metrics.headline_line_height
    + (lines - 1) * size * CATALOG.text_metrics.headline_row_gap_em;
  const emphasize = state.window("emphasize");
  return {
    html: (
      <AnimatedText text={c.text} frame={frame - enter.start} fps={fps} top={box.y + (box.height - textHeight) / 2}
        left={box.x} width={box.width} size={size} align={c.align} emphasis={c.emphasis_word}
        delay={0} staggerFrames={(enter.end - enter.start) / Math.max(1, words)}
        underline={emphasize ? [emphasize.start - enter.start, emphasize.end - enter.start] : null}
        opacity={state.fade} />
    ),
  };
};

const coordinateGrid: Adapter<"coordinate_grid"> = ({ element, state, frame, id }) => {
  const { box, component: c } = element;
  const draw = state.progress("enter");
  const reveal = state.progress("reveal_labels");
  const origin = { x: box.x, y: box.y + box.height };
  return {
    svg: (
      <g opacity={state.fade}>
        <CoordinateGrid x={box.x} y={box.y} width={box.width} height={box.height} cell={c.cell_px} draw={draw}
          majorEvery={c.major_every} />
        {c.axes ? <Axes origin={origin} xLength={box.width} yLength={box.height} draw={draw}
          labels={{ x: c.axes.x, y: c.axes.y }} /> : null}
        {c.points.map((point, i) => (
          <MovingMarker key={point.point_id} point={toPx(box, point.at)} frame={frame}
            appear={staggered(reveal, i, c.points.length)} glowFilter={`${id}-soft`} />
        ))}
      </g>
    ),
    html: c.points.map((point, i) => point.label === null ? null : (
      <TechLabel key={point.point_id} text={point.label} x={toPx(box, point.at).x} y={toPx(box, point.at).y - 60}
        appear={staggered(reveal, i, c.points.length) * state.fade} />
    )),
  };
};

const movingObject: Adapter<"moving_object"> = ({ element, state, frame, id }) => {
  const { box, component: c } = element;
  const points = c.path.map((p) => toPx(box, p));
  const at = points.length > 1 ? pointAlong(points, state.progress("move_along_path"), c.closed).point : points[0]!;
  const burst = state.progress("emphasize");
  return {
    svg: (
      <g opacity={state.fade}>
        <MovingMarker point={at} frame={frame} appear={state.has("enter") ? state.progress("enter") : 1}
          color={roleColor(c.color_role)} radius={c.radius_px} glowFilter={`${id}-soft`}
          burst={burst > 0 && burst < 1 ? burst : null} />
      </g>
    ),
  };
};

const pathTracing: Adapter<"path_tracing"> = ({ element, state, id }) => {
  const { box, component: c } = element;
  return {
    svg: (
      <g opacity={state.fade}>
        <TracedPath points={c.points.map((p) => toPx(box, p))} progress={state.progress("trace")} closed={c.closed}
          color={roleColor(c.color_role)} width={c.stroke_px} glowFilter={`${id}-soft`} ghost={c.ghost_opacity}
          emphasis={state.progress("emphasize")} />
      </g>
    ),
  };
};

const layerStack: Adapter<"layer_stack"> = ({ element, state, id }) => {
  const { box, component: c } = element;
  const g = stackGeometry(box, c.profile, c.layer_count, c.gap_px);
  const built = state.progress("build") * c.layer_count;
  return {
    svg: (
      <g opacity={state.fade}>
        <LayerStack cx={g.cx} baseY={g.baseY} layers={g.layers} layerHeight={g.layerHeight}
          gap={c.gap_px * state.progress("explode")} built={built}
          stateOf={(i) => (i < Math.floor(built) - 1 || built >= c.layer_count ? "done" : "pending")}
          activeAmount={(i) => state.highlight(String(i))} glowFilter={`${id}-glow`} />
      </g>
    ),
  };
};

const technicalDiagram: Adapter<"technical_diagram"> = ({ element, state, frame, id }) => {
  const { box, component: c } = element;
  const enter = state.progress("enter");
  const parts = new Map(c.parts.map((part) => [part.part_id, rectPx(box, part.rect)]));
  const appear = (i: number) => staggered(enter, i, c.parts.length + 1); // panel first, then parts
  const connect = state.progress("connect");
  const reveal = state.progress("reveal_labels");
  return {
    svg: (
      <g opacity={state.fade}>
        <IllustrationPanel x={box.x} y={box.y} width={box.width} height={box.height} appear={appear(0)}
          title={c.title ?? undefined} gizmo={c.gizmo} />
        {c.connections.map((link, i) => {
          const from = parts.get(link.from_id)!, to = parts.get(link.to_id)!;
          return (
            <Arrow key={i} from={edgePoint(from, center(to), 12)} to={edgePoint(to, center(from), 16)}
              progress={staggered(connect, i, c.connections.length)} glowFilter={`${id}-soft`} />
          );
        })}
        {c.parts.map((part, i) => {
          const r = parts.get(part.part_id)!;
          const active = state.highlight(part.part_id);
          const label = part.label === null ? null : (
            <text x={r.x + r.width / 2} y={r.y + r.height - 12} textAnchor="middle" fill={colors.text}
              fontFamily={fontFamily} fontWeight={700} fontSize={40} opacity={appear(i + 1)}>{part.label}</text>
          );
          if (part.kind === "node") {
            return (
              <DiagramNode key={part.part_id} center={center(r)} width={r.width} height={r.height} appear={appear(i + 1)}
                active={active} label={part.label ?? undefined} labelSize={CATALOG.text_metrics.label_font_px}
                glowFilter={`${id}-glow`} />
            );
          }
          const reserve = part.label === null ? 0 : 76;
          if (part.kind === "motor") {
            const size = 0.82 * Math.min(r.width, r.height - reserve);
            return (
              <g key={part.part_id}>
                <Motor center={{ x: r.x + r.width / 2, y: r.y + (r.height - reserve) / 2 }} size={size}
                  angle={30 * Math.floor(Math.max(0, frame) / 10)} appear={appear(i + 1)} active={active}
                  glowFilter={`${id}-soft`} />
                {label}
              </g>
            );
          }
          return (
            <g key={part.part_id}>
              <TimingTicks x={r.x} y={r.y + (r.height - reserve) / 2} width={r.width} count={6} lit={6 * active}
                appear={appear(i + 1)} height={Math.min(56, (r.height - reserve) * 0.6)} />
              {label}
            </g>
          );
        })}
      </g>
    ),
    html: c.callouts.map((callout, i) => (
      <TechLabel key={i} text={callout.text} x={toPx(box, callout.at).x} y={toPx(box, callout.at).y} tone={callout.tone}
        appear={staggered(reveal, i, c.callouts.length) * state.fade} />
    )),
  };
};

const flowDiagram: Adapter<"flow_diagram"> = ({ element, state, id }) => {
  const { box, component: c } = element;
  const { nodes, arrows } = flowLayout(box, c.stages.length, c.direction);
  const enter = state.progress("enter");
  const connect = state.progress("connect");
  return {
    svg: (
      <g opacity={state.fade}>
        {arrows.map((arrow, i) => (
          <Arrow key={i} from={arrow.from} to={arrow.to} progress={staggered(connect, i, arrows.length)} width={7}
            glowFilter={`${id}-soft`} />
        ))}
        {c.stages.map((stage, i) => (
          <DiagramNode key={stage.stage_id} center={center(nodes[i]!)} width={nodes[i]!.width} height={nodes[i]!.height}
            appear={staggered(enter, i, c.stages.length)} active={state.highlight(stage.stage_id)} label={stage.label}
            labelSize={CATALOG.text_metrics.stage_label_font_px} glowFilter={`${id}-glow`} />
        ))}
      </g>
    ),
  };
};

const codeSnippet: Adapter<"code_snippet"> = ({ element, state, frame }) => {
  const { box, component: c } = element;
  const lines = c.lines.map((line) => line.map((t) => ({ text: t.text, tone: t.tone, key: t.key ?? undefined })));
  const total = codeLength(lines);
  const color = roleColor(c.highlight_color_role);
  const strongest = Math.max(0, ...state.highlights.values());
  return {
    html: (
      <CodeSnippet x={box.x} y={box.y} width={box.width} lines={lines} frame={frame} fontSize={c.font_px}
        typed={state.has("type") ? state.progress("type") * total : total}
        appear={(state.has("enter") ? state.progress("enter") : 1) * state.fade}
        highlight={(token) => {
          const amount = token.key === undefined ? 0 : state.highlight(token.key);
          return amount > 0 ? { color, amount } : null;
        }}
        dimOthers={strongest} caption={c.caption ?? undefined} />
    ),
  };
};

const motionGraph: Adapter<"motion_graph"> = ({ element, state, id }) => {
  const { box, component: c } = element;
  const move = state.progress("move_along_path");
  return {
    svg: (
      <g opacity={state.fade}>
        <MotionGraph box={graphPlot(box)} curve={sampledCurve(c.samples)} axes={state.progress("enter")}
          draw={state.progress("trace")} xLabel={c.x_label} yLabel={c.y_label} color={roleColor(c.color_role)}
          glowFilter={`${id}-soft`}
          height={c.value_marker ? { t: c.value_marker.t, amount: state.highlight("value"),
            label: c.value_marker.label ?? undefined } : null}
          slopes={c.slopes.map((s) => ({ t0: s.t0, t1: s.t1, amount: state.highlight(s.slope_id), label: s.label ?? undefined }))}
          trace={state.has("move_along_path") && move > 0
            ? { t0: c.trace_from, t: c.trace_from + (1 - c.trace_from) * move, amount: Math.min(1, move * 6) } : null}
          dim={0.6 * Math.max(0, ...state.highlights.values())} />
      </g>
    ),
  };
};

const mechanical: Adapter<"labeled_mechanical_illustration"> = ({ element, state, frame, id }) => {
  const { box, component: c } = element;
  const reveal = state.progress("reveal_labels");
  return {
    svg: (
      <g opacity={state.fade}>
        <MechanicalIllustration x={box.x} y={box.y} width={box.width} height={box.height} outline={c.outline}
          path={c.path} draw={state.progress("enter")} progress={state.progress("move_along_path")} frame={frame}
          pathColor={roleColor(c.path_color_role)} glowFilter={`${id}-soft`} softFilter={`${id}-soft`}
          labels={c.labels.map((label, i) => ({ text: label.text, at: label.at, to: label.to ?? undefined,
            appear: staggered(reveal, i, c.labels.length) }))} />
      </g>
    ),
  };
};

/** Exhaustive by construction: a new component type fails type checking until it has an adapter. */
export const ADAPTERS: { readonly [T in ComponentType]: Adapter<T> } = {
  animated_text: animatedText,
  coordinate_grid: coordinateGrid,
  moving_object: movingObject,
  path_tracing: pathTracing,
  layer_stack: layerStack,
  technical_diagram: technicalDiagram,
  flow_diagram: flowDiagram,
  code_snippet: codeSnippet,
  motion_graph: motionGraph,
  labeled_mechanical_illustration: mechanical,
};

export function renderElement(input: AdapterInput): AdapterOutput {
  const adapter = ADAPTERS[input.element.component.type] as Adapter<ComponentType>;
  return adapter(input);
}
