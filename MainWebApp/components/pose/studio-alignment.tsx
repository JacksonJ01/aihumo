"use client";

import { useEffect, useRef, useState, type RefObject } from "react";
import { secondaryTime, sharedPrimaryRange } from "@/lib/studio-alignment";

export type AlignmentSettings = { offsetSeconds: number; driftPpm: number; secondaryName: string };
export function StudioAlignmentControls({ value, onChange, layout, onLayout }: {
  value: AlignmentSettings; onChange: (value: AlignmentSettings) => void;
  layout: "vertical" | "horizontal"; onLayout: (value: "vertical" | "horizontal") => void;
}) {
  return <div className="mt-4 flex flex-wrap items-end gap-3 rounded-xl border p-3">
    <label className="grid gap-1 text-sm">Offset (seconds)<input className="w-32 rounded-lg border px-2 py-1" type="number" step="0.001" value={value.offsetSeconds}
      onChange={(e) => onChange({ ...value, offsetSeconds: Number(e.target.value) || 0 })} /></label>
    <label className="grid gap-1 text-sm">Clock drift (ppm)<input className="w-32 rounded-lg border px-2 py-1" type="number" min="-10000" max="10000" value={value.driftPpm}
      onChange={(e) => onChange({ ...value, driftPpm: Math.max(-10000, Math.min(10000, Number(e.target.value) || 0)) })} /></label>
    <label className="grid gap-1 text-sm">Split<select className="rounded-lg border px-2 py-1" value={layout} onChange={(e) => onLayout(e.target.value as "vertical" | "horizontal")}>
      <option value="vertical">Side by side</option><option value="horizontal">Top and bottom</option></select></label>
    <span className="text-sm text-muted-foreground">Confirm both videos show the same participant and event. Offset is the secondary start on the primary timeline.</span>
  </div>;
}

export default function StudioSecondaryVideo({ primaryRef, settings, onFile, onClear, onRange }: {
  primaryRef: RefObject<HTMLVideoElement | null>; settings: AlignmentSettings;
  onFile: (name: string) => void; onClear: () => void; onRange: (range: { start: number; end: number } | null) => void;
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const urlRef = useRef<string | null>(null);
  const [fileName, setFileName] = useState("");
  const [duration, setDuration] = useState(0);
  const [primaryDuration, setPrimaryDuration] = useState(0);
  useEffect(() => () => { if (urlRef.current) URL.revokeObjectURL(urlRef.current); }, []);
  useEffect(() => {
    const primary = primaryRef.current, secondary = videoRef.current;
    if (!primary || !secondary || !fileName) return;
    const sync = () => {
      const target = secondaryTime(primary.currentTime, settings.offsetSeconds, settings.driftPpm);
      const valid = Number.isFinite(secondary.duration) && target >= 0 && target < secondary.duration;
      secondary.playbackRate = Math.max(0.5, Math.min(2, primary.playbackRate * (1 + settings.driftPpm / 1_000_000)));
      if (valid && Math.abs(secondary.currentTime - target) > 0.06) secondary.currentTime = target;
      if (valid && !primary.paused) { if (secondary.paused) void secondary.play().catch(() => {}); }
      else secondary.pause();
    };
    const metadata = () => { setPrimaryDuration(Number.isFinite(primary.duration) ? primary.duration : 0); sync(); };
    const events = ["timeupdate", "seeking", "seeked", "play", "pause", "ratechange", "loadedmetadata"] as const;
    events.forEach((event) => primary.addEventListener(event, metadata));
    secondary.addEventListener("loadedmetadata", sync);
    metadata();
    return () => { events.forEach((event) => primary.removeEventListener(event, metadata)); secondary.removeEventListener("loadedmetadata", sync); };
  }, [primaryRef, settings.offsetSeconds, settings.driftPpm, fileName]);
  const range = sharedPrimaryRange(primaryDuration, duration, settings.offsetSeconds, settings.driftPpm);
  useEffect(() => {
    onRange(sharedPrimaryRange(primaryDuration, duration, settings.offsetSeconds, settings.driftPpm));
    return () => onRange(null);
  }, [primaryDuration, duration, settings.offsetSeconds, settings.driftPpm, onRange]);
  return <div className="min-w-0">
    <label className="button-secondary inline-flex cursor-pointer">{fileName || "Choose second camera"}
      <input className="sr-only" type="file" accept="video/*" onChange={(e) => {
        const file = e.target.files?.[0]; if (!file) return;
        if (urlRef.current) URL.revokeObjectURL(urlRef.current);
        const url = URL.createObjectURL(file); urlRef.current = url;
        if (videoRef.current) { videoRef.current.src = url; videoRef.current.load(); }
        setFileName(file.name); setDuration(0); onFile(file.name);
      }} />
    </label>
    {fileName && <button type="button" className="button-secondary ml-2" onClick={() => {
      if (urlRef.current) URL.revokeObjectURL(urlRef.current);
      urlRef.current = null; if (videoRef.current) { videoRef.current.pause(); videoRef.current.removeAttribute("src"); videoRef.current.load(); }
      setFileName(""); setDuration(0); onClear();
    }}>Remove second camera</button>}
    <video ref={videoRef} muted playsInline className={`mt-2 h-[min(45vh,20rem)] w-full rounded-xl bg-slate-950 object-contain ${fileName ? "" : "hidden"}`}
      onLoadedMetadata={() => setDuration(Number.isFinite(videoRef.current?.duration) ? videoRef.current!.duration : 0)} />
    {fileName && <p className="mt-2 text-xs text-muted-foreground">{range
      ? `Shared primary time: ${range.start.toFixed(3)}–${range.end.toFixed(3)} s`
      : "No shared time confirmed yet."} Labels use the primary timeline.</p>}
  </div>;
}
