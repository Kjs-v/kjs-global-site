// Shared by the browser scripts here: start a headless Chrome and drive its tabs over the DevTools
// protocol (no extra packages). Not a test on its own.
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

export const CHROME_PATH = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** A headless Chrome on `port`, with a new profile folder (`profilePrefix` + random) = its own cookies. */
export function launchChrome(chromePath, port, profilePrefix) {
  const profile = mkdtempSync(join(tmpdir(), profilePrefix));
  const proc = spawn(chromePath, ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--no-first-run', '--window-size=1280,900', 'about:blank'], { stdio: 'ignore' });
  return { proc, profile };
}

/** Also when a step crashes: no Chrome left running, and its profile folder deleted (for each { proc, profile }). */
export function cleanUpOnExit(chromes) {
  process.on('exit', () => {
    for (const c of chromes) {
      c.proc.kill();
      try { rmSync(c.profile, { recursive: true, force: true, maxRetries: 3 }); } catch { /* Chrome may still hold a file */ }
    }
  });
}

/** Wait (up to 10 s) until the Chrome on `port` answers. */
export async function waitForChrome(port) {
  for (let i = 0; i < 40; i++) { try { await fetch(`http://127.0.0.1:${port}/json/version`); break; } catch { await sleep(250); } }
}

/** Connect to a tab: send(method, params) resolves with the reply; every other message goes to onEvent. */
export async function connect(webSocketDebuggerUrl, onEvent) {
  const ws = new WebSocket(webSocketDebuggerUrl);
  await new Promise((r) => ws.addEventListener('open', r));
  let id = 0;
  const pending = new Map();
  const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  ws.addEventListener('message', (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); return; }
    onEvent(m);
  });
  return { ws, send };
}

/** evaluate(expr): runs `expr` in the page (promises awaited) and gives back its value. */
export const evaluator = (send) => async (expr) => (await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true })).result?.result?.value;

/**
 * A new tab (`url` as /json/new takes it) on the Chrome at `port`: { id, ws, send, evaluate, errors, loaded }.
 * errors = the page's JS exceptions, loaded = how many pages finished loading. onEvent(m, tab) sees every
 * DevTools event too (after these two).
 */
export async function newTab(port, url = 'about:blank', onEvent = () => {}) {
  const t = await (await fetch(`http://127.0.0.1:${port}/json/new?${url}`, { method: 'PUT' })).json();
  const tb = { errors: [], loaded: 0, id: t.id };
  const { ws, send } = await connect(t.webSocketDebuggerUrl, (m) => {
    if (m.method === 'Runtime.exceptionThrown') tb.errors.push(m.params.exceptionDetails.exception?.description?.split('\n')[0] ?? m.params.exceptionDetails.text);
    if (m.method === 'Page.loadEventFired') tb.loaded++;
    onEvent(m, tb);
  });
  tb.ws = ws;
  tb.send = send;
  await send('Runtime.enable');
  await send('Page.enable');
  tb.evaluate = evaluator(send);
  return tb;
}

/** open(path): go to `web` + path, wait for the page load (up to 30 s), then 1.5 s for its data. */
export const opener = (tab, web) => async (path) => { const n = tab.loaded; await tab.send('Page.navigate', { url: web + path }); for (let i = 0; i < 120 && tab.loaded === n; i++) await sleep(250); await sleep(1500); };
