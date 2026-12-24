"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useCamera } from "@/bodyCam/useCamera";
import { usePose } from "@/bodyCam/usePose";
import { recordingRows } from "@/lib/studio-timing";
import StudioGraph from "./studio-graph";

type CaptureResult = { file: File; rows: Record<string, unknown>[]; duration: number };
const MAX_DURATION_MS = 10 * 60 * 1000;
const MAX_BYTES = 250 * 1024 * 1024;

function supportedMime() {
  if (typeof MediaRecorder === "undefined") return null;
  return ["video/mp4", "video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm"]
    .find((type) => MediaRecorder.isTypeSupported(type)) ?? null;
}

/** Camera, pose inference and recording all stay in this page and on this device. */
export default function StudioCapture({ onImport }: { onImport: (capture: CaptureResult) => void }) {
  const { videoRef, isCameraOn, cameraError, startCamera, stopCamera } = useCamera();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const resultUrlRef = useRef<string | null>(null);
  const mountedRef = useRef(true);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [scriptLoaded, setScriptLoaded] = useState(false);
  const [recording, setRecording] = useState(false);
  const [overlay, setOverlay] = useState(true);
  const [message, setMessage] = useState("");
  const [previewRows, setPreviewRows] = useState<Record<string, unknown>[]>([]);
  const [result, setResult] = useState<CaptureResult | null>(null);
  const [resultUrl, setResultUrl] = useState("");
  const { trackerReady, poseDetected, frameBufferRef, clearFrameBuffer } =
    usePose(videoRef, canvasRef, isCameraOn, scriptLoaded, recording);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (timerRef.current) clearTimeout(timerRef.current);
      const recorder = recorderRef.current;
      if (recorder && recorder.state !== "inactive") recorder.stop();
      if (resultUrlRef.current) URL.revokeObjectURL(resultUrlRef.current);
    };
  }, []);

  useEffect(() => {
    if (!isCameraOn) return;
    if (window.Pose) { setScriptLoaded(true); return; }
    if (!window.Module) window.Module = { arguments: [], onRuntimeInitialized: () => {}, preloadedWasm: {} };
    const id = "mediapipe-pose-script";
    const existing = document.getElementById(id) as HTMLScriptElement | null;
    const script = existing ?? document.createElement("script");
    const loaded = () => setScriptLoaded(true);
    const failed = () => { setMessage("Pose tracking could not load. Check your connection and retry."); script.remove(); };
    script.addEventListener("load", loaded);
    script.addEventListener("error", failed);
    if (!existing) {
      script.id = id; script.src = "/@mediapipe/pose/pose.js"; script.async = true;
      document.body.appendChild(script);
    }
    return () => { script.removeEventListener("load", loaded); script.removeEventListener("error", failed); };
  }, [isCameraOn]);

  useEffect(() => {
    if (!recording) return;
    const interval = setInterval(() => {
      const samples = frameBufferRef.current;
      const start = samples[0]?.timestampMs ?? 0;
      setPreviewRows(recordingRows(samples.slice(-1800), start, Infinity));
    }, 750);
    return () => clearInterval(interval);
  }, [recording, frameBufferRef]);

  const stopRecording = useCallback(() => {
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") recorder.stop();
    if (timerRef.current) clearTimeout(timerRef.current);
    setRecording(false);
  }, []);

  const beginRecording = useCallback(() => {
    const stream = videoRef.current?.srcObject;
    const mime = supportedMime();
    if (!(stream instanceof MediaStream) || !mime || !trackerReady) {
      setMessage("Recording requires an active camera, ready pose tracker and a supported video format."); return;
    }
    try {
      const recorder = new MediaRecorder(stream, { mimeType: mime });
      const chunks: Blob[] = [];
      let bytes = 0;
      clearFrameBuffer();
      const origin = performance.now();
      recorderRef.current = recorder;
      recorder.ondataavailable = (event) => {
        if (event.data.size) { chunks.push(event.data); bytes += event.data.size; }
        if (bytes >= MAX_BYTES && recorder.state !== "inactive") {
          setMessage("Recording stopped at the local size limit."); stopRecording();
        }
      };
      recorder.onerror = () => { if (mountedRef.current) { setMessage("Recording failed. Try another camera or browser."); stopRecording(); } };
      recorder.onstop = () => {
        if (!mountedRef.current) return;
        const duration = (performance.now() - origin) / 1000;
        const type = recorder.mimeType || mime;
        const extension = type.includes("mp4") ? "mp4" : "webm";
        const file = new File(chunks, `AIHuMo-${Date.now()}.${extension}`, { type });
        const rows = recordingRows(frameBufferRef.current, 0, duration * 1000);
        if (resultUrlRef.current) URL.revokeObjectURL(resultUrlRef.current);
        const url = URL.createObjectURL(file);
        resultUrlRef.current = url; setResultUrl(url); setResult({ file, rows, duration });
        setPreviewRows(rows); setRecording(false); stopCamera();
        setMessage(`Recording ready. ${rows.length} pose samples captured. Download it or open it in the annotation studio.`);
      };
      setResult(null); setResultUrl(""); setPreviewRows([]); setMessage("Recording locally.");
      recorder.start(1000); setRecording(true);
      timerRef.current = setTimeout(stopRecording, MAX_DURATION_MS);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unable to start recording.");
    }
  }, [clearFrameBuffer, frameBufferRef, stopCamera, stopRecording, trackerReady, videoRef]);

  return <section className="surface-card px-5 py-6 md:px-8" onKeyDown={(event) => event.stopPropagation()}>
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div><div className="text-sm font-semibold uppercase tracking-widest text-muted-foreground">Mode 5</div>
        <h2 className="text-2xl font-semibold">Record and analyze</h2></div>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={overlay} onChange={(event) => setOverlay(event.target.checked)} /> Show skeleton</label>
    </div>
    <p className="mt-2 text-sm text-muted-foreground">Camera permission is requested only when you start it. Recordings remain on this device.</p>
    <div className="relative mt-4 h-64 overflow-hidden rounded-2xl bg-slate-950 sm:h-80">
      <video ref={videoRef} muted playsInline className="h-full w-full object-contain" />
      <canvas ref={canvasRef} className={`pointer-events-none absolute inset-0 h-full w-full ${overlay && isCameraOn ? "opacity-100" : "opacity-0"}`} />
      {!isCameraOn && <div className="absolute inset-0 grid place-items-center text-white/70">Camera is off</div>}
    </div>
    <div className="mt-4 flex flex-wrap gap-2">
      {!isCameraOn ? <button className="button-primary" onClick={() => { setMessage(""); void startCamera(); }}>Start camera</button>
        : recording ? <button className="button-primary" onClick={stopRecording}>Stop recording</button>
        : <><button className="button-primary" disabled={!trackerReady || !supportedMime()} onClick={beginRecording}>Start recording</button>
          <button className="button-secondary" onClick={stopCamera}>Stop camera</button></>}
      {result && resultUrl && <><a className="button-secondary" href={resultUrl} download={result.file.name}>Download video</a>
        <button className="button-secondary" onClick={() => onImport(result)}>Open in annotation studio</button></>}
    </div>
    <p className="mt-3 text-sm text-muted-foreground" role="status">{cameraError || message ||
      (isCameraOn ? !trackerReady ? "Loading pose tracker…" : poseDetected ? "Pose detected." : "No pose detected yet." : "Ready when you are.")}</p>
    {isCameraOn && !supportedMime() && <p className="text-sm text-red-600">This browser does not support a compatible recording format.</p>}
    {previewRows.length > 0 && <div className="mt-4"><StudioGraph rows={previewRows} fps={30} currentTime={0} /></div>}
  </section>;
}
