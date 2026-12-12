/**
 * Pilot scene compositions ("How does a 3D printer know where to move?") and their
 * bindings. Each renders only for the pilot script and the exact beat component
 * sequence it was designed for (see storyboard/resolve.ts); anything else falls
 * back to the labeled placeholder.
 */
import type React from "react";
import type { Scene } from "../../data/schema";
import type { SceneBinding } from "../../storyboard/resolve";
import { Scene01Opening } from "./Scene01Opening";
import { Scene02Slicing } from "./Scene02Slicing";
import { Scene03Toolpath } from "./Scene03Toolpath";
import { Scene04Coordinates } from "./Scene04Coordinates";
import { Scene05Firmware } from "./Scene05Firmware";
import { Scene06Motion } from "./Scene06Motion";

export const PILOT_SCRIPT_ID = "004ab1a8-1c9e-46ab-8d46-cc160d9e4d85";

export type SceneComposition = {
  readonly binding: SceneBinding;
  readonly Component: React.FC<{ scene: Scene }>;
};

export const PILOT_COMPOSITIONS: readonly SceneComposition[] = [
  {
    binding: { scriptId: PILOT_SCRIPT_ID, sceneId: "scene-01", components: ["moving_object"], minBeatFrames: [90] },
    Component: Scene01Opening,
  },
  {
    binding: {
      scriptId: PILOT_SCRIPT_ID, sceneId: "scene-02",
      components: ["technical_diagram", "flow_diagram", "layer_stack"], minBeatFrames: [110, 88, 80],
    },
    Component: Scene02Slicing,
  },
  {
    binding: {
      scriptId: PILOT_SCRIPT_ID, sceneId: "scene-03",
      components: ["animated_text", "coordinate_grid", "path_tracing", "path_tracing"], minBeatFrames: [80, 92, 60, 54],
    },
    Component: Scene03Toolpath,
  },
  {
    binding: {
      scriptId: PILOT_SCRIPT_ID, sceneId: "scene-04",
      components: ["code_snippet", "coordinate_grid", "code_snippet", "coordinate_grid", "coordinate_grid", "coordinate_grid"],
      minBeatFrames: [72, 64, 62, 76, 44, 50],
    },
    Component: Scene04Coordinates,
  },
  {
    binding: {
      scriptId: PILOT_SCRIPT_ID, sceneId: "scene-05",
      components: ["flow_diagram", "flow_diagram", "moving_object", "motion_graph", "motion_graph", "motion_graph"],
      minBeatFrames: [80, 72, 78, 52, 68, 64],
    },
    Component: Scene05Firmware,
  },
  {
    binding: {
      scriptId: PILOT_SCRIPT_ID, sceneId: "scene-06",
      components: ["flow_diagram", "technical_diagram", "labeled_mechanical_illustration", "flow_diagram", "flow_diagram"],
      minBeatFrames: [110, 88, 62, 96, 38],
    },
    Component: Scene06Motion,
  },
];
