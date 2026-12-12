import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ADAPTERS, renderElement } from "../src/composition/adapters";
import { CATALOG } from "../src/composition/catalog";
import { DEMOS, demoCompositionId } from "../src/composition/demos";
import {
  axisLabelRects, edgePoint, flowLayout, graphPlot, rectPx, sampledCurve, stackGeometry, toPx,
} from "../src/composition/layout";
import { CompositionRenderError, paintOrder, prepareComposition } from "../src/composition/prepare";
import {
  CompositionTimingError, beatAt, elementState, sceneAt, staggered, stepWindows, type Element,
} from "../src/composition/timeline";
import { LayerStack } from "../src/graphics";
import { COMPONENT_TYPES } from "../src/storyboard/components";

const demo = (id: string) => DEMOS.find((d) => d.id === id)!;
const clone = <T,>(value: T): T => JSON.parse(JSON.stringify(value)) as T;
const prepared = (id: string) => prepareComposition(demo(id).composition, demo(id).outline);
const element = (id: string, elementId: string): Element =>
  prepared(id).composition.scenes[0]!.elements.find((e) => e.element_id === elementId)!;
const markup = (node: React.ReactNode) => renderToStaticMarkup(<svg>{node}</svg>);

describe("timeline resolution from the storyboard outline", () => {
  const { timeline } = prepared("lidar-synthetic");

  it("tiles beats and scenes from cumulative durations", () => {
    expect(timeline.totalFrames).toBe(360);
    expect(timeline.scenes[0]!.beats.map((b) => [b.start, b.end])).toEqual([[0, 90], [90, 180], [180, 270], [270, 360]]);
  });

  it("selects scenes and beats with exclusive ends, clamped at the edges", () => {
    const scene = sceneAt(timeline, 200);
    expect(scene.sceneId).toBe("scene-01");
    expect(beatAt(scene, 89).beatId).toBe("scene-01-beat-01");
    expect(beatAt(scene, 90).beatId).toBe("scene-01-beat-02");
    expect(beatAt(scene, -5).beatId).toBe("scene-01-beat-01");
    expect(beatAt(scene, 999).beatId).toBe("scene-01-beat-04");
  });

  it("maps beat fractions to frame windows", () => {
    const windows = stepWindows(element("lidar-synthetic", "pulse"), timeline.scenes[0]!);
    expect(windows.map((w) => [w.step.operation, w.start, w.end])).toEqual([
      ["enter", 270, 279], ["move_along_path", 279, 351], ["exit", 351, 360]]);
  });

  it("rejects beats outside the scene and empty windows", () => {
    const bad = clone(element("lidar-synthetic", "pulse"));
    (bad.animations[0] as { beat_id: string }).beat_id = "scene-01-beat-09";
    expect(() => stepWindows(bad, timeline.scenes[0]!)).toThrow(CompositionTimingError);
    const empty = clone(element("lidar-synthetic", "pulse"));
    (empty.animations[0] as { end: number }).end = 0;
    expect(() => stepWindows(empty, timeline.scenes[0]!)).toThrow(CompositionTimingError);
  });
});

describe("element state", () => {
  const { timeline } = prepared("lidar-synthetic");
  const scene = timeline.scenes[0]!;
  const pulse = element("lidar-synthetic", "pulse");

  it("is visible from the first step until the exit ends, fading during exit", () => {
    expect(elementState(pulse, scene, 269).visible).toBe(false);
    expect(elementState(pulse, scene, 270).visible).toBe(true);
    expect(elementState(pulse, scene, 300).fade).toBe(1);
    const exiting = elementState(pulse, scene, 355);
    expect(exiting.visible).toBe(true);
    expect(exiting.fade).toBeGreaterThan(0);
    expect(exiting.fade).toBeLessThan(1);
    expect(elementState(pulse, scene, 360).visible).toBe(false);
  });

  it("splits repeated operations into continuous, monotonic parts across beats", () => {
    const split = clone(pulse) as Element;
    (split as { animations: unknown[] }).animations = [
      { operation: "move_along_path", beat_id: "scene-01-beat-03", start: 0.5, end: 1, easing: "linear", target: null },
      { operation: "move_along_path", beat_id: "scene-01-beat-04", start: 0, end: 0.5, easing: "linear", target: null },
    ];
    let previous = -1;
    for (let f = 220; f <= 330; f += 1) {
      const p = elementState(split, scene, f).progress("move_along_path");
      expect(p).toBeGreaterThanOrEqual(previous);
      if (previous >= 0) expect(p - previous).toBeLessThanOrEqual(1 / 90 + 1e-9);
      previous = p;
    }
    expect(elementState(split, scene, 270).progress("move_along_path")).toBeCloseTo(0.5);
    expect(previous).toBe(1);
  });

  it("hands highlight over between targets without jumps", () => {
    const graph = element("speed-graph", "graph");
    const graphScene = prepared("speed-graph").timeline.scenes[0]!;
    let last = { accel: 0, value: 0 };
    for (let f = 90; f < 180; f += 1) {
      const s = elementState(graph, graphScene, f);
      const now = { accel: s.highlight("accel"), value: s.highlight("value") };
      expect(Math.abs(now.accel - last.accel)).toBeLessThan(0.15);
      expect(Math.abs(now.value - last.value)).toBeLessThan(0.15);
      last = now;
    }
    expect(last.value).toBe(1);
    expect(last.accel).toBe(0);
  });

  it("staggers items across one progress, finishing together at 1", () => {
    expect([0, 1, 2, 3].map((i) => staggered(1, i, 4))).toEqual([1, 1, 1, 1]);
    expect(staggered(0, 0, 4)).toBe(0);
    expect(staggered(0.2, 0, 4)).toBeGreaterThan(staggered(0.2, 3, 4));
  });
});

