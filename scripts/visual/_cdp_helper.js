#!/usr/bin/env node
// ==============================================================================
// _cdp_helper.js - Shared CDP Session Connector for process-task visual scripts
// Connects to repo-browser-session (.browser/bin/chrome.sh) when available,
// or an explicit --cdp URL/port, falling back to ephemeral headless Chrome.
// ==============================================================================

const http = require('http');
const net = require('net');
const os = require('os');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { pathToFileURL } = require('url');
const { spawn, execFileSync } = require('child_process');

const _rbsCoreCache = new Map();

function resolveRepoBrowserCorePath(cwd = process.cwd(), home = os.homedir()) {
  const candidates = [
    process.env.REPO_BROWSER_SKILL_DIR,
    path.join(cwd, '.gemini', 'skills', 'repo-browser-session'),
    path.join(cwd, '.claude', 'skills', 'repo-browser-session'),
    path.join(cwd, '.codex', 'skills', 'repo-browser-session'),
    path.join(cwd, '.agents', 'skills', 'repo-browser-session'),
    path.resolve(__dirname, '..', '..', '..', 'repo-browser-session'),
    path.join(home, '.gemini', 'config', 'skills', 'repo-browser-session'),
    path.join(home, '.gemini', 'antigravity', 'skills', 'repo-browser-session'),
    path.join(home, '.claude', 'skills', 'repo-browser-session'),
    path.join(home, '.codex', 'skills', 'repo-browser-session'),
    path.join(home, '.agents', 'skills', 'repo-browser-session'),
  ];
  for (const dir of candidates) {
    if (!dir) continue;
    const corePath = path.join(dir, 'scripts', 'core.mjs');
    if (fs.existsSync(corePath)) {
      return { skillDir: dir, corePath };
    }
  }
  return null;
}

/**
 * Dynamically load repo-browser-session's zero-Playwright pure-CDP core (scripts/core.mjs).
 * Returns { core, skillDir, corePath } or null if unavailable (graceful degradation).
 */
async function loadRepoBrowserCore(cwd = process.cwd(), { noCache = false } = {}) {
  const found = resolveRepoBrowserCorePath(cwd);
  if (!found) return null;
  if (!noCache && _rbsCoreCache.has(found.corePath)) {
    return _rbsCoreCache.get(found.corePath);
  }
  try {
    const core = await import(pathToFileURL(found.corePath).href);
    const loaded = { core, skillDir: found.skillDir, corePath: found.corePath };
    _rbsCoreCache.set(found.corePath, loaded);
    return loaded;
  } catch (_) {
    return null;
  }
}

/**
 * Pick the primary usable page target, skipping devtools://, chrome-extension://, and chrome:// tabs.
 */
