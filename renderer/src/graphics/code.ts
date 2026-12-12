/** Pure helpers for code-like token lines (typewriter reveal). */

export type CodeToken = {
  readonly text: string;
  readonly tone?: "keyword" | "field" | "plain";
  /** Stable key for highlighting (e.g. "X"). */
  readonly key?: string;
};

/** Total characters in the lines, counting one separator between tokens and lines. */
export function codeLength(lines: readonly (readonly CodeToken[])[]): number {
  let total = 0;
  lines.forEach((line, li) => {
    if (li > 0) total += 1;
    line.forEach((token, ti) => { total += token.text.length + (ti > 0 ? 1 : 0); });
  });
  return total;
}

/** Visible characters of each token after `chars` characters have been typed. */
export function revealTokens(lines: readonly (readonly CodeToken[])[], chars: number): number[][] {
  let budget = Math.max(0, Math.floor(chars));
  return lines.map((line, li) => {
    if (li > 0) budget = Math.max(0, budget - 1);
    return line.map((token, ti) => {
      if (ti > 0) budget = Math.max(0, budget - 1);
      const shown = Math.min(token.text.length, budget);
      budget -= shown;
      return shown;
    });
  });
}

/** Tokenize a symbolic template such as "G1 [X] [Y]": first token is the keyword, bracketed ones are fields. */
export function templateTokens(template: string): CodeToken[] {
  return template.split(/\s+/).filter(Boolean).map((text, i) => {
    const field = /^\[([A-Za-z])\]$/.exec(text);
    if (field) return { text, tone: "field", key: field[1]!.toUpperCase() };
    return { text, tone: i === 0 ? "keyword" : "plain", key: text };
  });
}