describe("geometry", () => {
  const box = { x: 100, y: 200, width: 800, height: 400 };

  it("converts unit coordinates into the element box", () => {
    expect(toPx(box, { x: 0, y: 0 })).toEqual({ x: 100, y: 200 });
    expect(toPx(box, { x: 0.5, y: 1 })).toEqual({ x: 500, y: 600 });
    expect(rectPx(box, { x: 0.25, y: 0.5, width: 0.5, height: 0.25 })).toEqual({ x: 300, y: 400, width: 400, height: 100 });
  });

  it("finds connection anchors on part edges", () => {
    const rect = { x: 0, y: 0, width: 200, height: 100 };
    expect(edgePoint(rect, { x: 500, y: 50 })).toEqual({ x: 200, y: 50 });
    expect(edgePoint(rect, { x: 100, y: -300 }, 10)).toEqual({ x: 100, y: -10 });
  });

  it("lays out flow stages inside the box with arrow gaps", () => {
    const { nodes, arrows } = flowLayout(box, 3, "horizontal");
    expect(nodes[0]!.x).toBe(100);
    expect(nodes[2]!.x + nodes[2]!.width).toBeCloseTo(900);
    expect(arrows).toHaveLength(2);
    for (const a of arrows) expect(a.to.x).toBeGreaterThan(a.from.x);
  });

  it("insets graphs, interpolates samples and keeps exploded stacks in their box", () => {
    expect(graphPlot(box)).toEqual({ x: 170, y: 280, width: 670, height: 230 });
    const curve = sampledCurve([0, 1, 0]);
    expect([curve(0), curve(0.25), curve(0.5), curve(1), curve(2)]).toEqual([0, 0.5, 1, 0, 0]);
    const g = stackGeometry({ x: 240, y: 260, width: 600, height: 560 }, [0.9, 0.85, 0.7, 0.45], 8, 18);
    const top = g.baseY - 8 * g.layerHeight - 7 * 18 - g.layers[7]!.topRadius * 0.4;
    expect(top).toBeGreaterThanOrEqual(260 - 1e-9);
    expect(g.baseY + g.layers[0]!.bottomRadius * 0.4).toBeLessThanOrEqual(820 + 1e-9);
  });

  it("places axis labels where the validator checks them", () => {
    const rects = axisLabelRects({ x: 140, y: 400, width: 800, height: 800 }, { x: "X", y: "Y" });
    expect(rects.x.y).toBe(1214);
    expect(rects.y.x).toBe(86);
  });
});