function selectPrimaryTarget(targets) {
  const pages = Array.isArray(targets) ? targets.filter((t) => t && t.type === 'page') : [];
  const usable = pages.find((t) => !/^(?:devtools|chrome-extension|chrome):\/\//i.test(t.url || ''));
  return usable || pages[0] || null;
}

function connectRawWebSocket(wsUrl) {
  return new Promise((resolve, reject) => {
    const u = new URL(wsUrl);
    const key = crypto.randomBytes(16).toString('base64');
    const req = http.request({
      hostname: u.hostname,
      port: u.port || 80,
      path: `${u.pathname}${u.search}`,
      method: 'GET',
      headers: {
        Connection: 'Upgrade',
        Upgrade: 'websocket',
        'Sec-WebSocket-Version': '13',
        'Sec-WebSocket-Key': key,
      },
    });

    req.on('error', (err) => reject(new Error(`WebSocket connection failed to ${wsUrl}: ${err.message}`)));
    req.on('upgrade', (res, socket) => {
      let buf = Buffer.alloc(0);
      let closed = false;
      const msgHandlers = new Set();

      function sendFrame(opcode, payloadBuf) {
        if (closed) return;
        const len = payloadBuf.length;
        const mask = crypto.randomBytes(4);
        let hdr;
        if (len < 126) {
          hdr = Buffer.alloc(2);
          hdr[0] = 0x80 | opcode;
          hdr[1] = 0x80 | len;
        } else if (len < 65536) {
          hdr = Buffer.alloc(4);
          hdr[0] = 0x80 | opcode;
          hdr[1] = 0x80 | 126;
          hdr.writeUInt16BE(len, 2);
        } else {
          hdr = Buffer.alloc(10);
          hdr[0] = 0x80 | opcode;
          hdr[1] = 0x80 | 127;
          hdr.writeUInt32BE(0, 2);
          hdr.writeUInt32BE(len, 6);
        }
        const masked = Buffer.allocUnsafe(len);
        for (let i = 0; i < len; i++) masked[i] = payloadBuf[i] ^ mask[i & 3];
        socket.write(Buffer.concat([hdr, mask, masked]));
      }

      let fragChunks = [];
      let fragOpcode = 0;
      socket.on('data', (chunk) => {
        buf = Buffer.concat([buf, chunk]);
        while (buf.length >= 2) {
          const b0 = buf[0];
          const b1 = buf[1];
          const fin = Boolean(b0 & 0x80);
          const opcode = b0 & 0x0f;
          const isMasked = Boolean(b1 & 0x80);
          let payloadLen = b1 & 0x7f;
          let offset = 2;
          if (payloadLen === 126) {
            if (buf.length < 4) return;
            payloadLen = buf.readUInt16BE(2);
            offset = 4;
          } else if (payloadLen === 127) {
            if (buf.length < 10) return;
            payloadLen = buf.readUInt32BE(2) * 4294967296 + buf.readUInt32BE(6);
            offset = 10;
          }
          const maskLen = isMasked ? 4 : 0;
          if (buf.length < offset + maskLen + payloadLen) return;
          const payload = Buffer.from(buf.subarray(offset + maskLen, offset + maskLen + payloadLen));
          if (isMasked) {
            const m = buf.subarray(offset, offset + 4);
            for (let i = 0; i < payloadLen; i++) payload[i] ^= m[i & 3];
          }
          buf = buf.subarray(offset + maskLen + payloadLen);

          if (opcode === 0x8) {
            closed = true;
            socket.end();
            return;
          }
          if (opcode === 0x9) {
            sendFrame(0xA, payload);
            continue;
          }
          if (opcode === 0xA) continue;
          if (opcode === 0x1 || opcode === 0x2 || opcode === 0x0) {
            if (opcode !== 0x0) {
              fragOpcode = opcode;
              fragChunks = [payload];
            } else {
              fragChunks.push(payload);
            }
            if (fin && fragOpcode === 0x1) {
              const text = Buffer.concat(fragChunks).toString('utf8');
              fragChunks = [];
              for (const h of msgHandlers) h(text);
            }
          }
        }
      });

      socket.on('close', () => { closed = true; });
      socket.on('error', () => { closed = true; });

      resolve({
        onMessage(fn) { msgHandlers.add(fn); },
        send(text) { sendFrame(0x1, Buffer.from(String(text), 'utf8')); },
        close() {
          if (!closed) {
            try { sendFrame(0x8, Buffer.alloc(0)); } catch (_) {}
            closed = true;
            socket.destroy();
          }
        },
      });
    });
    req.end();
  });
}

async function openCdpWebSocket(wsUrl) {
  if (typeof WebSocket !== 'undefined') {
    const ws = new WebSocket(wsUrl);
    await new Promise((resolve, reject) => {
      ws.onopen = resolve;
      ws.onerror = (e) => reject(new Error(`WebSocket connection failed to ${wsUrl}: ${e.message || 'error'}`));
    });
    return {
      onMessage(fn) { ws.addEventListener('message', (ev) => fn(ev.data)); },
      send(text) { ws.send(text); },
      close() {
        try { if (ws.readyState === WebSocket.OPEN) ws.close(); } catch (_) {}
      },
    };
  }
  return connectRawWebSocket(wsUrl);
}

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
  if (process.env.CHROME_BIN && fs.existsSync(process.env.CHROME_BIN)) {
    return process.env.CHROME_BIN;
  }
  if (process.platform === 'win32') {
    const winRoots = [process.env.PROGRAMFILES, process.env['PROGRAMFILES(X86)'], process.env.LOCALAPPDATA].filter(Boolean);
    const relPaths = [
      path.join('Google', 'Chrome', 'Application', 'chrome.exe'),
      path.join('Chromium', 'Application', 'chrome.exe'),
      path.join('Microsoft', 'Edge', 'Application', 'msedge.exe'),
    ];
    for (const root of winRoots) {
      for (const rel of relPaths) {
        const cand = path.join(root, rel);
        if (fs.existsSync(cand)) return cand;
      }
    }
    return 'chrome.exe';
  }
  if (process.platform === 'darwin') {
    const macCands = [
      '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
      '/Applications/Chromium.app/Contents/MacOS/Chromium',
    ];
    for (const cand of macCands) {
      if (fs.existsSync(cand)) return cand;
    }
  }
  const candidates = ['google-chrome-stable', 'google-chrome', 'chromium', 'chromium-browser'];
  for (const bin of candidates) {
    try {
      const resolved = execFileSync('which', [bin], { stdio: ['ignore', 'pipe', 'ignore'] }).toString().trim();
      if (resolved) return resolved;
    } catch (_) {}
  }
  return 'google-chrome';
}

