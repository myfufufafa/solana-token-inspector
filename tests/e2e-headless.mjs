#!/usr/bin/env node
/**
 * Headless end-to-end test for the Solana Token Inspector Anna App.
 *
 * Drives the real `anna-app dev` mock dashboard in headless Chrome over CDP:
 * dashboard auto-creates a session -> mounts the bundle iframe -> the bundle
 * connects via the real Anna App SDK (postMessage) -> fills the USDC mint ->
 * submits -> reads facts / flags / LLM explanation from the iframe DOM.
 *
 * No login, no publish. The LLM leg uses the --mock-llm fixture, so the
 * explanation asserted here is the canned fixture text.
 *
 * Prereq: `anna-app dev --mock-llm fixtures/mock-llm.jsonl --port 5180`
 * running in another terminal (from the repo root).
 *
 * Usage:
 *   node tests/e2e-headless.mjs [dashboard-url]
 *   CHROME=/path/to/chrome node tests/e2e-headless.mjs
 *
 * Exit code 0 = all assertions passed.
 */
import { spawn } from "node:child_process";

const DASH = process.argv[2] || "http://127.0.0.1:5180/";
const CHROME = process.env.CHROME || "/opt/meta-chromium/chrome";
const DEBUG_PORT = 9333;
const PROFILE = "/tmp/chrome-e2e-profile";

const USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitFor(fn, timeoutMs, label) {
  const t0 = Date.now();
  for (;;) {
    try {
      const v = await fn();
      if (v) return v;
    } catch { /* retry */ }
    if (Date.now() - t0 > timeoutMs) throw new Error(`timeout waiting for: ${label}`);
    await sleep(500);
  }
}

const chrome = spawn(CHROME, [
  "--headless=new", "--no-sandbox", "--disable-gpu",
  `--remote-debugging-port=${DEBUG_PORT}`,
  `--user-data-dir=${PROFILE}`, "about:blank",
], { stdio: "ignore" });

const report = { assertions: [], consoleErrors: [], exceptions: [] };
let failures = 0;
function check(name, cond, extra = "") {
  report.assertions.push({ name, pass: !!cond, extra: cond ? "" : String(extra).slice(0, 300) });
  console.log(`  ${cond ? "PASS" : "FAIL"} ${name}${cond ? "" : " — " + String(extra).slice(0, 300)}`);
  if (!cond) failures++;
}

let ws;
try {
  await waitFor(async () => {
    const r = await fetch(`http://127.0.0.1:${DEBUG_PORT}/json/version`);
    return r.ok;
  }, 30000, "chrome devtools endpoint");

  // Open the dashboard in a new tab.
  const res = await fetch(
    `http://127.0.0.1:${DEBUG_PORT}/json/new?${encodeURIComponent(DASH)}`,
    { method: "PUT" },
  );
  const target = await res.json();
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.onopen = resolve;
    ws.onerror = reject;
  });

  let msgId = 0;
  const pending = new Map();
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      pending.get(msg.id)(msg);
      pending.delete(msg.id);
    } else if (msg.method === "Runtime.exceptionThrown") {
      const d = msg.params?.exceptionDetails;
      report.exceptions.push(d?.text + " " + (d?.exception?.description || ""));
    } else if (msg.method === "Runtime.consoleAPICalled" && msg.params?.type === "error") {
      report.consoleErrors.push(msg.params.args.map((a) => a.value ?? a.description ?? "").join(" "));
    }
  };
  const send = (method, params = {}) => new Promise((resolve) => {
    const id = ++msgId;
    pending.set(id, resolve);
    ws.send(JSON.stringify({ id, method, params }));
  });
  const evalJs = async (expression) => {
    const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (r.result?.exceptionDetails) throw new Error("evaluate failed: " + JSON.stringify(r.result.exceptionDetails).slice(0, 300));
    return r.result?.result?.value;
  };

  await send("Runtime.enable");
  await send("Page.enable");

  // 1. Dashboard mounts the app iframe; bundle connects via the real SDK.
  const status = await waitFor(async () => {
    const t = await evalJs(`(() => {
      const f = document.getElementById('app');
      const d = f && f.contentDocument;
      const s = d && d.getElementById('status');
      return s ? s.textContent : null;
    })()`);
    return t === "Ready." ? t : null;
  }, 30000, "bundle status == Ready.");
  check("bundle boots in harness iframe, SDK connected (status Ready.)", status === "Ready.");

  // 2. Fill the USDC mint and submit.
  await evalJs(`(() => {
    const f = document.getElementById('app');
    const d = f.contentDocument;
    d.getElementById('mint-input').value = ${JSON.stringify(USDC)};
    d.getElementById('inspect-form').requestSubmit();
    return true;
  })()`);

  // 3. Wait for facts + explanation to render.
  const done = await waitFor(async () => {
    const t = await evalJs(`(() => {
      const d = document.getElementById('app').contentDocument;
      const st = d.getElementById('status')?.textContent || "";
      const ex = d.getElementById('explanation')?.textContent || "";
      return st.startsWith("Done") && ex.length > 20 ? { status: st, explanation: ex } : null;
    })()`);
    return t;
  }, 60000, "inspection completes (status Done + explanation)");
  check("inspection completes in UI", !!done, JSON.stringify(done)?.slice(0, 200));

  const dom = await evalJs(`(() => {
    const d = document.getElementById('app').contentDocument;
    return {
      status: d.getElementById('status')?.textContent,
      facts: d.getElementById('facts')?.innerText,
      flags: d.getElementById('flags')?.innerText,
      explanation: d.getElementById('explanation')?.textContent,
      note: d.getElementById('explanation-note')?.textContent,
    };
  })()`);
  console.log("  --- rendered facts ---");
  console.log((dom.facts || "").split("\n").map((l) => "  " + l).join("\n"));
  console.log("  --- rendered flags ---");
  console.log((dom.flags || "").split("\n").map((l) => "  " + l).join("\n"));
  console.log("  --- explanation (first 200 chars) ---");
  console.log("  " + (dom.explanation || "").slice(0, 200));

  check("facts show supply + decimals", /Total supply/.test(dom.facts || "") && /Decimals/.test(dom.facts || ""));
  check("facts show live USDC supply", /9,\d{3},\d{3},\d{3}/.test(dom.facts || ""), dom.facts);
  check("flags show active mint authority", /Mint authority still active/.test(dom.flags || ""));
  check("flags show active freeze authority", /Freeze authority still active/.test(dom.flags || ""));
  check("explanation comes from mock LLM fixture", /8\.84 billion/.test(dom.explanation || ""), dom.explanation);
  check("explanation note names the model", /mock/.test(dom.note || ""), dom.note);
  check("no page exceptions", report.exceptions.length === 0, report.exceptions.join(" | "));
  check("no console errors", report.consoleErrors.length === 0, report.consoleErrors.join(" | "));
} catch (e) {
  failures++;
  console.log("  FAIL harness error: " + e.message);
} finally {
  try { ws?.close(); } catch {}
  chrome.kill("SIGKILL");
}

console.log(`\n${report.assertions.filter((a) => a.pass).length}/${report.assertions.length} assertions passed`);
process.exit(failures ? 1 : 0);
