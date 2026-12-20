"use client";

import { useState } from "react";
import { createClient } from "@/lib/supabase/client";

const bucket = "studio-recordings";
const maxBytes = 50 * 1024 * 1024;
type SavedSession = { id: string; name: string };

/** Explicit, authenticated transfers directly to private object storage. */
export default function StudioStorage({ file, payload, onLoad }: {
  file: File | null; payload: object; onLoad: (file: File, payload: unknown) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [sessions, setSessions] = useState<SavedSession[]>([]);
  const run = async (action: () => Promise<void>) => {
    setBusy(true); setMessage("");
    try { await action(); } catch (error) {
      setMessage(error instanceof Error ? error.message : "Storage request failed.");
    } finally { setBusy(false); }
  };
  const owner = async () => {
    const client = createClient();
    const { data, error } = await client.auth.getUser();
    if (error || !data.user) throw new Error("Sign in to access private studio storage.");
    return { client, id: data.user.id };
  };
  const save = () => run(async () => {
    if (!file) throw new Error("Select or record a video first.");
    if (file.size > maxBytes) throw new Error("This upload exceeds the 50 MB studio limit.");
    const mime = file.type.split(";")[0];
    const ext = mime === "video/mp4" ? "mp4" : mime === "video/webm" ? "webm" : mime === "video/quicktime" ? "mov" : null;
    if (!ext) throw new Error("Upload requires an MP4, WebM or QuickTime video with a recognized media type.");
    const json = new Blob([JSON.stringify({ ...payload, videoFile: `source.${ext}`, originalName: file.name })], { type: "application/json" });
    if (json.size > maxBytes) throw new Error("Session data exceeds the 50 MB studio limit. Export it locally.");
    const { client, id } = await owner();
    const prefix = `${id}/${crypto.randomUUID()}`;
    const storage = client.storage.from(bucket);
    const videoPath = `${prefix}/source.${ext}`;
    const upload = await storage.upload(videoPath, file, { contentType: mime, upsert: false });
    if (upload.error) throw new Error(upload.error.message);
    const manifest = await storage.upload(`${prefix}/session.json`, json, { contentType: "application/json", upsert: false });
    if (manifest.error) {
      const cleanup = await storage.remove([videoPath]);
      throw new Error(`Session upload failed: ${manifest.error.message}${cleanup.error ? "; video cleanup failed" : ""}`);
    }
    setMessage("Video and session saved to your private storage.");
  });
  const list = () => run(async () => {
    const { client, id } = await owner();
    const { data, error } = await client.storage.from(bucket).list(id, { limit: 100, sortBy: { column: "created_at", order: "desc" } });
    if (error) throw new Error(error.message);
    setSessions((data ?? []).filter((item) => !item.id).map((item) => ({ id: item.name, name: item.created_at || item.name })));
    setMessage("Private sessions refreshed (up to 100).");
  });
  const load = (session: SavedSession) => run(async () => {
    if (!/^[a-f0-9-]{36}$/i.test(session.id)) throw new Error("Invalid session identifier.");
    const { client, id } = await owner();
    const storage = client.storage.from(bucket);
    const prefix = `${id}/${session.id}`;
    const manifest = await storage.download(`${prefix}/session.json`);
    if (manifest.error || !manifest.data) throw new Error(manifest.error?.message || "Session manifest unavailable.");
    const payload = JSON.parse(await manifest.data.text()) as { videoFile?: string; originalName?: string };
    if (!/^source\.(mp4|webm|mov)$/.test(payload.videoFile ?? "")) throw new Error("Invalid video reference.");
    const video = await storage.download(`${prefix}/${payload.videoFile}`);
    if (video.error || !video.data) throw new Error(video.error?.message || "Video unavailable.");
    onLoad(new File([video.data], payload.originalName || payload.videoFile!, { type: video.data.type }), payload);
    setMessage("Private session loaded.");
  });
  return <section className="surface-card px-5 py-5 md:px-8">
    <h2 className="text-xl font-semibold">Private storage</h2>
    <p className="mt-2 text-sm text-muted-foreground">Sign in to save or reopen your own video and session. Uploads are explicit and limited to 50 MB per file.</p>
    <div className="mt-3 flex flex-wrap gap-2">
      <button type="button" className="button-primary" disabled={busy || !file} onClick={save}>Upload video and session</button>
      <button type="button" className="button-secondary" disabled={busy} onClick={list}>List my sessions</button>
    </div>
    <div className="mt-3 flex flex-wrap gap-2">{sessions.map((session) => <button key={session.id} type="button" className="button-secondary" disabled={busy} onClick={() => load(session)}>{session.name}</button>)}</div>
    <p className="mt-2 text-sm text-muted-foreground" role="status">{message}</p>
  </section>;
}
