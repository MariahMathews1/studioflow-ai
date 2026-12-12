/** StudioFlow channel design system (Phase 4.1). Pure data: safe to import in tests. */

export const colors = {
  background: "#0B1220",
  surface: "#1E293B",
  surfaceRaised: "#273449",
  cyan: "#22D3EE",
  purple: "#A78BFA",
  amber: "#F59E0B",
  text: "#F8FAFC",
  muted: "#64748B",
  line: "#334155",
} as const;

/** The storyboard ChannelStyle keys that must equal the renderer palette. */
export const storyboardPalette = {
  background: colors.background,
  surface: colors.surface,
  primary: colors.cyan,
  secondary: colors.purple,
  accent: colors.amber,
  text: colors.text,
  muted: colors.muted,
} as const;

export const fontFamily = "Inter, 'Helvetica Neue', Arial, sans-serif";

export const typography = {
  display: { size: 104, weight: 700, letterSpacing: -2 },
  heading: { size: 84, weight: 700, letterSpacing: -1 },
  body: { size: 56, weight: 600, letterSpacing: 0 },
  label: { size: 36, weight: 600, letterSpacing: 2 },
  minimum: 44,
} as const;

export const video = { width: 1080, height: 1920, fps: 30 } as const;
