"use client";

import { useMemo, useState } from "react";
import { compareRepetitions, type RepetitionRange } from "@/lib/studio-comparison";

export default function StudioComparison({ rows, annotations, onSeek }: {
  rows: Record<string, unknown>[]; annotations: RepetitionRange[]; onSeek: (frame: number) => void;
}) {
  const reps = useMemo(() => annotations.filter((a) => a.layer === "repetition"), [annotations]);
  const byFrame = useMemo(() => new Map(rows.map((row, index) => [Number(row.frameIndex ?? row.frame_id ?? index), row])), [rows]);
  const [referenceId, setReferenceId] = useState("");
  const reference = reps.find((r) => r.annotationId === referenceId) ?? reps[0];
  const comparisons = useMemo(() => reference ? reps.filter((r) => r.annotationId !== reference.annotationId)
    .map((rep) => ({ rep, ...compareRepetitions(byFrame, reference, rep) }))
    .sort((a, b) => (a.distanceDegrees ?? Infinity) - (b.distanceDegrees ?? Infinity)) : [], [byFrame, reps, reference]);
  const tracked = rows.filter((row) => row.posePresent === true).length;
  return <section className="surface-card px-5 py-6 md:px-8">
    <div className="text-sm font-semibold uppercase tracking-widest text-muted-foreground">Mode 4 · Review</div>
    <h2 className="text-2xl font-semibold">Movement comparison</h2>
    <p className="mt-2 text-sm text-muted-foreground">Exploratory comparison of annotated repetitions using joint angles at 16 relative time positions. Review labels and tracking before interpreting results.</p>
    <p className="mt-2 text-sm">Pose-present samples: {tracked} / {rows.length}</p>
    {!reps.length ? <p className="mt-3 text-sm text-muted-foreground">Add repetition annotations to compare movements.</p> : <>
      <label className="mt-4 flex items-center gap-2 text-sm">Reference repetition
        <select className="rounded-lg border px-3 py-2" value={reference?.annotationId ?? ""} onChange={(e) => setReferenceId(e.target.value)}>
          {reps.map((r) => <option key={r.annotationId} value={r.annotationId}>{r.annotationId} · {r.startFrame}–{r.endFrameExclusive - 1}</option>)}
        </select>
      </label>
      <div className="mt-3 flex flex-wrap gap-2">{comparisons.map(({ rep, distanceDegrees, coverage }) =>
        <button type="button" key={rep.annotationId} className="button-secondary" onClick={() => onSeek(rep.startFrame)}>
          {rep.annotationId} · {distanceDegrees === null ? "No shared data" : `${distanceDegrees.toFixed(1)}° RMS`} · {Math.round(coverage * 100)}% coverage
        </button>)}</div>
    </>}
  </section>;
}