describe("component adapters", () => {
  it("cover exactly the catalog component types", () => {
    expect(Object.keys(ADAPTERS).sort()).toEqual([...COMPONENT_TYPES].sort());
    expect(Object.keys(CATALOG.components).sort()).toEqual([...COMPONENT_TYPES].sort());
  });

  it("the demos exercise all ten component types and all eleven operations", () => {
    const types = new Set<string>();
    const ops = new Set<string>();
    for (const d of DEMOS) {
      for (const scene of prepared(d.id).composition.scenes) {
        for (const e of scene.elements) {
          types.add(e.component.type);
          for (const s of e.animations) ops.add(s.operation);
        }
      }
    }
    expect([...types].sort()).toEqual([...COMPONENT_TYPES].sort());
    expect([...ops].sort()).toEqual(Object.keys(CATALOG.operations).sort());
  });

  it("render every demo element deterministically at every tenth frame", () => {
    for (const d of DEMOS) {
      const { composition, timeline } = prepared(d.id);
      composition.scenes.forEach((scene, si) => {
        const window = timeline.scenes[si]!;
        for (let f = 0; f < window.end - window.start; f += 10) {
          for (const e of scene.elements) {
            const state = elementState(e, window, f);
            if (!state.visible) continue;
            const run = () => {
              const out = renderElement({ element: e, state, frame: f, fps: 30, id: `t-${e.element_id}` });
              expect(out.svg ?? out.html).toBeTruthy();
              return markup(<>{out.svg}{out.html}</>);
            };
            const first = run();
            expect(run()).toBe(first);
            expect(first).not.toMatch(/NaN|Infinity|undefined/);
          }
        }
      });
    }
  });

  it("map component properties onto primitive geometry", () => {
    const { timeline } = prepared("square-path");
    const marker = element("square-path", "marker");
    // End of move_along_path on a closed square: back at the first corner (0.2, 0.8) of the grid box.
    const state = elementState(marker, timeline.scenes[0]!, 260);
    const html = markup(renderElement({ element: marker, state, frame: 260, fps: 30, id: "m" }).svg);
    expect(html).toContain(`translate(${140 + 0.2 * 800} ${400 + 0.8 * 800})`);
    const flow = element("flow-diagram", "chain");
    const flowState = elementState(flow, prepared("flow-diagram").timeline.scenes[0]!, 150);
    const flowMarkup = markup(renderElement({ element: flow, state: flowState, frame: 150, fps: 30, id: "f" }).svg);
    for (const label of ["3D model", "Slicer", "G-code", "Firmware"]) expect(flowMarkup).toContain(label);
  });
});

describe("render preparation", () => {
  it("prepares every demo, ordered by layer, with Studio ids", () => {
    for (const d of DEMOS) {
      const p = prepared(d.id);
      expect(p.composition.is_synthetic_test_data).toBe(true);
      for (const scene of p.composition.scenes) {
        const layers = paintOrder(scene.elements).map((e) => e.layer);
        expect(layers).toEqual([...layers].sort((a, b) => a - b));
      }
      expect(demoCompositionId(d.id)).toMatch(/^Demo-[a-z-]+$/);
    }
    const scene = prepared("square-path").composition.scenes[0]!;
    expect(paintOrder([...scene.elements].reverse()).map((e) => e.element_id)).toEqual(["grid", "route", "marker"]);
  });

  it("fails clearly on invalid configurations, unsupported operations and missing timing", () => {
    const bad = clone(demo("flow-diagram").composition) as any;
    bad.scenes[0].elements[0].animations[1].operation = "type";
    expect(() => prepareComposition(bad, demo("flow-diagram").outline)).toThrow(/unsupported_animation/);
    const unknown = clone(demo("flow-diagram").composition) as any;
    unknown.scenes[0].elements[0].component.type = "hologram";
    expect(() => prepareComposition(unknown, demo("flow-diagram").outline)).toThrow(/unknown_component/);
    const timing = clone(demo("flow-diagram").composition) as any;
    timing.scenes[0].elements[0].start_frame = 12;
    expect(() => prepareComposition(timing, demo("flow-diagram").outline)).toThrow(CompositionRenderError);
    expect(() => prepareComposition(demo("flow-diagram").composition, null)).toThrow(/outline is required/);
    expect(() => prepareComposition(demo("flow-diagram").composition, demo("square-path").outline))
      .toThrow(/identity_mismatch/);
  });
});

describe("pilot compatibility", () => {
  it("LayerStack without activeAmount draws exactly one slab per built layer", () => {
    const props = { cx: 540, baseY: 1000, layers: [{ bottomRadius: 200, topRadius: 180 }, { bottomRadius: 180, topRadius: 150 }],
      layerHeight: 30, gap: 0, built: 2 };
    const plain = markup(<LayerStack {...props} />);
    expect(plain.match(/<ellipse/g)).toHaveLength(2);
    const highlighted = markup(<LayerStack {...props} activeAmount={(i) => (i === 1 ? 0.5 : 0)} />);
    expect(highlighted.match(/<ellipse/g)).toHaveLength(3);
  });
});