function resolveGitBashWin32() {
  if (process.env.PT_BASH_BIN && fs.existsSync(process.env.PT_BASH_BIN)) {
    return process.env.PT_BASH_BIN;
  }
  const winRoots = [process.env.PROGRAMFILES, process.env['PROGRAMFILES(X86)']].filter(Boolean);
  const cands = [];
  for (const root of winRoots) {
    cands.push(path.join(root, 'Git', 'bin', 'bash.exe'), path.join(root, 'Git', 'usr', 'bin', 'bash.exe'));
  }
  if (process.env.LOCALAPPDATA) {
    cands.push(
      path.join(process.env.LOCALAPPDATA, 'Programs', 'Git', 'bin', 'bash.exe'),
      path.join(process.env.LOCALAPPDATA, 'Programs', 'Git', 'usr', 'bin', 'bash.exe')
    );
  }
  for (const cand of cands) {
    if (fs.existsSync(cand)) return cand;
  }
  return 'bash';
}

function execShellScript(scriptPath, args, opts) {
  if (process.platform === 'win32') {
    return execFileSync(resolveGitBashWin32(), [scriptPath, ...args], opts);
  }
  return execFileSync(scriptPath, args, opts);
}

function resolveRepoBrowserCdp(repoDir, autoStart = true) {
  const found = findDotBrowserScript(repoDir);
  if (!found) return null;

  const { chromeSh } = found;
  // Preserve repo config.env BROWSER_HEADLESS (default visible focus-safe) unless explicitly overridden.
  const env = Object.assign({}, process.env);

  let statusCode = 0;
  try {
    execShellScript(chromeSh, ['status'], { env, stdio: 'ignore' });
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
    execShellScript(chromeSh, ['start'], { env, stdio: 'pipe' });
  }

  const cdpOut = execShellScript(chromeSh, ['cdp-url'], { env, stdio: ['ignore', 'pipe', 'pipe'] }).toString().trim();
  const cdpUrl = normalizeCdpBaseUrl(cdpOut);
  if (!cdpUrl) {
    throw new Error(`chrome.sh cdp-url returned empty output in ${found.repoDir}`);
  }
  return { cdpUrl, source: `repo-browser-session (${found.repoDir})` };
}

async function resolveTmpRepoBrowserCdp(repoDir) {
  const found = findDotBrowserScript(repoDir);
  if (!found) return null;

  const { chromeSh } = found;
  for (let attempt = 0; attempt < 3; attempt++) {
    const port = await pickEphemeralPort();
    const env = Object.assign({}, process.env, {
      BROWSER_HEADLESS: process.env.BROWSER_HEADLESS || '1',
      BROWSER_TMP_PROFILE: '1',
      BROWSER_CDP_PORT: String(port),
      BROWSER_URL: 'about:blank',
    });
    try {
      execShellScript(chromeSh, ['start'], { env, stdio: 'pipe' });
      const cdpOut = execShellScript(chromeSh, ['cdp-url'], { env, stdio: ['ignore', 'pipe', 'pipe'] }).toString().trim();
      const cdpUrl = normalizeCdpBaseUrl(cdpOut) || `http://127.0.0.1:${port}`;
      const stopTmp = () => {
        try { execShellScript(chromeSh, ['stop'], { env, stdio: 'ignore' }); } catch (_) {}
      };
      return {
        cdpUrl,
        source: `repo-browser-session-tmp (${found.repoDir}:${port})`,
        stopTmp,
      };
    } catch (err) {
      try { execShellScript(chromeSh, ['stop'], { env, stdio: 'ignore' }); } catch (_) {}
      if (attempt === 2) {
        throw new Error(`Failed to launch throwaway BROWSER_TMP_PROFILE=1 session in ${found.repoDir}: ${err.message}`);
      }
    }
  }
  return null;
}

