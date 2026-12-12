/**
 * Storyboard component type → the reusable React primitives that render it.
 * Typed so that every "implemented" type in components.ts has implementations and
 * no planned type claims any. Compositions combine these with explicit geometry.
 */
import type React from "react";
import {
  AnimatedText, Arrow, Axes, CoordinateGrid, DiagramNode, FilamentPrinter, IllustrationPanel, InstructionMarks,
  IsoSlab, LayerStack, MovingMarker, TechLabel, TracedPath,
} from "../graphics";
import { COMPONENT_SUPPORT, type ImplementedComponentType } from "./components";

type AnyComponent = React.FC<any>;

export const COMPONENT_IMPLEMENTATIONS: Record<ImplementedComponentType, Readonly<Record<string, AnyComponent>>> = {
  animated_text: { AnimatedText },
  coordinate_grid: { CoordinateGrid, Axes },
  moving_object: { MovingMarker },
  path_tracing: { TracedPath, MovingMarker },
  layer_stack: { LayerStack, InstructionMarks },
  technical_diagram: { IllustrationPanel, TechLabel, FilamentPrinter, IsoSlab },
  flow_diagram: { DiagramNode, Arrow },
};

/** Names listed in COMPONENT_SUPPORT that have no React implementation (should be empty). */
export function missingImplementations(): string[] {
  const missing: string[] = [];
  for (const [type, support] of Object.entries(COMPONENT_SUPPORT)) {
    if (support.status !== "implemented") continue;
    const available = COMPONENT_IMPLEMENTATIONS[type as ImplementedComponentType];
    for (const name of support.primitives) if (!available[name]) missing.push(`${type}:${name}`);
  }
  return missing;
}
