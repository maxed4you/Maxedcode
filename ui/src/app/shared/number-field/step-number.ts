/** A number one step up or down, inside its limits, without the tail of a sum of fractions (0.1 + 0.2). */
export function stepNumber(now: number, step: number, min: number, max: number): number {
  const places = String(Math.abs(step)).split('.')[1]?.length ?? 0;
  return Number(Math.max(min, Math.min(max, now + step)).toFixed(places));
}