function pickEphemeralPort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on('error', reject);
    srv.listen(0, '127.0.0.1', () => {
      const addr = srv.address();
      const port = addr && typeof addr === 'object' ? addr.port : 0;
      srv.close(() => (port ? resolve(port) : reject(new Error('Failed to allocate ephemeral port'))));
    });
  });
}

async function openCdpSession(options = {}) {
  const argv = options.argv || process.argv.slice(2);
  const envCdp =
    process.env.CDP_URL ||
    process.env.BROWSER_CDP_URL ||
    (process.env.BROWSER_CDP_PORT ? `http://127.0.0.1:${process.env.BROWSER_CDP_PORT}` : '');
  const explicitCdp = normalizeCdpBaseUrl(options.cdp || getArgFrom(argv, '--cdp') || envCdp);
  const repoDir = options.repoDir || getArgFrom(argv, '--repo') || process.cwd();
  const noAutoStart = options.noAutoStart || argv.includes('--no-auto-start');
  const tmpProfile = Boolean(options.tmpProfile || argv.includes('--tmp-profile'));
  const width = options.width || 1440;
  const height = options.height || 900;

  let cdpBaseUrl = explicitCdp;
  let source = explicitCdp ? 'explicit-cdp' : 'ephemeral-headless';
  let ephemeralChrome = null;
  let stopTmpSession = null;

  if (!cdpBaseUrl && tmpProfile) {
    const tmpCdp = await resolveTmpRepoBrowserCdp(repoDir);
    if (tmpCdp) {
      cdpBaseUrl = tmpCdp.cdpUrl;
      source = tmpCdp.source;
      stopTmpSession = tmpCdp.stopTmp;
    }
  }

  if (!cdpBaseUrl && !tmpProfile) {
    const repoCdp = resolveRepoBrowserCdp(repoDir, !noAutoStart);
    if (repoCdp) {
      cdpBaseUrl = repoCdp.cdpUrl;
      source = repoCdp.source;
    }
  }

  if (!cdpBaseUrl) {
    console.error('[repo-browser-session] .browser/bin/chrome.sh not found; falling back to ephemeral headless Chrome (scaffold via repo-browser-session/scripts/scaffold-browser-session.sh for isolated persistent profile).');
    const port = await pickEphemeralPort();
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
  const page = selectPrimaryTarget(targets);
  if (!page || !page.webSocketDebuggerUrl) {
    if (ephemeralChrome) ephemeralChrome.kill('SIGKILL');
    if (stopTmpSession) stopTmpSession();
    throw new Error(`No page target found at CDP endpoint: ${cdpBaseUrl}`);
  }

  const ws = await openCdpWebSocket(page.webSocketDebuggerUrl);

  let nextId = 1;
  const listeners = new Set();
  ws.onMessage((rawData) => {
    let msg;
    try { msg = JSON.parse(rawData); } catch (_) { return; }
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
      dontSetVisibleSize: true,
    });
  }

  // Focus-safe: keep visible Chrome responsive without bringing OS window to front.
  await send('Emulation.setFocusEmulationEnabled', { enabled: true }).catch(() => {});

  async function cleanup() {
    try { ws.close(); } catch (_) {}
    if (ephemeralChrome) {
      try { ephemeralChrome.kill('SIGKILL'); } catch (_) {}
    }
    if (stopTmpSession) {
      stopTmpSession();
    }
  }

  return {
    cdpBaseUrl,
    source,
    isPersistent: !ephemeralChrome && !stopTmpSession,
    send,
    onEvent,
    setViewport,
    cleanup,
  };
}

const OBSTRUCTION_DISMISS_EXPRESSION = `
  (() => {
    const pbar = document.querySelector('#PBarNextFrameWrapper, #admin-bar-iframe, iframe[src*="preview_bar"]');
    if (pbar) pbar.remove();

    const popups = document.querySelectorAll('.modal, .popup, .newsletter-popup, [id*="klaviyo"], [class*="privy"], .cc-banner, #onetrust-banner-sdk');
    popups.forEach(p => {
      p.style.display = 'none';
      p.style.visibility = 'hidden';
    });

    if (popups.length > 0) {
      if (document.body && document.body.style.overflow === 'hidden') document.body.style.overflow = '';
      if (document.documentElement && document.documentElement.style.overflow === 'hidden') document.documentElement.style.overflow = '';
    }
  })()
`;

