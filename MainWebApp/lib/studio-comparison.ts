import type { JointAngleKey } from "@/lib/pose";

const joints: JointAngleKey[] = ["leftElbow", "rightElbow", "leftShoulder", "rightShoulder", "leftHip", "rightHip", "leftKnee", "rightKnee"];
export type RepetitionRange = { annotationId: string; layer: string; startFrame: number; endFrameExclusive: number };
type Row = Record<string, unknown>;

/** Compare matching relative positions in two annotated repetitions.
 * Missing joints are omitted; coverage is returned alongside the distance.
 */
export function compareRepetitions(rows: Row[] | Map<number, Row>, first: RepetitionRange, second: RepetitionRange, samples = 16) {
  const byFrame = rows instanceof Map ? rows : new Map(rows.map((row, index) => [Number(row.frameIndex ?? row.frame_id ?? index), row]));
  if (!Number.isInteger(samples) || samples < 1) throw new Error("Sample count must be a positive integer.");
  let squared = 0, count = 0;
  const valueAt = (range: RepetitionRange, position: number, joint: JointAngleKey) => {
    const frame = Math.round(range.startFrame + position * Math.max(0, range.endFrameExclusive - range.startFrame - 1));
    const row = byFrame.get(frame);
    const angles = row?.angles && typeof row.angles === "object" ? row.angles as Row : row;
    const value = angles?.[joint];
    return typeof value === "number" && Number.isFinite(value) ? value : null;
  };
  for (let i = 0; i < samples; i++) {
    const position = samples > 1 ? i / (samples - 1) : 0;
    for (const joint of joints) {
      const a = valueAt(first, position, joint), b = valueAt(second, position, joint);
      if (a === null || b === null) continue;
      squared += (a - b) ** 2; count++;
    }
  }
  return { distanceDegrees: count ? Math.sqrt(squared / count) : null, coverage: count / (samples * joints.length) };
}
