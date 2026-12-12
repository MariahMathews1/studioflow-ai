/** Abstract instruction-mark geometry: bar lengths only, never real commands. Pure. */
import { seeded } from "../motion/geometry";

export type MarkBar = { readonly offset: number; readonly length: number };

/**
 * Two or three rounded bars filling at most `width`, deterministic per (seed, row).
 * They read as "a line of instructions" without implying any specific command.
 */
export function instructionBars(seed: number, row: number, width: number, gap = 16): MarkBar[] {
  const random = seeded(seed * 97 + row * 13 + 1);
  const count = random() < 0.45 ? 2 : 3;
  const weights = Array.from({ length: count }, (_, i) => (i === 0 ? 0.55 : 0.35) + random() * 0.6);
  const usable = width * (0.68 + random() * 0.3) - gap * (count - 1);
  const total = weights.reduce((a, b) => a + b, 0);
  let offset = 0;
  return weights.map((w) => {
    const length = (usable * w) / total;
    const bar = { offset, length };
    offset += length + gap;
    return bar;
  });
}
