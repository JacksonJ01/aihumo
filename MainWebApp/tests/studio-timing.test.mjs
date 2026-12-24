import test from "node:test";
import assert from "node:assert/strict";
import { rowTimeSeconds, recordingRows } from "../lib/studio-timing.ts";

test("normalizes seconds and milliseconds without treating null as zero", () => {
  assert.equal(rowTimeSeconds({ timestampMs: 1250 }, 9), 1.25);
  assert.equal(rowTimeSeconds({ timeElapsedS: 0, timestampMs: 1250 }, 9), 0);
  assert.equal(rowTimeSeconds({ timestampMs: null }, 9), 9);
  assert.equal(rowTimeSeconds({ timestampMs: Infinity }, 9), 9);
});

test("retains gaps and rejects samples outside the recording", () => {
  const rows = recordingRows([
    { frameIndex: 9, timestampMs: 90 },
    { frameIndex: 10, timestampMs: 110 },
    { frameIndex: 11, timestampMs: 510 },
    { frameIndex: 12, timestampMs: 999 },
  ], 100, 600);
  assert.deepEqual(rows.map(({ frameIndex, timeElapsedS }) => [frameIndex, timeElapsedS]), [[0, 0.01], [1, 0.41]]);
});