async function dismissObstructions(send) {
  await send('Runtime.evaluate', { expression: OBSTRUCTION_DISMISS_EXPRESSION });
  await new Promise(r => setTimeout(r, 250));
}

function classifyErrorSource(entryUrl, targetUrl) {
  if (!entryUrl || !String(entryUrl).startsWith('http')) return 'first-party';
  try {
    const targetHost = new URL(targetUrl).hostname.replace(/^www\./, '').toLowerCase();
    const parsed = new URL(entryUrl);
    const entryHost = parsed.hostname.replace(/^www\./, '').toLowerCase();
    if (entryHost !== targetHost && !entryHost.endsWith('.' + targetHost)) {
      return 'third-party';
    }
    if (parsed.pathname.startsWith('/apps/')) {
      return 'third-party';
    }
    return 'first-party';
  } catch (_) {
    return 'first-party';
  }
}

function extractStackUrl(stackTrace) {
  const frames = stackTrace && Array.isArray(stackTrace.callFrames) ? stackTrace.callFrames : [];
  for (const frame of frames) {
    if (frame && frame.url && frame.url.startsWith('http')) return frame.url;
  }
  return '';
}

function extractExceptionUrl(exceptionDetails) {
  if (!exceptionDetails) return '';
  if (exceptionDetails.url && exceptionDetails.url.startsWith('http')) return exceptionDetails.url;
  return extractStackUrl(exceptionDetails.stackTrace);
}

async function navigateAndWait(send, onEvent, url, opts = {}) {
  const timeoutMs = opts.timeoutMs || 8500;
  const settleMs = opts.settleMs != null ? opts.settleMs : 700;
  let off = () => {};
  const loadPromise = new Promise((resolve) => {
    const timer = setTimeout(() => { off(); resolve(false); }, timeoutMs);
    off = onEvent((msg) => {
      if (msg.method === 'Page.loadEventFired') {
        clearTimeout(timer);
        off();
        resolve(true);
      }
    });
  });
  await send('Page.navigate', { url });
  await loadPromise;
  if (settleMs > 0) await new Promise((r) => setTimeout(r, settleMs));
}

const KEY_CODE_MAP = {
  escape: { key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 },
  esc: { key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 },
  enter: { key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 },
  tab: { key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 },
  space: { key: ' ', code: 'Space', windowsVirtualKeyCode: 32 },
  arrowdown: { key: 'ArrowDown', code: 'ArrowDown', windowsVirtualKeyCode: 40 },
  arrowup: { key: 'ArrowUp', code: 'ArrowUp', windowsVirtualKeyCode: 38 },
  arrowleft: { key: 'ArrowLeft', code: 'ArrowLeft', windowsVirtualKeyCode: 37 },
  arrowright: { key: 'ArrowRight', code: 'ArrowRight', windowsVirtualKeyCode: 39 },
};

function buildLiveUrl(rawUrl) {
  try {
    const u = new URL(rawUrl);
    for (const k of ['preview_theme_id', 'pb', '_ab', '_fd', '_sc']) {
      u.searchParams.delete(k);
    }
    return u.toString();
  } catch (_) {
    return rawUrl;
  }
}

async function clearPreviewCookiesOnly(send) {
  try {
    const res = await send('Network.getAllCookies');
    const cookies = (res && Array.isArray(res.cookies)) ? res.cookies : [];
    for (const c of cookies) {
      if (c && c.name && /preview_theme|_shopify_s_p/i.test(c.name)) {
        await send('Network.deleteCookies', {
          name: c.name,
          domain: c.domain,
          path: c.path || '/',
        }).catch(() => {});
      }
    }
  } catch (_) {}
  await send('Runtime.evaluate', {
    expression: `(() => {
      document.cookie.split(';').forEach(c => {
        const name = c.split('=')[0].trim();
        if (/preview/i.test(name)) {
          document.cookie = name + '=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/';
        }
      });
    })()`,
  }).catch(() => {});
}

