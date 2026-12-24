/** Browser capture samples use monotonic milliseconds; annotation times use seconds. */
export function rowTimeSeconds(row: Record<string, unknown>, fallback: number): number {
  for (const key of ["timeElapsedS", "timestampS", "timestamp_s"]) {
    const value = row[key];
    if (typeof value === "number" && Number.isFinite(value) && value >= 0) return value;
  }
  const milliseconds = row.timestampMs;
  return typeof milliseconds === "number" && Number.isFinite(milliseconds) && milliseconds >= 0
    ? milliseconds / 1000 : fallback;
}

export type CapturedSample = {
  frameIndex: number;
  timestampMs: number;
  [key: string]: unknown;
};

/** Preserve elapsed time, including gaps when the pose was not detected. */
export function recordingRows<T extends CapturedSample>(samples: T[], startMs: number, endMs: number) {
  return samples
    .filter((sample) => Number.isFinite(sample.timestampMs) && sample.timestampMs >= startMs && sample.timestampMs <= endMs)
    .map((sample, index) => ({
      ...sample,
      frameIndex: index,
      timestampMs: sample.timestampMs - startMs,
      timeElapsedS: (sample.timestampMs - startMs) / 1000,
    }));
}
