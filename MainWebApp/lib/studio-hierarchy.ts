type Layer = "activity" | "set" | "repetition" | "phase" | "form" | "other";
type Interval = { annotationId: string; layer: Layer; startFrame: number; endFrameExclusive: number; activity: string; boundary: string };
const order: Record<Layer, number> = { activity: 0, set: 1, repetition: 2, phase: 3, form: 4, other: 5 };

export function compareIntervals(a: Interval, b: Interval) {
  return a.startFrame - b.startFrame || order[a.layer] - order[b.layer] ||
    a.endFrameExclusive - b.endFrameExclusive || a.annotationId.localeCompare(b.annotationId);
}

/** Draft warnings keep overlays separate from the containment hierarchy. */
export function hierarchyWarnings(items: Interval[]) {
  const warnings: string[] = [];
  const parents: Partial<Record<Layer, Layer>> = { set: "activity", repetition: "set", phase: "repetition" };
  const contains = (outer: Interval, inner: Interval) =>
    outer.startFrame <= inner.startFrame && outer.endFrameExclusive >= inner.endFrameExclusive;
  for (const item of items) {
    if (item.startFrame < 0 || item.endFrameExclusive <= item.startFrame) warnings.push(`${item.annotationId}: invalid frame range.`);
    if (item.boundary === "single_frame" && (item.layer !== "form" || item.endFrameExclusive !== item.startFrame + 1))
      warnings.push(`${item.annotationId}: single-frame boundaries are reserved for form observations.`);
    const parent = parents[item.layer];
    if (parent && !items.some((candidate) => candidate.layer === parent && contains(candidate, item)))
      warnings.push(`${item.annotationId}: no containing ${parent} interval.`);
    if (item.layer === "repetition" && !items.some((candidate) => candidate.layer === "activity" && candidate.activity === "active" && contains(candidate, item)))
      warnings.push(`${item.annotationId}: repetition is outside active activity.`);
    if ((item.layer === "form" || item.layer === "other") && items.some((candidate) =>
      candidate.layer === "activity" && candidate.startFrame < item.endFrameExclusive &&
      item.startFrame < candidate.endFrameExclusive && !contains(candidate, item)))
      warnings.push(`${item.annotationId}: overlay crosses an activity boundary.`);
  }
  return warnings;
}
