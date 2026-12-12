/**
 * TypeScript half of review-edit acceptance (Phase 5.5C). Python runs this file with
 * STUDIOFLOW_VALIDATE_INPUT ({composition, outline}) and STUDIOFLOW_VALIDATE_OUTPUT set;
 * it runs the renderer's own validator and pre-render preparation and writes the
 * verdict. Skipped in ordinary test runs (no environment variables).
 */
import { readFileSync, writeFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { prepareComposition } from "../src/composition/prepare";
import { validateComposition } from "../src/composition/validate";

const input = process.env.STUDIOFLOW_VALIDATE_INPUT;
const output = process.env.STUDIOFLOW_VALIDATE_OUTPUT;

describe.skipIf(!input || !output)("external composition validation", () => {
  it("validates and prepares the composition exactly as rendering would", () => {
    const { composition, outline } = JSON.parse(readFileSync(input!, "utf-8")) as { composition: unknown; outline: unknown };
    const report = validateComposition(composition, outline);
    let prepared = false;
    let prepareError: string | null = null;
    try {
      prepareComposition(composition, outline);
      prepared = true;
    } catch (error) {
      prepareError = error instanceof Error ? error.name : "Error";
    }
    writeFileSync(output!, JSON.stringify({ validator: "renderer/src/composition/validate.ts", ok: report.ok && prepared,
      codes: report.codes, issues: report.issues, prepared, prepare_error: prepareError }));
    expect(typeof report.ok).toBe("boolean");
  });
});
