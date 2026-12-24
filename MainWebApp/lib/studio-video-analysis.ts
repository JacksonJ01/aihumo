import { calculateJointAngles, EMPTY_JOINT_ANGLES, type JointAngles } from "@/lib/pose";
import { computeVelocities, computeAccelerations } from "@/lib/angle-dynamics";
import type { FrameRecord, JointAngleDynamics } from "@/lib/session-schema";

const sampleRate = 15;
let loading: Promise<void> | null = null;

/** Load the same locally hosted MediaPipe assets used by the live camera. */
function loadPose() {
  if (window.Pose) return Promise.resolve();
  if (loading) return loading;
  if (!window.Module) window.Module = { arguments: [], onRuntimeInitialized: () => {}, preloadedWasm: {} };
  loading = new Promise<void>((resolve, reject) => {
    const existing = document.getElementById("mediapipe-pose-script") as HTMLScriptElement | null;
    const script = existing ?? document.createElement("script");
    const timeout = setTimeout(() => reject(new Error("Pose engine loading timed out.")), 30000);
    script.addEventListener("load", () => {
      clearTimeout(timeout);
      if (window.Pose) resolve(); else reject(new Error("Pose engine unavailable."));
    }, { once: true });
    script.addEventListener("error", () => { clearTimeout(timeout); script.remove(); reject(new Error("Could not load the pose engine.")); }, { once: true });
    if (!existing) { script.id = "mediapipe-pose-script"; script.src = "/@mediapipe/pose/pose.js"; document.body.appendChild(script); }
  }).catch((error) => { loading = null; throw error; });
  return loading;
}

function mediaEvent(video: HTMLVideoElement, event: string, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    const cleanup = () => { video.removeEventListener(event, done); video.removeEventListener("error", fail); signal.removeEventListener("abort", abort); clearTimeout(timer); };
    const done = () => { cleanup(); resolve(); };
    const fail = () => { cleanup(); reject(new Error("The video could not be decoded.")); };
    const abort = () => { cleanup(); reject(new Error("Analysis cancelled.")); };
    const timer = setTimeout(fail, 15000);
    video.addEventListener(event, done, { once: true });
    video.addEventListener("error", fail, { once: true });
    signal.addEventListener("abort", abort, { once: true });
    if (signal.aborted) abort();
  });
}

/** Sample local video on a uniform time grid. Samples are not native frame IDs. */
export async function analyzeStudioVideo(file: File, signal: AbortSignal, progress: (fraction: number) => void) {
  await loadPose();
  if (signal.aborted || !window.Pose) throw new Error("Analysis cancelled.");
  const video = document.createElement("video");
  video.muted = true; video.playsInline = true; video.preload = "auto";
  const url = URL.createObjectURL(file);
  const pose = new window.Pose({ locateFile: (name) => `/@mediapipe/pose/${name}` });
  const rows: FrameRecord[] = [];
  let previous: JointAngles | null = null;
  let previousVelocity: JointAngleDynamics | null = null;
  let previousTime: number | null = null;
  let sample: FrameRecord | null = null;
  try {
    pose.setOptions({ modelComplexity: 1, smoothLandmarks: false, minDetectionConfidence: 0.5, minTrackingConfidence: 0.6 });
    pose.onResults((result) => {
      const landmarks = result.poseLandmarks;
      const angles = landmarks?.length ? calculateJointAngles(landmarks) : { ...EMPTY_JOINT_ANGLES };
      const time = rows.length * 1000 / sampleRate;
      const velocities = computeVelocities(angles, previous, time, previousTime);
      const accelerations = computeAccelerations(velocities, previousVelocity, time, previousTime);
      const score = landmarks?.length ? landmarks.reduce((sum, point) => sum + (point.visibility ?? 0), 0) / landmarks.length : null;
      sample = { frameIndex: rows.length, timestampMs: time, posePresent: !!landmarks?.length, poseScore: score,
        angles, velocities, accelerations, ...(landmarks?.length ? { landmarks: [...landmarks] } : {}),
        ...(result.poseWorldLandmarks?.length ? { worldLandmarks: [...result.poseWorldLandmarks] } : {}) };
      previous = landmarks?.length ? angles : null;
      previousVelocity = landmarks?.length ? velocities : null;
      previousTime = landmarks?.length ? time : null;
    });
    const ready = mediaEvent(video, "loadedmetadata", signal);
    video.src = url; await ready;
    if (!Number.isFinite(video.duration) || video.duration <= 0 || video.duration > 600)
      throw new Error("Choose a video with a known duration of at most ten minutes.");
    if (video.readyState < 2) await mediaEvent(video, "loadeddata", signal);
    const count = Math.ceil(video.duration * sampleRate);
    for (let index = 0; index < count; index++) {
      if (signal.aborted) throw new Error("Analysis cancelled.");
      const target = index / sampleRate;
      if (Math.abs(video.currentTime - target) > 0.0001) {
        const sought = mediaEvent(video, "seeked", signal); video.currentTime = target; await sought;
      }
      sample = null;
      await pose.send({ image: video });
      if (!sample) throw new Error("Pose engine returned no result.");
      rows.push(sample);
      if (index % 15 === 0 || index === count - 1) progress((index + 1) / count);
    }
    return { rows: rows.map((row) => ({ ...row, timeElapsedS: row.timestampMs / 1000 })), fps: sampleRate, duration: video.duration };
  } finally {
    pose.close?.(); video.pause(); video.removeAttribute("src"); video.load(); URL.revokeObjectURL(url);
  }
}
