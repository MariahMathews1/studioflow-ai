/**
 * Renderer support for the storyboard component vocabulary. The types mirror
 * studioflow_ai/storyboard/contracts.py ComponentType.
 *
 * "implemented" means reusable, configurable primitives exist for the type. It does
 * NOT mean an arbitrary storyboard beat of that type renders automatically: a
 * scene still needs a composition with explicit geometry and a matching binding
 * (see resolve.ts). Pure data: safe to import in tests.
 */

export const COMPONENT_TYPES = [
  "animated_text", "coordinate_grid", "moving_object", "path_tracing", "layer_stack",
  "technical_diagram", "flow_diagram", "code_snippet", "motion_graph",
  "labeled_mechanical_illustration",
] as const;

export type ComponentType = (typeof COMPONENT_TYPES)[number];

export type ComponentSupport = {
  readonly status: "implemented" | "planned";
  /** Reusable React primitives that render this component type (src/graphics). */
  readonly primitives: readonly string[];
  /** Configuration a composition must supply; the storyboard does not carry it. */
  readonly requiredConfig: readonly string[];
};

export const COMPONENT_SUPPORT = {
  animated_text: { status: "implemented", primitives: ["AnimatedText"], requiredConfig: ["position", "size", "emphasis"] },
  coordinate_grid: {
    status: "implemented", primitives: ["CoordinateGrid", "Axes"], requiredConfig: ["bounds", "cell size", "points"],
  },
  moving_object: { status: "implemented", primitives: ["MovingMarker"], requiredConfig: ["route", "timing"] },
  path_tracing: { status: "implemented", primitives: ["TracedPath", "MovingMarker"], requiredConfig: ["points", "timing"] },
  layer_stack: { status: "implemented", primitives: ["LayerStack", "InstructionMarks"], requiredConfig: ["profile", "layer count"] },
  technical_diagram: {
    status: "implemented",
    primitives: ["IllustrationPanel", "TechLabel", "FilamentPrinter", "IsoSlab", "Motor", "TimingTicks"],
    requiredConfig: ["parts geometry", "labels"],
  },
  flow_diagram: { status: "implemented", primitives: ["DiagramNode", "Arrow"], requiredConfig: ["stage positions", "connections"] },
  code_snippet: { status: "implemented", primitives: ["CodeSnippet"], requiredConfig: ["tokens", "highlight mapping"] },
  motion_graph: {
    status: "implemented", primitives: ["MotionGraph"], requiredConfig: ["plot box", "curve function", "overlay timing"],
  },
  labeled_mechanical_illustration: {
    status: "implemented", primitives: ["MechanicalIllustration", "Motor"],
    requiredConfig: ["outline geometry", "movement path", "labels"],
  },
} as const satisfies Record<ComponentType, ComponentSupport>;

export type ImplementedComponentType = {
  [K in ComponentType]: (typeof COMPONENT_SUPPORT)[K]["status"] extends "implemented" ? K : never;
}[ComponentType];

export const isComponentType = (value: string): value is ComponentType =>
  (COMPONENT_TYPES as readonly string[]).includes(value);

export const isImplemented = (value: string): boolean =>
  isComponentType(value) && COMPONENT_SUPPORT[value].status === "implemented";
