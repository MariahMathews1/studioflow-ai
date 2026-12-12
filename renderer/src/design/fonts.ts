import { loadFont } from "@remotion/fonts";
import { staticFile } from "remotion";

/** Vendored Inter (OFL-1.1) from public/fonts; no runtime network font requests. */
const WEIGHTS = ["400", "600", "700"] as const;

export const fontsReady: Promise<void[]> = Promise.all(
  WEIGHTS.map((weight) =>
    loadFont({
      family: "Inter",
      url: staticFile(`fonts/inter-latin-${weight}-normal.woff2`),
      weight,
      format: "woff2",
    }),
  ),
);
