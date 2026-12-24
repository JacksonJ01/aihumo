"use client";

import { useRef, useState } from "react";
import type { PoseLandmark } from "@/lib/pose";

const connections: [number, number][] = [
  [11, 12], [11, 13], [13, 15], [12, 14], [14, 16], [11, 23], [12, 24],
  [23, 24], [23, 25], [25, 27], [27, 29], [29, 31], [24, 26], [26, 28], [28, 30], [30, 32],
];

export function StudioSkeletonOverlay({ landmarks, width, height }: { landmarks: unknown; width: number; height: number }) {
  const points = validPoints(landmarks);
  const visible = (point?: PoseLandmark) => point && Number.isFinite(point.x + point.y) && (point.visibility ?? 1) >= 0.35;
  if (!width || !height || !points.length) return null;
  return <svg className="pointer-events-none absolute inset-0 h-full w-full" viewBox={`0 0 ${width} ${height}`} aria-label="Pose skeleton overlay">
    {connections.map(([a, b]) => visible(points[a]) && visible(points[b]) &&
      <line key={`${a}-${b}`} x1={points[a].x * width} y1={points[a].y * height} x2={points[b].x * width} y2={points[b].y * height} stroke="#22c55e" strokeWidth={Math.max(width, height) / 300} />)}
    {points.map((point, index) => visible(point) && <circle key={index} cx={point.x * width} cy={point.y * height} r={Math.max(width, height) / 180} fill="#f43f5e" />)}
  </svg>;
}

function validPoints(value: unknown): PoseLandmark[] {
  if (!Array.isArray(value)) return [];
  return value.map((point) => point && typeof point.x === "number" && typeof point.y === "number" && typeof point.z === "number"
    ? point as PoseLandmark : { x: NaN, y: NaN, z: NaN });
}

export default function StudioPoseView({ row }: { row?: Record<string, unknown> }) {
  const [rotation, setRotation] = useState({ yaw: 0.5, pitch: -0.15 });
  const drag = useRef<{ x: number; y: number } | null>(null);
  const points = validPoints(row?.worldLandmarks);
  const visible = points.filter((point) => Number.isFinite(point.x + point.y + point.z));
  const center = visible.length ? {
    x: visible.reduce((sum, p) => sum + p.x, 0) / visible.length,
    y: visible.reduce((sum, p) => sum + p.y, 0) / visible.length,
    z: visible.reduce((sum, p) => sum + p.z, 0) / visible.length,
  } : { x: 0, y: 0, z: 0 };
  const radius = Math.max(0.2, ...visible.map((p) => Math.hypot(p.x - center.x, p.y - center.y, p.z - center.z)));
  const projected = points.map((point) => {
    const x = point.x - center.x, y = point.y - center.y, z = point.z - center.z;
    const rx = x * Math.cos(rotation.yaw) + z * Math.sin(rotation.yaw);
    const rz = -x * Math.sin(rotation.yaw) + z * Math.cos(rotation.yaw);
    const ry = y * Math.cos(rotation.pitch) - rz * Math.sin(rotation.pitch);
    return { x: 180 + rx / radius * 115, y: 150 + ry / radius * 115, visible: (point.visibility ?? 1) >= 0.35 && Number.isFinite(rx + ry) };
  });
  return <section className="surface-card min-w-0 px-5 py-6 md:px-8">
    <h2 className="text-2xl font-semibold">3D pose</h2>
    <p className="mt-2 text-sm text-muted-foreground">Estimated MediaPipe world coordinates. Drag to rotate the current sample.</p>
    {visible.length ? <svg viewBox="0 0 360 300" className="mt-4 max-h-80 w-full touch-none rounded-xl bg-slate-950"
      role="img" aria-label="Rotatable estimated 3D pose"
      onPointerDown={(event) => { drag.current = { x: event.clientX, y: event.clientY }; event.currentTarget.setPointerCapture(event.pointerId); }}
      onPointerMove={(event) => {
        if (!drag.current) return;
        const dx = event.clientX - drag.current.x, dy = event.clientY - drag.current.y;
        drag.current = { x: event.clientX, y: event.clientY };
        setRotation((current) => ({ yaw: current.yaw + dx * 0.012, pitch: current.pitch + dy * 0.012 }));
      }}
      onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }}>
      {connections.map(([a, b]) => projected[a]?.visible && projected[b]?.visible &&
        <line key={`${a}-${b}`} x1={projected[a].x} y1={projected[a].y} x2={projected[b].x} y2={projected[b].y} stroke="#38bdf8" strokeWidth="3" />)}
      {projected.map((point, index) => point.visible && <circle key={index} cx={point.x} cy={point.y} r="3" fill="#fb7185" />)}
    </svg> : <p className="mt-4 text-sm text-muted-foreground">No world landmarks are available for this sample.</p>}
    <button type="button" className="button-secondary mt-3" onClick={() => setRotation({ yaw: 0.5, pitch: -0.15 })}>Reset view</button>
  </section>;
}
