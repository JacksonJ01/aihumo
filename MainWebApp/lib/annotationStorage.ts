import { Upload } from "tus-js-client";
import { supabaseUrl, supabasePublishableKey } from "@/lib/utils";
import { authenticatedClient, hashSource, identityFor, loadCloudDraft, maxSourceBytes, type CloudBinding, type Identity } from "@/lib/annotationCloud";

const bucket = "aihumo-private-recordings";
const allowedTypes = ["video/mp4", "video/quicktime", "video/webm"];
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const sha = /^[0-9a-f]{64}$/;
export type StoredRecording = Identity & { id: string; createdAt: string };

export function sourceObjectPath(userID: string, recordingID: string, digest: string) {
  if (!uuid.test(userID) || !uuid.test(recordingID) || !sha.test(digest)) throw new Error("Invalid source identity.");
  return `${userID}/${recordingID}/${digest}`;
}
export function storageUploadEndpoint(projectUrl: string) {
  const u = new URL(projectUrl);
  if (u.protocol !== "https:" || !/^[a-z0-9]+\.supabase\.co$/.test(u.hostname) || u.port || u.username || u.password || u.pathname !== "/") throw new Error("Storage host is not a hosted Supabase project.");
  return `https://${u.hostname.replace(".supabase.co", ".storage.supabase.co")}/storage/v1/upload/resumable`;
}
function typeFor(file: File) {
  const ext = file.name.toLowerCase().split(".").at(-1);
  const type = allowedTypes.includes(file.type) ? file.type : ext === "mp4" ? "video/mp4" : ext === "mov" ? "video/quicktime" : ext === "webm" ? "video/webm" : "";
  if (!type) throw new Error("Use an original MP4, MOV or WebM video.");
  return type;
}
async function requireRecording(binding: CloudBinding) {
  const { supabase, userID } = await authenticatedClient();
  const { data, error } = await supabase.from("annotationRecordings").select("id,ownerID,sourceSha256,timelineSha256,byteCount").eq("id", binding.recordingID).eq("ownerID", userID).single();
  if (error || !data || data.sourceSha256 !== binding.sourceSha256 || data.timelineSha256 !== binding.timelineSha256) throw new Error("The recording no longer matches this private grading session.");
  return { supabase, userID, recording: data };
}
export async function uploadSource(file: File, binding: CloudBinding, progress: (percent: number) => void) {
  if (!file.size || file.size > maxSourceBytes) throw new Error("Choose an original video up to 50 MB.");
  const type = typeFor(file);
  const { supabase, userID, recording } = await requireRecording(binding);
  if (file.size !== Number(recording.byteCount) || await hashSource(file) !== binding.sourceSha256) throw new Error("Source video does not match the saved recording.");
  const path = sourceObjectPath(userID, binding.recordingID, binding.sourceSha256);
  const { data: known, error: manifestError } = await supabase.from("recordingArtifacts").select("objectPath,sha256,byteCount").eq("recordingID", binding.recordingID).eq("kind", "video").eq("sha256", binding.sourceSha256).maybeSingle();
  if (manifestError) throw new Error("Unable to check private source manifest.");
  if (known && (known.objectPath !== path || Number(known.byteCount) !== file.size)) throw new Error("Existing source manifest does not match the saved identity.");
  if (!known) {
    // Recover an upload whose object was finalized before the manifest insert.
    const { data: alreadyThere } = await supabase.storage.from(bucket).download(path);
    if (alreadyThere) {
      if (alreadyThere.size !== file.size || await hashSource(new File([alreadyThere], file.name)) !== binding.sourceSha256) throw new Error("Stored bytes do not match; originals cannot be overwritten.");
    } else {
      const { data: session } = await supabase.auth.getSession();
      if (!session.session?.access_token) throw new Error("Sign in again to upload.");
      const token = session.session.access_token;
      await new Promise<void>((resolve, reject) => {
        const upload = new Upload(file, {
          endpoint: storageUploadEndpoint(supabaseUrl),
          headers: { authorization: `Bearer ${token}`, apikey: supabasePublishableKey, "x-upsert": "false" },
          chunkSize: 6 * 1024 * 1024,
          retryDelays: [0, 1000, 3000, 5000, 10000, 20000],
          uploadDataDuringCreation: true,
          removeFingerprintOnSuccess: true,
          metadata: { bucketName: bucket, objectName: path, contentType: type, cacheControl: "0" },
          fingerprint: async () => `aihumo-source:${supabaseUrl}:${path}:${file.size}`,
          onError: () => reject(new Error("Upload interrupted. Reopen this recording and choose Upload original again to resume.")),
          onProgress: (sent, total) => progress(total ? Math.min(99, Math.floor(100 * sent / total)) : 0),
          onSuccess: () => resolve(),
        });
        void upload.findPreviousUploads().then((previous) => {
          if (previous.length) upload.resumeFromPreviousUpload(previous[0]);
          upload.start();
        }).catch(() => reject(new Error("Unable to resume upload. Keep your original and retry.")));
      });
      // Verify the finalized Storage bytes, not merely a success callback.
      const { data: stored, error: storageError } = await supabase.storage.from(bucket).download(path);
      if (storageError || !stored || stored.size !== file.size || await hashSource(new File([stored], file.name)) !== binding.sourceSha256) throw new Error("Upload finished but stored source verification failed. No manifest was published.");
    }
    const { error } = await supabase.from("recordingArtifacts").insert({ recordingID: binding.recordingID, kind: "video", objectPath: path, sha256: binding.sourceSha256, byteCount: file.size });
    if (error) {
      const { data: row } = await supabase.from("recordingArtifacts").select("objectPath,byteCount").eq("recordingID", binding.recordingID).eq("kind","video").eq("sha256",binding.sourceSha256).maybeSingle();
      if (!row || row.objectPath !== path || Number(row.byteCount) !== file.size) throw new Error("Source uploaded, but manifest save failed. Retry to recover it.");
    }
  } else {
    const { data: stored, error } = await supabase.storage.from(bucket).download(path);
    if (error || !stored || stored.size !== file.size || await hashSource(new File([stored], file.name)) !== binding.sourceSha256) throw new Error("Stored original failed content verification.");
  }
  progress(100);
}
export async function listStoredRecordings(): Promise<StoredRecording[]> {
  const { supabase, userID } = await authenticatedClient();
  const { data: refs, error } = await supabase.from("recordingArtifacts").select("recordingID").eq("kind","video");
  if (error) throw new Error("Unable to read private recording list.");
  const ids = [...new Set((refs ?? []).map(row => String(row.recordingID)))];
  if (!ids.length) return [];
  const { data, error: listError } = await supabase.from("annotationRecordings").select("id,sourceSha256,timelineSha256,videoName,byteCount,frameCount,durationSeconds,clockKind,fps,createdAt").eq("ownerID",userID).in("id",ids).order("createdAt",{ascending:false});
  if (listError) throw new Error("Unable to read your private recording metadata.");
  return (data ?? []) as StoredRecording[];
}
export async function reopenStoredRecording(recordingID: string) {
  if (!uuid.test(recordingID)) throw new Error("Invalid recording selection.");
  const { supabase, userID } = await authenticatedClient();
  const { data, error } = await supabase.from("annotationRecordings").select("id,sourceSha256,timelineSha256,videoName,byteCount,frameCount,durationSeconds,clockKind,fps,createdAt").eq("id",recordingID).eq("ownerID",userID).single();
  if (error || !data) throw new Error("Private recording is not accessible.");
  const identity = data as StoredRecording;
  const path = sourceObjectPath(userID, recordingID, identity.sourceSha256);
  const { data: manifest, error: manifestError } = await supabase.from("recordingArtifacts").select("objectPath,sha256,byteCount").eq("recordingID",recordingID).eq("kind","video").eq("sha256",identity.sourceSha256).single();
  if (manifestError || !manifest || manifest.objectPath !== path || Number(manifest.byteCount) !== Number(identity.byteCount)) throw new Error("No verified original video is available for this recording.");
  const { data: blob, error: downloadError } = await supabase.storage.from(bucket).download(path);
  if (downloadError || !blob || blob.size !== Number(identity.byteCount)) throw new Error("Private original could not be downloaded. Try again on a stable connection.");
  const file = new File([blob],identity.videoName,{type:blob.type});
  if (await hashSource(file) !== identity.sourceSha256) throw new Error("Stored video failed hash verification. Grading is blocked.");
  const draft = await loadCloudDraft(identity);
  if (!draft) throw new Error("No saved annotation revision for this video.");
  const rows = Array.isArray(draft.payload.timing) ? draft.payload.timing : [];
  const verified = await identityFor(file,identity.sourceSha256,rows,identity.fps,identity.frameCount,identity.durationSeconds);
  if (verified.identity.timelineSha256 !== identity.timelineSha256 || verified.identity.clockKind !== identity.clockKind) throw new Error("Saved frame-clock identity changed. Grading is blocked.");
  const rawCursor = Number(draft.payload.cursorFrame ?? 0);
  const cursorFrame = Number.isInteger(rawCursor) ? Math.max(0,Math.min(identity.frameCount-1,rawCursor)) : 0;
  return { file, identity, timing: verified.timing, draft, cursorFrame };
}
