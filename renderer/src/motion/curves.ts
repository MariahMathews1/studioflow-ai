/**
 * Illustrative motion profiles. Pure and mathematically consistent: slope is the
 * exact derivative of speed and position is its exact integral, so a graph,
 * its slope highlight and an object moved by `position` all agree.
 */
import { clamp } from "./easing";

export type MotionProfile = {
  /** Normalized speed 0..1 at normalized time t (0..1). */
  speed: (t: number) => number;
  /** d(speed)/dt in normalized units (the "acceleration" shown as slope). */
  slope: (t: number) => number;
  /** Normalized distance travelled 0..1 (integral of speed / total area). */
  position: (t: number) => number;
  readonly accelEnd: number;
  readonly decelStart: number;
};

/**
 * Trapezoidal speed profile: constant acceleration up to `accelEnd`, constant speed,
 * constant deceleration from `decelStart`. Values are illustrative, not measured.
 */
export function trapezoidProfile(accelEnd: number, decelStart: number): MotionProfile {
  if (!(accelEnd > 0 && accelEnd <= decelStart && decelStart < 1)) {
    throw new Error("trapezoidProfile needs 0 < accelEnd <= decelStart < 1");
  }
  const a = accelEnd, d = decelStart;
  const total = a / 2 + (d - a) + (1 - d) / 2;
  const speed = (t: number) => {
    const x = clamp(t);
    if (x < a) return x / a;
    if (x <= d) return 1;
    return (1 - x) / (1 - d);
  };
  const slope = (t: number) => {
    const x = clamp(t);
    if (x < a) return 1 / a;
    if (x <= d) return 0;
    return -1 / (1 - d);
  };
  const area = (t: number) => {
    const x = clamp(t);
    if (x < a) return (x * x) / (2 * a);
    if (x <= d) return a / 2 + (x - a);
    const tail = 1 - x;
    return total - (tail * tail) / (2 * (1 - d));
  };
  return { speed, slope, position: (t) => area(t) / total, accelEnd: a, decelStart: d };
}
