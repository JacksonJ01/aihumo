/** Offset is the secondary video's start on the primary timeline, in seconds.
 * Positive ppm means the secondary clock advances faster than the primary.
 */
export function secondaryTime(primarySeconds: number, offsetSeconds: number, driftPpm: number) {
  return (primarySeconds - offsetSeconds) * (1 + driftPpm / 1_000_000);
}

export function sharedPrimaryRange(primaryDuration: number, secondaryDuration: number, offset: number, driftPpm: number) {
  const rate = 1 + driftPpm / 1_000_000;
  if (![primaryDuration, secondaryDuration, offset, rate].every(Number.isFinite) ||
      primaryDuration < 0 || secondaryDuration < 0 || rate <= 0) return null;
  const start = Math.max(0, offset);
  const end = Math.min(primaryDuration, offset + secondaryDuration / rate);
  return end > start ? { start, end } : null;
}
