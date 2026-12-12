/**
 * Render preparation: a composition renders only after it passes the full validator
 * against its storyboard outline. Invalid input throws (no placeholder is drawn in its
 * place). Pure: no React or Remotion imports.
 */
import { StoryboardOutline, type VisualComposition } from "./schema.generated";
import { buildTimeline, type Element, type Timeline } from "./timeline";
import { validateComposition, type Issue } from "./validate";

export class CompositionRenderError extends Error {
  constructor(readonly issues: readonly Issue[], message?: string) {
    super(message ?? `Visual composition is not renderable: ${issues.slice(0, 6)
      .map((i) => `${i.code} at ${i.path}: ${i.message}`).join("; ")}${issues.length > 6 ? ` (+${issues.length - 6} more)` : ""}`);
  }
}

export type PreparedComposition = {
  readonly composition: VisualComposition;
  readonly outline: StoryboardOutline;
  readonly timeline: Timeline;
};

export function prepareComposition(composition: unknown, outline: unknown): PreparedComposition {
  if (outline === null || outline === undefined) {
    throw new CompositionRenderError([], "A storyboard outline is required: timing comes only from the storyboard.");
  }
  const parsedOutline = StoryboardOutline.safeParse(outline);
  if (!parsedOutline.success) {
    throw new CompositionRenderError(parsedOutline.error.issues.map((issue) => ({
      code: "schema", path: `outline.${issue.path.join(".")}`, message: issue.message })));
  }
  const report = validateComposition(composition, parsedOutline.data);
  if (!report.ok || !report.composition) throw new CompositionRenderError(report.issues);
  const timeline = buildTimeline(parsedOutline.data);
  return { composition: report.composition, outline: parsedOutline.data, timeline };
}

/** Paint order: ascending layer (unique per scene, enforced by the validator). */
export const paintOrder = (elements: readonly Element[]): Element[] => [...elements].sort((a, b) => a.layer - b.layer);
