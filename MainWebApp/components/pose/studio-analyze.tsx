"use client";

import { useEffect, useRef, useState } from "react";

export default function StudioAnalyze({ file, hasAnnotations, onComplete }: {
  file: File | null; hasAnnotations: boolean;
  onComplete: (result: { rows: Record<string, unknown>[]; fps: number; duration: number }) => void;
}) {
  const controller = useRef<AbortController | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [message, setMessage] = useState("");
  useEffect(() => () => { controller.current?.abort(); controller.current = null; }, [file]);
  const start = async () => {
    if (!file || controller.current || hasAnnotations) return;
    const current = new AbortController();
    controller.current = current; setProgress(0); setMessage("");
    try {
      const { analyzeStudioVideo } = await import("@/lib/studio-video-analysis");
      const result = await analyzeStudioVideo(file, current.signal, setProgress);
      if (!current.signal.aborted) { onComplete(result); setMessage("Analysis complete. Samples use a 15 Hz time grid."); }
    } catch (error) {
      if (!current.signal.aborted) setMessage(error instanceof Error ? error.message : "Analysis failed.");
    } finally {
      if (controller.current === current) { controller.current = null; setProgress(null); }
    }
  };
  return <div className="mt-4 flex flex-wrap items-center gap-3">
    <button type="button" className="button-secondary" disabled={!file || hasAnnotations || progress !== null} onClick={() => void start()}>Analyze local video</button>
    {progress !== null && <button type="button" className="button-secondary" onClick={() => { controller.current?.abort(); setMessage("Analysis cancelled."); }}>Cancel · {Math.round(progress * 100)}%</button>}
    <span className="text-sm text-muted-foreground" role="status">{message || (hasAnnotations ? "Export existing annotations before starting a new analysis." : "Local sampling at 15 Hz, up to ten minutes.")}</span>
  </div>;
}
