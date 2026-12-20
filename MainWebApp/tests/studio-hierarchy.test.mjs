import test from "node:test";
import assert from "node:assert/strict";
import { compareIntervals, hierarchyWarnings } from "../lib/studio-hierarchy.ts";

const interval = (annotationId, layer, startFrame, endFrameExclusive, activity = "active", boundary = "frame_interval") =>
  ({ annotationId, layer, startFrame, endFrameExclusive, activity, boundary });

test("sorts parents before children at the same frame with stable IDs", () => {
  const activity = interval("A", "activity", 0, 300);
  const set = interval("B", "set", 0, 300);
  assert.deepEqual([set, activity].sort(compareIntervals), [activity, set]);
});

test("accepts nested intervals and flags crossing overlays and invalid single frames", () => {
  const items = [
    interval("A", "activity", 0, 300), interval("B", "activity", 300, 600),
    interval("C", "set", 0, 300), interval("D", "repetition", 10, 50),
    interval("E", "phase", 12, 30), interval("F", "form", 299, 302),
  ];
  assert.deepEqual(hierarchyWarnings(items), ["F: overlay crosses an activity boundary."]);
  assert.match(hierarchyWarnings([interval("G", "set", 0, 1, "active", "single_frame")]).join(" "), /single-frame.*containing activity/);
});
