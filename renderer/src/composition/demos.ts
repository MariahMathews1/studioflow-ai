/**
 * The seven synthetic example compositions (contracts/visual/examples), registered as
 * development demonstrations in Remotion Studio. SYNTHETIC TEST DATA: unsuitable for
 * publication. Pure data: safe to import in tests.
 */
import animatedTextComposition from "../../../contracts/visual/examples/animated-text.composition.json";
import animatedTextOutline from "../../../contracts/visual/examples/animated-text.outline.json";
import flowComposition from "../../../contracts/visual/examples/flow-diagram.composition.json";
import flowOutline from "../../../contracts/visual/examples/flow-diagram.outline.json";
import layersComposition from "../../../contracts/visual/examples/layers-and-code.composition.json";
import layersOutline from "../../../contracts/visual/examples/layers-and-code.outline.json";
import lidarComposition from "../../../contracts/visual/examples/lidar-synthetic.composition.json";
import lidarOutline from "../../../contracts/visual/examples/lidar-synthetic.outline.json";
import graphComposition from "../../../contracts/visual/examples/speed-graph.composition.json";
import graphOutline from "../../../contracts/visual/examples/speed-graph.outline.json";
import squareComposition from "../../../contracts/visual/examples/square-path.composition.json";
import squareOutline from "../../../contracts/visual/examples/square-path.outline.json";
import technicalComposition from "../../../contracts/visual/examples/technical-illustration.composition.json";
import technicalOutline from "../../../contracts/visual/examples/technical-illustration.outline.json";

export type Demo = { readonly id: string; readonly composition: unknown; readonly outline: unknown };

export const DEMOS: readonly Demo[] = [
  { id: "animated-text", composition: animatedTextComposition, outline: animatedTextOutline },
  { id: "flow-diagram", composition: flowComposition, outline: flowOutline },
  { id: "square-path", composition: squareComposition, outline: squareOutline },
  { id: "speed-graph", composition: graphComposition, outline: graphOutline },
  { id: "technical-illustration", composition: technicalComposition, outline: technicalOutline },
  { id: "layers-and-code", composition: layersComposition, outline: layersOutline },
  { id: "lidar-synthetic", composition: lidarComposition, outline: lidarOutline },
];

/** Remotion composition id for a demo. */
export const demoCompositionId = (id: string): string => `Demo-${id}`;
