import test from "node:test";
import assert from "node:assert/strict";
import { secondaryTime, sharedPrimaryRange } from "../lib/studio-alignment.ts";

test("maps secondary start and clock drift into primary time", () => {
  assert.equal(secondaryTime(2, 2, 500), 0);
  assert.ok(Math.abs(secondaryTime(12, 2, 1000) - 10.01) < 1e-9);
});
test("computes overlap and rejects invalid or disjoint recordings", () => {
  assert.deepEqual(sharedPrimaryRange(20, 10, 2, 0), { start: 2, end: 12 });
  assert.deepEqual(sharedPrimaryRange(20, 10, -2, 0), { start: 0, end: 8 });
  assert.equal(sharedPrimaryRange(20, 10, 30, 0), null);
  assert.equal(sharedPrimaryRange(20, 10, 0, -1000000), null);
});
