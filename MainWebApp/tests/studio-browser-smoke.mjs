import { spawn } from "node:child_process";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

const profile = await mkdtemp(join(tmpdir(), "studio-smoke-"));
const chrome = spawn(process.env.CHROME_PATH || "C:/Program Files/Google/Chrome/Application/chrome.exe", [
  "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
  "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
  "--remote-debugging-port=0", `--user-data-dir=${profile}`, "about:blank",
], { windowsHide: true });
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
let socket;
try {
  const endpoint = await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("Chrome startup timed out")), 20000);
    chrome.on("error", reject);
    chrome.stderr.on("data", (data) => {
      const match = data.toString().match(/DevTools listening on ws:\/\/([^/]+)/);
      if (match) { clearTimeout(timer); resolve(match[1]); }
    });
  });
  const targets = await (await fetch(`http://${endpoint}/json/list`)).json();
  socket = new WebSocket(targets.find((target) => target.type === "page").webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
  let seq = 0;
  const pending = new Map();
  socket.onmessage = ({ data }) => {
    const message = JSON.parse(data);
    if (message.id && pending.has(message.id)) {
      const { resolve, reject } = pending.get(message.id);
      pending.delete(message.id);
      message.error ? reject(new Error(message.error.message)) : resolve(message.result);
    }
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++seq; pending.set(id, { resolve, reject }); socket.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async (expression) => {
    const result = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.text);
    return result.result.value;
  };
  const click = async (label) => {
    console.log("Waiting for", label);
    for (let n = 0; n < 45; n++) {
      const clicked = await evaluate(`(() => {const b = [...document.querySelectorAll('button')].find(x => x.textContent.trim() === ${JSON.stringify(label)} && !x.disabled); if(!b) return false; b.click(); return true;})()`);
      if (clicked) { console.log("Clicked", label); return; }
      if (n === 15) console.log("Page state:", await evaluate("document.location.href + ' ' + document.body.innerText.slice(0, 400)"));
      await sleep(1000);
    }
    throw new Error(`Button unavailable: ${label}`);
  };
  await send("Page.enable");
  await send("Page.navigate", { url: process.env.STUDIO_URL || "http://localhost:3077/workouts/annotation" });
  await click("Record workout");
  await click("Start camera");
  await click("Start recording");
  await sleep(3000);
  await click("Stop recording");
  await click("Open in annotation studio");
  await sleep(1500);
  const result = await evaluate(`({ video: !!document.querySelector('video[src^="blob:"]'), graph: document.body.innerText.includes("Interactive measurements"), pose: document.body.innerText.includes("3D pose") })`);
  if (!result.video || !result.graph || !result.pose) throw new Error(JSON.stringify(result));
  const encoded = await evaluate(`(async () => {
    const canvas = document.createElement("canvas"); canvas.width = 320; canvas.height = 240;
    const context = canvas.getContext("2d"); const stream = canvas.captureStream(15);
    const recorder = new MediaRecorder(stream, { mimeType: "video/webm" }); const chunks = [];
    recorder.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
    const finished = new Promise(resolve => { recorder.onstop = resolve; });
    recorder.start();
    const timer = setInterval(() => { context.fillStyle = "#248"; context.fillRect(0, 0, 320, 240); }, 40);
    await new Promise(resolve => setTimeout(resolve, 1200));
    recorder.stop(); await finished; clearInterval(timer); stream.getTracks().forEach(t => t.stop());
    const blob = new Blob(chunks, { type: "video/webm" });
    return await new Promise(resolve => { const reader = new FileReader(); reader.onload = () => resolve(reader.result.split(",")[1]); reader.readAsDataURL(blob); });
  })()`);
  const videoFixture = join(profile, "camera.webm");
  await writeFile(videoFixture, Buffer.from(encoded, "base64"));
  await click("Align a second camera");
  await send("DOM.enable");
  const alignmentDocument = await send("DOM.getDocument");
  const videoInputs = await send("DOM.querySelectorAll", { nodeId: alignmentDocument.root.nodeId, selector: 'input[type=file][accept="video/*"]' });
  if (videoInputs.nodeIds.length < 2) throw new Error("Second camera input missing");
  await send("DOM.setFileInputFiles", { nodeId: videoInputs.nodeIds.at(-1), files: [videoFixture] });
  let aligned = false;
  for (let n = 0; n < 30; n++) {
    aligned = await evaluate('document.body.innerText.includes("Shared primary time:")');
    if (aligned) break;
    await sleep(250);
  }
  if (!aligned) throw new Error("Two-camera shared time unavailable");
  await evaluate("window.confirm = () => true");
  await click("Close two-camera view");
  const primaryDocument = await send("DOM.getDocument");
  const primaryInput = await send("DOM.querySelector", { nodeId: primaryDocument.root.nodeId, selector: 'input[type=file][accept="video/*"]' });
  await send("DOM.setFileInputFiles", { nodeId: primaryInput.nodeId, files: [videoFixture] });
  await click("Analyze local video");
  let analyzed = false;
  for (let n = 0; n < 120; n++) {
    analyzed = await evaluate('document.body.innerText.includes("Analysis complete.")');
    if (analyzed) break;
    const failure = await evaluate('document.body.innerText.includes("Choose a video with a known duration") || document.body.innerText.includes("could not be decoded")');
    if (failure) throw new Error("Generated video could not be analyzed");
    await sleep(500);
  }
  if (!analyzed) throw new Error("Local video analysis did not finish");
  const fixture = join(profile, "fixture.json");
  await writeFile(fixture, JSON.stringify({
    fps: 30,
    frames: [
      { frameIndex: 0, timeElapsedS: 0, angles: { leftElbow: 90 }, worldLandmarks: [{ x: 0, y: 0, z: 0 }, { x: 1, y: 1, z: 0 }] },
      { frameIndex: 1, timeElapsedS: 0.1, angles: { leftElbow: 120 } },
    ],
    annotations: [],
  }));
  await send("DOM.enable");
  const { root } = await send("DOM.getDocument");
  const { nodeId } = await send("DOM.querySelector", { nodeId: root.nodeId, selector: 'input[type=file][accept*="application/json"]' });
  if (!nodeId) throw new Error("Session JSON input missing");
  await send("DOM.setFileInputFiles", { nodeId, files: [fixture] });
  for (let n = 0; n < 20; n++) {
    if (await evaluate('document.body.innerText.includes("Loaded fixture.json")')) break;
    await sleep(250);
  }
  if (!await evaluate('document.body.innerText.includes("Loaded fixture.json") && !!document.querySelector("svg path[d]")')) {
    throw new Error("Imported measurement graph did not render");
  }
  console.log("Browser capture smoke passed:", result);
} finally {
  socket?.close(); chrome.kill();
  await sleep(1000);
  await rm(profile, { recursive: true, force: true }).catch(() => {});
}
