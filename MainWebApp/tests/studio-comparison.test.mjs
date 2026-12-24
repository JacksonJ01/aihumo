import test from "node:test";
import assert from "node:assert/strict";
import { compareRepetitions } from "../lib/studio-comparison.ts";

test("reports degree RMS and missing-data coverage independently", () => {
  const rows = [{ frameIndex: 0, angles: { leftElbow: 90 } }, { frameIndex: 1, angles: { leftElbow: 110 } }];
  const a = { annotationId: "A", layer: "repetition", startFrame: 0, endFrameExclusive: 1 };
  const b = { annotationId: "B", layer: "repetition", startFrame: 1, endFrameExclusive: 2 };
  assert.deepEqual(compareRepetitions(rows, a, b), { distanceDegrees: 20, coverage: 1 / 8 });
  assert.deepEqual(compareRepetitions([], a, b), { distanceDegrees: null, coverage: 0 });
});
