import { createClient } from "@/lib/supabase/client";

export type TimingRow = { frameIndex: number; timeElapsedS: number };
type FrameLike = Record<string, unknown>;
type AnnotationRange = { annotationId: string; startFrame: number; endFrameExclusive: number; startTimeS: number; endTimeS: number };
export type Identity = {
  sourceSha256: string;
  timelineSha256: string;
  videoName: string;
  byteCount: number;
  frameCount: number;
  durationSeconds: number;
  clockKind: "importedFrameClock" | "estimatedFps";
  fps: number;
};
export type CloudBinding = { recordingID: string; timelineSha256: string; sourceSha256: string; revision: number };
export type Payload = Record<string, unknown> & { annotations: AnnotationRange[] };

export const maxSourceBytes = 50_000_000;
async function sha256(bytes: BufferSource) {
  const result = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(result)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}
export async function hashSource(file: File) {
  if (!file.size || file.size > maxSourceBytes) throw new Error("Cloud grading pilot supports nonempty source videos up to 50 MB. Download JSON locally for larger videos.");
  return sha256(await file.arrayBuffer());
}
export function normalizeClock(rows: FrameLike[]): TimingRow[] {
  let prior = -Infinity;
  return rows.map((row, index) => {
    const frame = row.frameIndex ?? row.frame_id ?? row.frame;
    const time = row.timeElapsedS ?? row.timestampS ?? row.timestamp_s ?? row.timestamp;
    if (typeof frame !== "number" || !Number.isInteger(frame) || frame !== index ||
        typeof time !== "number" || !Number.isFinite(time) || time < 0 || time <= prior) {
      throw new Error("Cloud save requires a complete, strictly increasing, zero-based imported frame clock. No estimated or missing frame times will be substituted.");
    }
    prior = time;
    return { frameIndex: frame, timeElapsedS: time };
  });
}
export async function identityFor(file: File, sourceSha256: string, rows: FrameLike[], fps: number, frameCount: number, durationSeconds: number): Promise<{ identity: Identity; timing: TimingRow[] }> {
  if (!Number.isFinite(fps) || fps <= 0 || fps > 1000 || !Number.isInteger(frameCount) || frameCount <= 0 || !Number.isFinite(durationSeconds) || durationSeconds <= 0) throw new Error("Wait for video metadata and valid frame timing.");
  const timing = normalizeClock(rows);
  if (timing.length && timing.length !== frameCount) throw new Error("Imported timing does not match the active frame count.");
  if (timing.length && timing[timing.length - 1].timeElapsedS > durationSeconds + 0.01) throw new Error("Imported clock exceeds video duration.");
  const clockKind = timing.length ? "importedFrameClock" : "estimatedFps";
  const signature = JSON.stringify({ clockKind, fps, frameCount, timing });
  const timelineSha256 = await sha256(new TextEncoder().encode(signature));
  return { identity: { sourceSha256, timelineSha256, videoName: file.name, byteCount: file.size, frameCount, durationSeconds, clockKind, fps }, timing };
}
export function validateAnnotations(annotations: AnnotationRange[], frameCount: number) {
  const ids = new Set<string>();
  for (const item of annotations) {
    if (!item.annotationId || ids.has(item.annotationId) || !Number.isInteger(item.startFrame) || !Number.isInteger(item.endFrameExclusive) || item.startFrame < 0 || item.endFrameExclusive <= item.startFrame || item.endFrameExclusive > frameCount || !Number.isFinite(item.startTimeS) || !Number.isFinite(item.endTimeS) || item.startTimeS < 0 || item.endTimeS < item.startTimeS) throw new Error("An annotation has invalid bounds, timestamps, or a duplicate ID. Resolve it before saving.");
    ids.add(item.annotationId);
  }
}
export async function authenticatedClient() {
  const supabase = createClient();
  const { data, error } = await supabase.auth.getUser();
  if (error || !data.user) throw new Error("Sign in to AIHuMo before using private cloud drafts.");
  return { supabase, userID: data.user.id };
}
export async function loadCloudDraft(identity: Identity) {
  const { supabase, userID } = await authenticatedClient();
  const { data: recording, error } = await supabase.from("annotationRecordings").select("id").eq("ownerID", userID).eq("sourceSha256", identity.sourceSha256).eq("timelineSha256", identity.timelineSha256).maybeSingle();
  if (error) throw new Error("Cloud recording lookup failed.");
  if (!recording) return null;
  const { data: rec, error: revisionError } = await supabase.from("annotationRevisions").select("revision,payload").eq("recordingID", recording.id).order("revision", { ascending: false }).limit(1).maybeSingle();
  if (revisionError) throw new Error("Cloud revision lookup failed.");
  if (!rec) return null;
  const payload = rec.payload as Payload;
  if (!Array.isArray(payload.annotations)) throw new Error("Stored annotations are invalid.");
  validateAnnotations(payload.annotations, identity.frameCount);
  return { payload, binding: { recordingID: recording.id as string, timelineSha256: identity.timelineSha256, sourceSha256: identity.sourceSha256, revision: rec.revision as number } };
}
export async function saveCloudDraft(identity: Identity, payload: Payload, binding: CloudBinding | null) {
  validateAnnotations(payload.annotations, identity.frameCount);
  if (new TextEncoder().encode(JSON.stringify(payload)).byteLength > 1_900_000) throw new Error("Annotation payload exceeds pilot limit. Export JSON locally.");
  const { supabase, userID } = await authenticatedClient();
  const { data: existing, error: lookupError } = await supabase.from("annotationRecordings").select("id").eq("ownerID", userID).eq("sourceSha256", identity.sourceSha256).eq("timelineSha256", identity.timelineSha256).maybeSingle();
  if (lookupError) throw new Error("Cloud recording lookup failed.");
  let recordingID = existing?.id as string | undefined;
  if (!recordingID) {
    const { data, error } = await supabase.from("annotationRecordings").insert({ ...identity, ownerID: userID }).select("id").single();
    if (error || !data) throw new Error("Could not create the private recording. If another device created it, load the cloud draft before retrying.");
    recordingID = data.id as string;
  }
  const { data: latest, error: revisionError } = await supabase.from("annotationRevisions").select("revision").eq("recordingID", recordingID).order("revision", { ascending: false }).limit(1).maybeSingle();
  if (revisionError) throw new Error("Could not check current cloud revision.");
  const previous = (latest?.revision as number | undefined) ?? 0;
  if (previous && (!binding || binding.recordingID !== recordingID || binding.revision !== previous || binding.sourceSha256 !== identity.sourceSha256 || binding.timelineSha256 !== identity.timelineSha256)) throw new Error("A cloud revision already exists or changed on another device. Export your local draft, then load the cloud revision before editing or saving.");
  const revision = previous + 1;
  const { error: insertError } = await supabase.from("annotationRevisions").insert({ recordingID, revision, parentRevision: previous || null, payload });
  if (insertError) throw new Error("Cloud save did not complete. Another device may have saved first; reload the existing draft before trying again.");
  return { recordingID, timelineSha256: identity.timelineSha256, sourceSha256: identity.sourceSha256, revision };
}