async function purgePreviewSession(send, origin, opts = {}) {
  if (opts && opts.isPersistent) {
    // Global Rule #3 Iron Law: NEVER blanket clearBrowserCookies on persistent .browser/profile
    await clearPreviewCookiesOnly(send);
    return;
  }
  await send('Network.clearBrowserCookies');
  if (origin) {
    try {
      await send('Storage.clearDataForOrigin', { origin, storageTypes: 'all' });
    } catch (_) {}
  }
  await clearPreviewCookiesOnly(send);
}

async function runActions(send, actions, opts = {}) {
  const results = [];
  let scrollBaselineY = null;
  const rbsCore = opts && opts.core ? opts.core : null;
  const refHelpers =
    (opts && opts.refHelpers) ||
    (rbsCore ? rbsCore.createRefHelpers({ cdp: { send }, cdpUrl: opts.cdpUrl || '', cwd: opts.cwd || process.cwd() }) : null);

  for (const rawSpec of actions || []) {
    const colonIdx = rawSpec.indexOf(':');
    if (colonIdx === -1) {
      throw new Error(`Invalid --action syntax '${rawSpec}'. Expected <click|hover|type|wait|scroll|scroll-y|press>:<arg>`);
    }
    const op = rawSpec.slice(0, colonIdx).trim().toLowerCase();
    const arg = rawSpec.slice(colonIdx + 1).trim();

    if (op === 'wait') {
      const ms = Math.min(Math.max(parseInt(arg, 10) || 500, 50), 15000);
      await new Promise((r) => setTimeout(r, ms));
      results.push({ op, arg: ms, ok: true });
      continue;
    }

    if (op === 'scroll-y') {
      const targetY = Math.max(0, parseInt(arg, 10) || 0);
      const yRes = await send('Runtime.evaluate', {
        expression: `(() => {
          window.scrollTo({ top: ${targetY}, behavior: 'instant' });
          return Math.round(window.scrollY || window.pageYOffset || 0);
        })()`,
        returnByValue: true,
      });
      await new Promise((r) => setTimeout(r, 150));
      scrollBaselineY = Number(yRes.result.value) || 0;
      results.push({ op, targetY, observedY: scrollBaselineY, ok: true });
      continue;
    }

    if (op === 'press') {
      const normKey = arg.toLowerCase();
      const spec = KEY_CODE_MAP[normKey] || {
        key: arg,
        code: arg.length === 1 ? `Key${arg.toUpperCase()}` : arg,
        windowsVirtualKeyCode: arg.length === 1 ? arg.toUpperCase().charCodeAt(0) : 0,
      };
      await send('Input.dispatchKeyEvent', {
        type: 'keyDown',
        key: spec.key,
        code: spec.code,
        windowsVirtualKeyCode: spec.windowsVirtualKeyCode,
      });
      if (spec.key.length === 1) {
        await send('Input.dispatchKeyEvent', { type: 'char', text: spec.key, key: spec.key });
      }
      await send('Input.dispatchKeyEvent', {
        type: 'keyUp',
        key: spec.key,
        code: spec.code,
        windowsVirtualKeyCode: spec.windowsVirtualKeyCode,
      });
      await new Promise((r) => setTimeout(r, 250));
      results.push({ op, key: spec.key, ok: true });
      continue;
    }

    if (op === 'type') {
      const eqIdx = arg.indexOf('=');
      if (eqIdx === -1) throw new Error(`Invalid type action '${rawSpec}'. Expected type:<selector|@eN>=<value>`);
      const sel = arg.slice(0, eqIdx).trim();
      const val = arg.slice(eqIdx + 1);
      if (sel.startsWith('@') && refHelpers) {
        await refHelpers.fillRef(sel, val);
        results.push({ op, selector: sel, ok: true });
        continue;
      }
      const res = await send('Runtime.evaluate', {
        expression: `(() => {
          const el = document.querySelector(${JSON.stringify(sel)});
          if (!el) return { ok: false, error: 'Selector not found: ' + ${JSON.stringify(sel)} };
          el.scrollIntoView({ block: 'center', behavior: 'instant' });
          el.focus();
          el.value = ${JSON.stringify(val)};
          el.dispatchEvent(new Event('input', { bubbles: true }));
          el.dispatchEvent(new Event('change', { bubbles: true }));
          return { ok: true };
        })()`,
        returnByValue: true,
      });
      const v = res.result.value;
      if (!v || !v.ok) throw new Error(v?.error || `Action failed: ${rawSpec}`);
      results.push({ op, selector: sel, ok: true });
      continue;
    }

    if (op === 'scroll' || op === 'click' || op === 'hover') {
      if (arg.startsWith('@') && refHelpers && (op === 'click' || op === 'hover')) {
        if (op === 'click') {
          await refHelpers.clickRef(arg);
          await new Promise((r) => setTimeout(r, 350));
        } else {
          const handle = await refHelpers.resolveRef(arg);
          try {
            const act = await rbsCore.checkObjectIdActionability({ send }, handle.objectId, { requireInViewport: false });
            const pt = act.clickPoint || (act.rect ? { x: Math.round(act.rect.x + act.rect.w / 2), y: Math.round(act.rect.y + act.rect.h / 2) } : null);
            if (!pt) throw new Error(`Ref ${arg} has no visible bounds for hover`);
            await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: pt.x, y: pt.y });
            await new Promise((r) => setTimeout(r, 300));
          } finally {
            await handle.release();
          }
        }
        results.push({ op, selector: arg, ok: true });
        continue;
      }
      const rectRes = await send('Runtime.evaluate', {
        expression: `(() => {
          const el = document.querySelector(${JSON.stringify(arg)});
          if (!el) return { ok: false, error: 'Selector not found: ' + ${JSON.stringify(arg)} };
          let r = el.getBoundingClientRect();
          let didScroll = false;
          if (${JSON.stringify(op)} === 'scroll' || r.top < 0 || r.bottom > window.innerHeight || r.left < 0 || r.right > window.innerWidth) {
            el.scrollIntoView({ block: 'center', behavior: 'instant' });
            r = el.getBoundingClientRect();
            didScroll = true;
          }
          return { ok: true, didScroll, scrollY: Math.round(window.scrollY || 0), x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2), w: Math.round(r.width), h: Math.round(r.height) };
        })()`,
        returnByValue: true,
      });
      const box = rectRes.result.value;
      if (!box || !box.ok) throw new Error(box?.error || `Action failed: ${rawSpec}`);
      if (op === 'scroll' || (op === 'click' && (scrollBaselineY === null || box.didScroll))) {
        scrollBaselineY = Number(box.scrollY) || 0;
      }

      if (op === 'hover') {
        await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: box.x, y: box.y });
        await new Promise((r) => setTimeout(r, 300));
      } else if (op === 'click') {
        if (rbsCore && typeof rbsCore.checkSelectorActionability === 'function') {
          const act = await rbsCore.checkSelectorActionability({ send }, arg, { requireInViewport: true });
          if (act && (act.disabled || act.occludedBy)) {
            const detail = act.occludedBy ? `occluded by ${act.occludedBy}` : `reasons=[${(act.reasons || []).join(', ')}]`;
            throw new Error(`Click target "${arg}" is not actionable (${detail})`);
          }
        }
        if (box.w > 0 && box.h > 0 && box.x >= 0 && box.y >= 0) {
          await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: box.x, y: box.y });
          await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: box.x, y: box.y, button: 'left', clickCount: 1 });
          await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: box.x, y: box.y, button: 'left', clickCount: 1 });
        } else {
          await send('Runtime.evaluate', {
            expression: `(() => { const el = document.querySelector(${JSON.stringify(arg)}); if (el) el.click(); })()`,
          });
        }
        await new Promise((r) => setTimeout(r, 350));
      } else {
        await new Promise((r) => setTimeout(r, 200));
      }
      results.push({ op, selector: arg, ok: true });
      continue;
    }

    throw new Error(`Unsupported --action op '${op}'. Use click, hover, type, wait, scroll, scroll-y, or press.`);
  }
  results.scrollBaselineY = scrollBaselineY;
  return results;
}

module.exports = {
  openCdpSession,
  pickEphemeralPort,
  connectRawWebSocket,
  openCdpWebSocket,
  findDotBrowserScript,
  selectPrimaryTarget,
  resolveRepoBrowserCorePath,
  loadRepoBrowserCore,
  getArgFrom,
  dismissObstructions,
  OBSTRUCTION_DISMISS_EXPRESSION,
  classifyErrorSource,
  extractStackUrl,
  extractExceptionUrl,
  navigateAndWait,
  runActions,
  buildLiveUrl,
  clearPreviewCookiesOnly,
  purgePreviewSession,
};
