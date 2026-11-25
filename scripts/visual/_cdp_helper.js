#!/usr/bin/env node
// ==============================================================================
// _cdp_helper.js - Shared CDP Session Connector for process-task visual scripts
// Connects to repo-browser-session (.browser/bin/chrome.sh) when available,
// or an explicit --cdp URL/port, falling back to ephemeral headless Chrome.
// ==============================================================================

const http = require('http');
const fs = require('fs');
const path = require('path');
const { spawn, execFileSync } = require('child_process');

function findDotBrowserScript(startDir) {
  let cur = path.resolve(startDir || process.cwd());
  for (let i = 0; i < 6; i++) {
    const candidate = path.join(cur, '.browser', 'bin', 'chrome.sh');
    if (fs.existsSync(candidate)) {
      return { chromeSh: candidate, repoDir: cur };
    }
    const parent = path.dirname(cur);
    if (parent === cur) break;
    cur = parent;
  }
  return null;
}

function getArgFrom(argv, flag) {
  const idx = argv.indexOf(flag);
  return idx !== -1 && idx + 1 < argv.length ? argv[idx + 1] : null;
}

function normalizeCdpBaseUrl(val) {
  if (!val) return null;
  if (/^\d+$/.test(String(val).trim())) {
    return `http://127.0.0.1:${String(val).trim()}`;
  }
  return String(val).replace(/\/+$/, '');
}

function httpGetJson(url) {
  return new Promise((resolve, reject) => {
    http.get(url, (res) => {
      let body = '';
      res.on('data', (chunk) => { body += chunk; });
      res.on('end', () => {
        try {
          resolve(JSON.parse(body));
        } catch (e) {
          reject(new Error(`Invalid JSON from ${url}: ${e.message}`));
        }
      });
    }).on('error', reject);
  });
}

function resolveChromeBin() {
  const candidates = ['google-chrome-stable', 'google-chrome', 'chromium', 'chromium-browser'];
  for (const bin of candidates) {
    try {
      const resolved = execFileSync('which', [bin], { stdio: ['ignore', 'pipe', 'ignore'] }).toString().trim();
      if (resolved) return resolved;
    } catch (_) {}
  }
  return 'google-chrome';
}

function resolveRepoBrowserCdp(repoDir, autoStart = true) {
  const found = findDotBrowserScript(repoDir);
  if (!found) return null;

  const { chromeSh } = found;
  const env = Object.assign({}, process.env, { BROWSER_HEADLESS: process.env.BROWSER_HEADLESS || '1' });

  let statusCode = 0;
  try {
    execFileSync(chromeSh, ['status'], { env, stdio: 'ignore' });
  } catch (err) {
    statusCode = typeof err.status === 'number' ? err.status : 1;
  }

  if (statusCode === 3) {
    throw new Error(`.browser port is held by another process (chrome.sh status exited 3 in ${found.repoDir}).`);
  }

  if (statusCode !== 0) {
    if (!autoStart) {
      throw new Error(`.browser session is not running in ${found.repoDir} (run '${chromeSh} start' or omit --no-auto-start).`);
    }
    execFileSync(chromeSh, ['start'], { env, stdio: 'pipe' });
  }

  const cdpOut = execFileSync(chromeSh, ['cdp-url'], { env, stdio: ['ignore', 'pipe', 'pipe'] }).toString().trim();
  const cdpUrl = normalizeCdpBaseUrl(cdpOut);
  if (!cdpUrl) {
    throw new Error(`chrome.sh cdp-url returned empty output in ${found.repoDir}`);
  }
  return { cdpUrl, source: `repo-browser-session (${found.repoDir})` };
}

async function openCdpSession(options = {}) {
  const argv = options.argv || process.argv.slice(2);
  const explicitCdp = normalizeCdpBaseUrl(options.cdp || getArgFrom(argv, '--cdp') || process.env.BROWSER_CDP_URL);
  const repoDir = options.repoDir || getArgFrom(argv, '--repo') || process.cwd();
  const noAutoStart = options.noAutoStart || argv.includes('--no-auto-start');
  const width = options.width || 1440;
  const height = options.height || 900;

  let cdpBaseUrl = explicitCdp;
  let source = explicitCdp ? 'explicit-cdp' : 'ephemeral-headless';
  let ephemeralChrome = null;

  if (!cdpBaseUrl) {
    const repoCdp = resolveRepoBrowserCdp(repoDir, !noAutoStart);
    if (repoCdp) {
      cdpBaseUrl = repoCdp.cdpUrl;
      source = repoCdp.source;
    }
  }

  if (!cdpBaseUrl) {
    const port = 9340 + Math.floor(Math.random() * 55);
    const chromeBin = resolveChromeBin();
    ephemeralChrome = spawn(chromeBin, [
      '--headless=new',
      `--remote-debugging-port=${port}`,
      '--remote-debugging-address=127.0.0.1',
      `--window-size=${width},${height}`,
      '--disable-gpu',
      '--no-sandbox',
      '--incognito',
    ], { stdio: 'ignore' });

    for (let attempt = 0; attempt < 15; attempt++) {
      await new Promise((r) => setTimeout(r, 250));
      try {
        await httpGetJson(`http://127.0.0.1:${port}/json/version`);
        cdpBaseUrl = `http://127.0.0.1:${port}`;
        break;
      } catch (_) {}
    }
    if (!cdpBaseUrl) {
      ephemeralChrome.kill('SIGKILL');
      throw new Error('Failed to start ephemeral headless Chrome CDP endpoint.');
    }
  }

  const targets = await httpGetJson(`${cdpBaseUrl}/json/list`);
  const page = targets.find((t) => t.type === 'page');
  if (!page || !page.webSocketDebuggerUrl) {
    if (ephemeralChrome) ephemeralChrome.kill('SIGKILL');
    throw new Error(`No page target found at CDP endpoint: ${cdpBaseUrl}`);
  }

  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.onopen = resolve;
    ws.onerror = (e) => reject(new Error(`WebSocket connection failed to ${page.webSocketDebuggerUrl}: ${e.message || 'error'}`));
  });

  let nextId = 1;
  const listeners = new Set();
  ws.addEventListener('message', (event) => {
    let msg;
    try { msg = JSON.parse(event.data); } catch (_) { return; }
    for (const fn of listeners) fn(msg);
  });

  function send(method, params = {}) {
    return new Promise((resolve, reject) => {
      const id = nextId++;
      const handler = (msg) => {
        if (msg.id === id) {
          listeners.delete(handler);
          if (msg.error) reject(new Error(msg.error.message || JSON.stringify(msg.error)));
          else resolve(msg.result);
        }
      };
      listeners.add(handler);
      ws.send(JSON.stringify({ id, method, params }));
    });
  }

  function onEvent(fn) {
    listeners.add(fn);
    return () => listeners.delete(fn);
  }

  async function setViewport(w, h, dpr = 1, mobile = false) {
    await send('Emulation.setDeviceMetricsOverride', {
      width: w,
      height: h,
      deviceScaleFactor: dpr,
      mobile: Boolean(mobile),
    });
  }

  async function cleanup() {
    try {
      if (ws.readyState === WebSocket.OPEN) ws.close();
    } catch (_) {}
    if (ephemeralChrome) {
      try { ephemeralChrome.kill('SIGKILL'); } catch (_) {}
    }
  }

  return {
    cdpBaseUrl,
    source,
    isPersistent: !ephemeralChrome,
    send,
    onEvent,
    setViewport,
    cleanup,
  };
}

module.exports = {
  openCdpSession,
  findDotBrowserScript,
  getArgFrom,
};
