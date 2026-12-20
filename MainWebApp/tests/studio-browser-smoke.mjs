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
