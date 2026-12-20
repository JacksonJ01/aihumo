"use client";

import { useMemo, useState } from "react";
import { JOINT_ANGLE_DEFINITIONS, type JointAngleKey } from "@/lib/pose";
import { rowTimeSeconds } from "@/lib/studio-timing";

const colors = ["#38bdf8", "#fb7185", "#a78bfa", "#f59e0b", "#34d399", "#f472b6", "#60a5fa", "#84cc16"];
type Channel = "angles" | "velocities" | "accelerations";
const units: Record<Channel, string> = { angles: "°", velocities: "°/s", accelerations: "°/s²" };

/** A lightweight SVG plot. Missing values break paths; samples retain their timestamps. */
export default function StudioGraph({ rows, fps, currentTime, onSeek }: {
  rows: Record<string, unknown>[]; fps: number; currentTime: number; onSeek?: (seconds: number) => void;
}) {
  const [channel, setChannel] = useState<Channel>("angles");
  const [selected, setSelected] = useState<JointAngleKey[]>(JOINT_ANGLE_DEFINITIONS.map((item) => item.key));
  const plot = useMemo(() => {
    const points = rows.map((row, index) => {
      const nested = row[channel] && typeof row[channel] === "object" ? row[channel] as Record<string, unknown> : row;
      return { time: rowTimeSeconds(row, index / fps), values: nested };
    }).sort((a, b) => a.time - b.time);
    let min = Infinity, max = -Infinity;
    for (const point of points) for (const key of selected) {
      const value = point.values[key];
      if (typeof value === "number" && Number.isFinite(value)) { min = Math.min(min, value); max = Math.max(max, value); }
    }
    if (!Number.isFinite(min)) { min = 0; max = 1; }
    if (min === max) { min -= 1; max += 1; }
    const start = points[0]?.time ?? 0;
    const end = Math.max(start + 0.001, points.at(-1)?.time ?? 1);
    const x = (time: number) => 52 + (time - start) / (end - start) * 664;
    const y = (value: number) => 182 - (value - min) / (max - min) * 158;
    // Bound SVG complexity while retaining discontinuities at sampled missing values.
    const stride = Math.max(1, Math.ceil(points.length / 1800));
    const paths = selected.map((key) => {
      let path = "", drawing = false;
      points.forEach((point, index) => {
        const value = point.values[key];
        if (typeof value !== "number" || !Number.isFinite(value)) { drawing = false; return; }
        if (index % stride && index !== points.length - 1) return;
        path += `${drawing ? "L" : "M"}${x(point.time).toFixed(1)},${y(value).toFixed(1)} `;
        drawing = true;
      });
      return { key, path };
    });
    return { min, max, start, end, paths };
  }, [rows, fps, channel, selected]);
  const cursor = 52 + (Math.max(plot.start, Math.min(plot.end, currentTime)) - plot.start) / (plot.end - plot.start) * 664;

  return <section className="surface-card min-w-0 px-5 py-6 md:px-8">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div><div className="text-sm font-semibold uppercase tracking-widest text-muted-foreground">Mode 2</div><h2 className="text-2xl font-semibold">Interactive measurements</h2></div>
      <select className="rounded-xl border px-3 py-2" value={channel} onChange={(event) => setChannel(event.target.value as Channel)} aria-label="Measurement channel">
        <option value="angles">Joint angles</option><option value="velocities">Angular velocity</option><option value="accelerations">Angular acceleration</option>
      </select>
    </div>
    {!rows.length ? <p className="mt-4 text-sm text-muted-foreground">Load feature JSON or record a camera session to view measurements.</p> : <>
      <svg viewBox="0 0 740 216" className="mt-4 w-full rounded-xl bg-slate-950" role="img" aria-label="Joint measurements over time. Click the chart to seek."
        onClick={(event) => {
          const bounds = event.currentTarget.getBoundingClientRect();
          const ratio = Math.max(0, Math.min(1, ((event.clientX - bounds.left) / bounds.width * 740 - 52) / 664));
          onSeek?.(plot.start + ratio * (plot.end - plot.start));
        }}>
        {[0, 0.5, 1].map((fraction) => <g key={fraction}>
          <line x1="52" x2="716" y1={182 - fraction * 158} y2={182 - fraction * 158} stroke="#334155" />
          <text x="46" y={186 - fraction * 158} textAnchor="end" fill="#cbd5e1" fontSize="10">{(plot.min + fraction * (plot.max - plot.min)).toFixed(1)}</text>
        </g>)}
        {plot.paths.map(({ key, path }) => <path key={key} d={path} stroke={colors[JOINT_ANGLE_DEFINITIONS.findIndex((item) => item.key === key)]} strokeWidth="1.8" fill="none" />)}
        <line x1={cursor} x2={cursor} y1="20" y2="182" stroke="#fff" strokeDasharray="4 3" />
        <text x="52" y="202" fill="#cbd5e1" fontSize="11">{plot.start.toFixed(2)} s</text>
        <text x="716" y="202" textAnchor="end" fill="#cbd5e1" fontSize="11">{plot.end.toFixed(2)} s · {units[channel]}</text>
      </svg>
      <div className="mt-3 flex flex-wrap gap-3">{JOINT_ANGLE_DEFINITIONS.map(({ key, label }, index) =>
        <label key={key} className="flex items-center gap-1 text-sm"><input type="checkbox" checked={selected.includes(key)}
          onChange={() => setSelected((current) => current.includes(key) ? current.filter((item) => item !== key) : [...current, key])} />
          <span style={{ color: colors[index] }}>●</span>{label}</label>)}</div>
    </>}
  </section>;
}
