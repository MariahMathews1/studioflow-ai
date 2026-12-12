import React from "react";

/** Shared glow filters, namespaced per scene: `${prefix}-glow` (wide) and `${prefix}-soft`. */
export const GlowFilters: React.FC<{ prefix: string }> = ({ prefix }) => (
  <>
    <filter id={`${prefix}-glow`} x="-50%" y="-50%" width="200%" height="200%">
      <feGaussianBlur stdDeviation="9" />
    </filter>
    <filter id={`${prefix}-soft`} x="-50%" y="-50%" width="200%" height="200%">
      <feGaussianBlur stdDeviation="4" />
    </filter>
  </>
);

/** A full-frame SVG layer in the 1080 × 1920 composition coordinate system. */
export const Canvas: React.FC<{ children: React.ReactNode; opacity?: number }> = ({ children, opacity = 1 }) => (
  <svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{ position: "absolute", opacity }}>
    {children}
  </svg>
);
