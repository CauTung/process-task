#!/usr/bin/env node
// ==============================================================================
// audit_web_vitals.js - Senior CDP Web Vitals, Waterfall & Memory Leak Profiler
// Part of process-task skill (Antigravity Customization)
// Measures median across N runs (with warmup): TTFB, FCP, LCP, CLS, TBT/LongTasks,
// duplicate network fetches, oversized uncompressed assets, render-blocking resources,
// and optional K-cycle JS Heap / DOM Node / Event Listener leak detection.
// ==============================================================================

const fs = require('fs');
const path = require('path');
const {
  openCdpSession,
  dismissObstructions,
  navigateAndWait,
  runActions,
  buildLiveUrl,
  purgePreviewSession,
} = require('./_cdp_helper');

const PERF_OBSERVER_INIT = `
(() => {
  window.__pt_perf = { lcp: 0, fcp: 0, cls: 0, longTasks: [], tbt: 0 };
  try {
    if (typeof PerformanceObserver !== 'undefined') {
      new PerformanceObserver((list) => {
        for (const e of list.getEntries()) {
          if (e.startTime > window.__pt_perf.lcp) window.__pt_perf.lcp = e.startTime;
        }
      }).observe({ type: 'largest-contentful-paint', buffered: true });

      new PerformanceObserver((list) => {
        for (const e of list.getEntries()) {
          if (e.name === 'first-contentful-paint' && !window.__pt_perf.fcp) window.__pt_perf.fcp = e.startTime;
        }
      }).observe({ type: 'paint', buffered: true });

      new PerformanceObserver((list) => {
        for (const e of list.getEntries()) {
          if (!e.hadRecentInput) window.__pt_perf.cls += e.value || 0;
        }
      }).observe({ type: 'layout-shift', buffered: true });

      new PerformanceObserver((list) => {
        for (const e of list.getEntries()) {
          window.__pt_perf.longTasks.push(Math.round(e.duration));
          if (e.duration > 50) window.__pt_perf.tbt += (e.duration - 50);
        }
      }).observe({ type: 'longtask', buffered: true });
    }
  } catch (_) {}
})();
`;

function parseArgs(argv) {
  const opts = {
    url: null,
    baselineUrl: null,
    compareLive: false,
    repo: '.',
    cdp: null,
    runs: 3,
    warmup: 1,
    viewport: 1440,
    viewportExplicit: false,
    cacheMode: 'first-visit', // first-visit (clearBrowserCache, warm CDN) | repeat-visitor
    mobileThrottle: false,
    blockThirdParty: false,
    leakCycles: 0,
    actions: [],
    maxLcpRegressionPct: 15,
    maxTbtRegressionMs: 100,
    output: null,
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--help' || a === '-h') {
      console.log('Usage: node audit_web_vitals.js <url> [--runs 3] [--warmup 1] [--viewport 1440] [--cache-mode first-visit|repeat-visitor] [--mobile-throttle] [--block-third-party] [--leak-cycles 0] [--baseline-url <url>|--compare-live] [--output <file>]');
      process.exit(0);
    }
    if (!a.startsWith('--') && !opts.url) opts.url = a;
    else if (a === '--baseline-url' && argv[i + 1]) opts.baselineUrl = argv[++i];
    else if (a === '--compare-live') opts.compareLive = true;
    else if (a === '--repo' && argv[i + 1]) opts.repo = argv[++i];
    else if (a === '--cdp' && argv[i + 1]) opts.cdp = argv[++i];
    else if (a === '--runs' && argv[i + 1]) opts.runs = Math.max(1, parseInt(argv[++i], 10) || 3);
    else if (a === '--warmup' && argv[i + 1]) opts.warmup = Math.max(0, parseInt(argv[++i], 10) || 0);
    else if (a === '--viewport' && argv[i + 1]) { opts.viewport = parseInt(argv[++i], 10) || 1440; opts.viewportExplicit = true; }
    else if (a === '--cache-mode' && argv[i + 1]) opts.cacheMode = argv[++i];
    else if (a === '--mobile-throttle') opts.mobileThrottle = true;
    else if (a === '--block-third-party') opts.blockThirdParty = true;
    else if (a === '--leak-cycles' && argv[i + 1]) opts.leakCycles = Math.max(0, parseInt(argv[++i], 10) || 0);
    else if (a === '--action' && argv[i + 1]) opts.actions.push(argv[++i]);
    else if (a === '--max-lcp-regression-pct' && argv[i + 1]) opts.maxLcpRegressionPct = parseFloat(argv[++i]) || 15;
    else if (a === '--max-tbt-regression-ms' && argv[i + 1]) opts.maxTbtRegressionMs = parseFloat(argv[++i]) || 100;
    else if (a === '--output' && argv[i + 1]) opts.output = argv[++i];
  }
  if (opts.mobileThrottle && !opts.viewportExplicit) opts.viewport = 390;
  return opts;
}

function rootDomain(hostname) {
  const h = (hostname || '').toLowerCase();
  if (!h || h === 'localhost' || /^[0-9.]+$/.test(h)) return h;
  const parts = h.split('.');
  if (parts.length <= 2) return h;
  const last2 = parts.slice(-2).join('.');
  if (/^(co|com|org|net|gov|edu)\.(uk|au|nz|jp|br|in|sg|za)$/.test(last2) && parts.length >= 3) {
    return parts.slice(-3).join('.');
  }
  return last2;
}

function isFirstPartyUrl(reqUrl, pageRootDomain) {
  try {
    const h = new URL(reqUrl).hostname;
    return rootDomain(h) === pageRootDomain;
  } catch (_) {
    return true;
  }
}

function classifyCacheState(hdrs) {
  const raw = [
    hdrs['cf-cache-status'],
    hdrs['x-cache'],
    hdrs['x-vercel-cache'],
    hdrs['x-nextjs-cache'],
    hdrs['x-fastly-cache'],
    hdrs['x-cache-hits'],
  ].filter(Boolean).join(' ').toLowerCase();
  const cc = (hdrs['cache-control'] || '').toLowerCase();
  const age = parseInt(hdrs['age'] || '0', 10) || 0;
  if (/\b(hit|stale|revalidated)\b/.test(raw) || (age > 0 && !/\b(miss|bypass|dynamic)\b/.test(raw))) return 'HIT';
  if (/\b(miss|expired)\b/.test(raw)) return 'MISS';
  if (/\b(bypass|dynamic)\b/.test(raw) || /\b(no-store|private)\b/.test(cc)) return 'BYPASS';
  return 'UNKNOWN';
}

function dominantCacheState(samples) {
  const counts = {};
  for (const s of samples) {
    const st = (s.doc_cache && s.doc_cache.state) || 'UNKNOWN';
    counts[st] = (counts[st] || 0) + 1;
  }
  let best = 'UNKNOWN';
  let max = -1;
  for (const [k, v] of Object.entries(counts)) {
    if (v > max) { max = v; best = k; }
  }
  return best;
}

function percentile(arr, p) {
  if (!arr.length) return 0;
  const sorted = arr.slice().sort((a, b) => a - b);
  const idx = Math.min(sorted.length - 1, Math.max(0, Math.ceil((p / 100) * sorted.length) - 1));
  return +sorted[idx].toFixed(2);
}

function stats(arr) {
  if (!arr.length) return { p50: 0, p95: 0, min: 0, max: 0, cv_pct: 0 };
  const mean = arr.reduce((s, v) => s + v, 0) / arr.length;
  const variance = arr.reduce((s, v) => s + Math.pow(v - mean, 2), 0) / arr.length;
  const std = Math.sqrt(variance);
  return {
    p50: percentile(arr, 50),
    p95: percentile(arr, 95),
    min: +Math.min(...arr).toFixed(2),
    max: +Math.max(...arr).toFixed(2),
    cv_pct: mean > 0 ? +((std / mean) * 100).toFixed(1) : 0,
  };
}

async function measureOnce(send, onEvent, url, isCleanLive, opts) {
  const pageRoot = rootDomain(new URL(url).hostname);
  const reqMap = new Map();
  const urlCounts = new Map();
  const uncompressedLarge = [];
  let docCache = { state: 'UNKNOWN', cf_cache_status: '', x_cache: '', age: 0, cache_control: '', server_timing: '' };
  let blockedThirdPartyCount = 0;

  const off = onEvent((msg) => {
    if (msg.method === 'Fetch.requestPaused' && opts.blockThirdParty) {
      const { requestId, request } = msg.params || {};
      const rUrl = (request && request.url) || '';
      if (rUrl.startsWith('http') && !isFirstPartyUrl(rUrl, pageRoot)) {
        blockedThirdPartyCount += 1;
        send('Fetch.failRequest', { requestId, errorReason: 'BlockedByClient' }).catch(() => {});
      } else {
        send('Fetch.continueRequest', { requestId }).catch(() => {});
      }
      return;
    }
    if (msg.method === 'Network.requestWillBeSent') {
      const { requestId, request, type } = msg.params || {};
      if (request && request.url && request.url.startsWith('http')) {
        reqMap.set(requestId, {
          url: request.url,
          type: type || 'Other',
          firstParty: isFirstPartyUrl(request.url, pageRoot),
          encodedBytes: 0,
          encoding: '',
        });
        const norm = request.url.split('#')[0];
        urlCounts.set(norm, (urlCounts.get(norm) || 0) + 1);
      }
    } else if (msg.method === 'Network.responseReceived') {
      const { requestId, response, type } = msg.params || {};
      const rec = reqMap.get(requestId);
      if (rec && response) {
        const hdrs = {};
        for (const [k, v] of Object.entries(response.headers || {})) hdrs[k.toLowerCase()] = String(v);
        rec.encoding = hdrs['content-encoding'] || '';
        rec.status = response.status;
        rec.cacheHeader = hdrs['cf-cache-status'] || hdrs['x-cache'] || hdrs['cache-control'] || '';
        if ((type === 'Document' || rec.type === 'Document') && rec.firstParty && response.status >= 200 && response.status < 400) {
          docCache = {
            state: classifyCacheState(hdrs),
            cf_cache_status: hdrs['cf-cache-status'] || hdrs['x-vercel-cache'] || '',
            x_cache: hdrs['x-cache'] || '',
            age: parseInt(hdrs['age'] || '0', 10) || 0,
            cache_control: hdrs['cache-control'] || '',
            server_timing: (hdrs['server-timing'] || '').slice(0, 200),
          };
        }
      }
    } else if (msg.method === 'Network.loadingFinished') {
      const { requestId, encodedDataLength } = msg.params || {};
      const rec = reqMap.get(requestId);
      if (rec) {
        rec.encodedBytes = encodedDataLength || 0;
        const textLike = ['Script', 'Stylesheet', 'Document', 'XHR', 'Fetch'].includes(rec.type);
        if (textLike && rec.encodedBytes > 100 * 1024 && !/(gzip|br|zstd|deflate)/i.test(rec.encoding)) {
          uncompressedLarge.push({ url: rec.url.slice(0, 120), type: rec.type, kb: +(rec.encodedBytes / 1024).toFixed(1) });
        }
      }
    }
  });

  try {
    // Use clearBrowserCache instead of setCacheDisabled(true) so Chrome acts like a first-time visitor
    // WITHOUT sending Cache-Control: no-cache upstream (which falsely forces CDN Edge MISS/BYPASS!)
    if (opts.cacheMode !== 'repeat-visitor') {
      await send('Network.clearBrowserCache').catch(() => {});
    }
    if (opts.blockThirdParty) {
      await send('Fetch.enable', { patterns: [{ urlPattern: 'http*' }] }).catch(() => {});
    }
    if (isCleanLive) {
      await purgePreviewSession(send, new URL(url).origin);
    }
    await navigateAndWait(send, onEvent, url, { timeoutMs: opts.mobileThrottle ? 20000 : 12000, settleMs: 1000 });

    const evalRes = await send('Runtime.evaluate', {
      expression: `(() => {
        const nav = performance.getEntriesByType('navigation')[0] || {};
        const p = window.__pt_perf || { lcp: 0, fcp: 0, cls: 0, longTasks: [], tbt: 0 };
        const resources = performance.getEntriesByType('resource') || [];
        const renderBlocking = resources
          .filter(r => r.renderBlockingStatus === 'blocking')
          .map(r => ({ name: r.name.slice(0, 120), duration_ms: Math.round(r.duration) }));
        const ttfb = Math.round(Math.max(0, (nav.responseStart || 0) - (nav.requestStart || 0)));
        const lcp = Math.round(p.lcp || 0);
        return {
          ttfb_ms: ttfb,
          dom_interactive_ms: Math.round(nav.domInteractive || 0),
          load_event_ms: Math.round(nav.loadEventEnd || 0),
          fcp_ms: Math.round(p.fcp || 0),
          lcp_ms: lcp,
          client_render_ms: Math.max(0, lcp - ttfb),
          cls: +(p.cls || 0).toFixed(4),
          tbt_ms: Math.round(p.tbt || 0),
          long_task_count: (p.longTasks || []).length,
          dom_nodes: document.getElementsByTagName('*').length,
          render_blocking: renderBlocking.slice(0, 15),
        };
      })()`,
      returnByValue: true,
    });
    const m = (evalRes && evalRes.result && evalRes.result.value) || {};

    let totalBytes = 0;
    let firstPartyBytes = 0;
    let thirdPartyBytes = 0;
    let firstPartyReqs = 0;
    let thirdPartyReqs = 0;
    let jsBytes = 0;
    let cssBytes = 0;
    let imgBytes = 0;
    for (const r of reqMap.values()) {
      const b = r.encodedBytes || 0;
      totalBytes += b;
      if (r.firstParty) { firstPartyBytes += b; firstPartyReqs += 1; }
      else { thirdPartyBytes += b; thirdPartyReqs += 1; }
      if (r.type === 'Script') jsBytes += b;
      else if (r.type === 'Stylesheet') cssBytes += b;
      else if (r.type === 'Image') imgBytes += b;
    }

    const duplicates = [];
    for (const [u, cnt] of urlCounts.entries()) {
      if (cnt >= 2 && isFirstPartyUrl(u, pageRoot)) {
        duplicates.push({ url: u.slice(0, 120), count: cnt });
      }
    }

    return {
      ...m,
      doc_cache: docCache,
      request_count: reqMap.size,
      first_party_reqs: firstPartyReqs,
      third_party_reqs: thirdPartyReqs,
      blocked_third_party_reqs: blockedThirdPartyCount,
      total_kb: +(totalBytes / 1024).toFixed(1),
      first_party_kb: +(firstPartyBytes / 1024).toFixed(1),
      third_party_kb: +(thirdPartyBytes / 1024).toFixed(1),
      js_kb: +(jsBytes / 1024).toFixed(1),
      css_kb: +(cssBytes / 1024).toFixed(1),
      img_kb: +(imgBytes / 1024).toFixed(1),
      duplicate_requests: duplicates.slice(0, 15),
      uncompressed_large_assets: uncompressedLarge.slice(0, 10),
    };
  } finally {
    off();
    if (opts.blockThirdParty) {
      await send('Fetch.disable').catch(() => {});
    }
  }
}

async function runLeakProbe(send, onEvent, url, actions, cycles) {
  await navigateAndWait(send, onEvent, url, { timeoutMs: 12000, settleMs: 700 });
  await dismissObstructions(send);
  await send('Performance.enable');
  await send('HeapProfiler.enable').catch(() => {});

  const samples = [];
  for (let c = 0; c <= cycles; c++) {
    if (c > 0) {
      if (actions.length > 0) {
        await runActions(send, actions);
      } else {
        await navigateAndWait(send, onEvent, url, { timeoutMs: 10000, settleMs: 500 });
      }
    }
    await send('HeapProfiler.collectGarbage').catch(() => {});
    await new Promise((r) => setTimeout(r, 200));
    const pm = await send('Performance.getMetrics');
    const map = {};
    for (const item of pm.metrics || []) map[item.name] = item.value;
    samples.push({
      cycle: c,
      js_heap_mb: +((map.JSHeapUsedSize || 0) / (1024 * 1024)).toFixed(2),
      dom_nodes: Math.round(map.Nodes || 0),
      event_listeners: Math.round(map.JSEventListeners || 0),
    });
  }

  const first = samples[1] || samples[0]; // skip cycle 0 cold baseline
  const last = samples[samples.length - 1];
  const heapDeltaMb = +(last.js_heap_mb - first.js_heap_mb).toFixed(2);
  const listenerDelta = last.event_listeners - first.event_listeners;
  const nodeDelta = last.dom_nodes - first.dom_nodes;

  let monotonicHeap = samples.length >= 4;
  let monotonicListeners = samples.length >= 4;
  for (let i = 2; i < samples.length; i++) {
    if (samples[i].js_heap_mb <= samples[i - 1].js_heap_mb) monotonicHeap = false;
    if (samples[i].event_listeners <= samples[i - 1].event_listeners) monotonicListeners = false;
  }

  const leakSuspected = (monotonicHeap && heapDeltaMb >= 3.0) || (monotonicListeners && listenerDelta >= 15) || (nodeDelta >= 250 && monotonicHeap);
  return {
    cycles,
    samples,
    delta_after_warmup: {
      js_heap_mb: heapDeltaMb,
      dom_nodes: nodeDelta,
      event_listeners: listenerDelta,
    },
    monotonic_heap_growth: monotonicHeap,
    monotonic_listener_growth: monotonicListeners,
    verdict: leakSuspected ? 'FAIL' : 'PASS',
  };
}

function summarizeSamples(url, samples, warmupCount, coldSample, edgeWarmupRetried) {
  const last = samples[samples.length - 1] || {};
  const ttfb = stats(samples.map((s) => s.ttfb_ms || 0));
  const fcp = stats(samples.map((s) => s.fcp_ms || 0));
  const lcp = stats(samples.map((s) => s.lcp_ms || 0));
  const clientRender = stats(samples.map((s) => s.client_render_ms || 0));
  const tbt = stats(samples.map((s) => s.tbt_ms || 0));
  const cls = stats(samples.map((s) => s.cls || 0));
  const totalKb = stats(samples.map((s) => s.total_kb || 0));
  const firstPartyKb = stats(samples.map((s) => s.first_party_kb || 0));
  const thirdPartyKb = stats(samples.map((s) => s.third_party_kb || 0));
  const jsKb = stats(samples.map((s) => s.js_kb || 0));
  const cacheStates = samples.map((s) => (s.doc_cache && s.doc_cache.state) || 'UNKNOWN');

  return {
    url,
    runs: samples.length,
    warmup: warmupCount,
    edge_warmup_retried: edgeWarmupRetried,
    cold_run: coldSample ? {
      ttfb_ms: coldSample.ttfb_ms,
      lcp_ms: coldSample.lcp_ms,
      cache_state: (coldSample.doc_cache && coldSample.doc_cache.state) || 'UNKNOWN',
    } : null,
    cache_state: dominantCacheState(samples),
    cache_states_per_run: cacheStates,
    server_timing: (last.doc_cache && last.doc_cache.server_timing) || '',
    noisy_environment: lcp.cv_pct > 25 || ttfb.cv_pct > 35,
    metrics: {
      ttfb_ms: ttfb,
      fcp_ms: fcp,
      lcp_ms: lcp,
      client_render_ms: clientRender,
      tbt_ms: tbt,
      cls,
      total_kb: totalKb,
      first_party_kb: firstPartyKb,
      third_party_kb: thirdPartyKb,
      js_kb: jsKb,
    },
    last_run_details: {
      request_count: last.request_count || 0,
      first_party_reqs: last.first_party_reqs || 0,
      third_party_reqs: last.third_party_reqs || 0,
      blocked_third_party_reqs: last.blocked_third_party_reqs || 0,
      css_kb: last.css_kb || 0,
      img_kb: last.img_kb || 0,
      dom_nodes: last.dom_nodes || 0,
      doc_cache: last.doc_cache || null,
      render_blocking: last.render_blocking || [],
      duplicate_requests: last.duplicate_requests || [],
      uncompressed_large_assets: last.uncompressed_large_assets || [],
    },
  };
}

async function warmupUrl(send, onEvent, url, warmup, isCleanLive, opts) {
  let coldSample = null;
  let edgeWarmupRetried = false;
  for (let w = 0; w < warmup; w++) {
    const sample = await measureOnce(send, onEvent, url, isCleanLive, opts);
    if (w === 0) {
      coldSample = sample;
      // Right after deploy, CDN edge is often MISS on run #1 -> do 1 extra warmup to let edge turn HIT
      if (sample.doc_cache && sample.doc_cache.state === 'MISS') {
        edgeWarmupRetried = true;
        await measureOnce(send, onEvent, url, isCleanLive, opts);
      }
    }
  }
  return { coldSample, edgeWarmupRetried };
}

async function profileUrl(send, onEvent, url, runs, warmup, isCleanLive, opts) {
  const { coldSample, edgeWarmupRetried } = await warmupUrl(send, onEvent, url, warmup, isCleanLive, opts);
  const samples = [];
  for (let r = 0; r < runs; r++) {
    samples.push(await measureOnce(send, onEvent, url, isCleanLive, opts));
  }
  return summarizeSamples(url, samples, warmup, coldSample, edgeWarmupRetried);
}

async function profileInterleavedPair(send, onEvent, candUrl, baseUrl, runs, warmup, isCleanLiveBase, opts) {
  const cWarm = await warmupUrl(send, onEvent, candUrl, warmup, false, opts);
  const bWarm = await warmupUrl(send, onEvent, baseUrl, warmup, isCleanLiveBase, opts);
  const candSamples = [];
  const baseSamples = [];
  for (let r = 0; r < runs; r++) {
    candSamples.push(await measureOnce(send, onEvent, candUrl, false, opts));
    baseSamples.push(await measureOnce(send, onEvent, baseUrl, isCleanLiveBase, opts));
  }
  return {
    candidate: summarizeSamples(candUrl, candSamples, warmup, cWarm.coldSample, cWarm.edgeWarmupRetried),
    baseline: summarizeSamples(baseUrl, baseSamples, warmup, bWarm.coldSample, bWarm.edgeWarmupRetried),
  };
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (!opts.url) {
    console.error('Usage: audit_web_vitals.js <URL> [--baseline-url URL | --compare-live] [--runs 3] [--warmup 1] [--leak-cycles 5] [--action ...]');
    process.exit(1);
  }
  const h = opts.viewport <= 430 ? 844 : 900;
  const dpr = opts.viewport <= 430 ? 2 : 1;
  const session = await openCdpSession({ repoDir: opts.repo, cdp: opts.cdp, width: opts.viewport, height: h });
  const { send, onEvent, setViewport } = session;

  try {
    await send('Network.enable');
    await send('Page.enable');
    await send('Runtime.enable');
    await send('Page.addScriptToEvaluateOnNewDocument', { source: PERF_OBSERVER_INIT });
    await setViewport(opts.viewport, h, dpr, opts.viewport <= 768);
    if (opts.mobileThrottle) {
      await send('Emulation.setCPUThrottlingRate', { rate: 4 }).catch(() => {});
      await send('Network.emulateNetworkConditions', {
        offline: false,
        latency: 150,
        downloadThroughput: (1.6 * 1024 * 1024) / 8,
        uploadThroughput: (750 * 1024) / 8,
      }).catch(() => {});
    }

    const baseUrl = opts.baselineUrl || (opts.compareLive ? buildLiveUrl(opts.url) : null);
    let candidate = null;
    let baseline = null;
    let delta = null;

    if (baseUrl && baseUrl !== opts.url) {
      // Interleaved A->B->A->B eliminates time/thermal/network drift between baseline & candidate
      const pair = await profileInterleavedPair(send, onEvent, opts.url, baseUrl, opts.runs, opts.warmup, opts.compareLive, opts);
      candidate = pair.candidate;
      baseline = pair.baseline;
      const cLcp = candidate.metrics.lcp_ms.p50;
      const bLcp = baseline.metrics.lcp_ms.p50;
      const lcpPct = bLcp > 0 ? +(((cLcp - bLcp) / bLcp) * 100).toFixed(1) : 0;
      const cClient = candidate.metrics.client_render_ms.p50;
      const bClient = baseline.metrics.client_render_ms.p50;
      const clientRenderPct = bClient > 0 ? +(((cClient - bClient) / bClient) * 100).toFixed(1) : 0;
      const cacheStateMismatch = baseline.cache_state === 'HIT' && ['MISS', 'BYPASS'].includes(candidate.cache_state);
      delta = {
        interleaved: true,
        cache_state_mismatch: cacheStateMismatch,
        candidate_cache_state: candidate.cache_state,
        baseline_cache_state: baseline.cache_state,
        ttfb_ms_diff: +(candidate.metrics.ttfb_ms.p50 - baseline.metrics.ttfb_ms.p50).toFixed(1),
        lcp_ms_diff: +(cLcp - bLcp).toFixed(1),
        lcp_pct: lcpPct,
        client_render_ms_diff: +(cClient - bClient).toFixed(1),
        client_render_pct: clientRenderPct,
        tbt_ms_diff: +(candidate.metrics.tbt_ms.p50 - baseline.metrics.tbt_ms.p50).toFixed(1),
        cls_diff: +(candidate.metrics.cls.p50 - baseline.metrics.cls.p50).toFixed(4),
        first_party_kb_diff: +(candidate.metrics.first_party_kb.p50 - baseline.metrics.first_party_kb.p50).toFixed(1),
        js_kb_diff: +(candidate.metrics.js_kb.p50 - baseline.metrics.js_kb.p50).toFixed(1),
        total_kb_diff: +(candidate.metrics.total_kb.p50 - baseline.metrics.total_kb.p50).toFixed(1),
      };
    } else {
      candidate = await profileUrl(send, onEvent, opts.url, opts.runs, opts.warmup, false, opts);
    }

    let leakReport = null;
    if (opts.leakCycles > 0) {
      leakReport = await runLeakProbe(send, onEvent, opts.url, opts.actions, opts.leakCycles);
    }

    const failures = [];
    const warnings = [];
    if (candidate.metrics.lcp_ms.p50 > 4000) warnings.push(`High LCP p50: ${candidate.metrics.lcp_ms.p50}ms (>4000ms)`);
    if (candidate.metrics.cls.p50 > 0.25) failures.push(`Poor CLS p50: ${candidate.metrics.cls.p50} (>0.25)`);
    if (candidate.metrics.tbt_ms.p50 > 600) warnings.push(`High TBT p50: ${candidate.metrics.tbt_ms.p50}ms (>600ms)`);
    if (candidate.edge_warmup_retried) {
      warnings.push(`Cold CDN edge detected on warmup #1 (${candidate.cold_run.ttfb_ms}ms MISS) -> auto-ran extra warmup (steady-state=${candidate.cache_state}, TTFB p50=${candidate.metrics.ttfb_ms.p50}ms)`);
    }
    if (candidate.last_run_details.duplicate_requests.length > 0) {
      warnings.push(`Duplicate first-party requests detected (${candidate.last_run_details.duplicate_requests.length} URL(s))`);
    }
    if (candidate.last_run_details.uncompressed_large_assets.length > 0) {
      warnings.push(`Large uncompressed assets (>100KB without gzip/br): ${candidate.last_run_details.uncompressed_large_assets.length}`);
    }
    if (candidate.noisy_environment) {
      warnings.push(`High variance across runs (LCP CV=${candidate.metrics.lcp_ms.cv_pct}%, TTFB CV=${candidate.metrics.ttfb_ms.cv_pct}%) — consider increasing --runs`);
    }
    if (delta) {
      if (delta.cache_state_mismatch) {
        warnings.push(`CACHE_STATE_MISMATCH: candidate=${delta.candidate_cache_state} vs baseline=${delta.baseline_cache_state} (raw TTFB ${delta.ttfb_ms_diff >= 0 ? '+' : ''}${delta.ttfb_ms_diff}ms is CDN-biased; evaluating Client Render LCP-TTFB instead)`);
        if (delta.client_render_pct > opts.maxLcpRegressionPct && delta.client_render_ms_diff > 150) {
          failures.push(`Client Render (LCP-TTFB) regression under cache mismatch: +${delta.client_render_pct}% (+${delta.client_render_ms_diff}ms, budget <=${opts.maxLcpRegressionPct}%)`);
        }
      } else if (delta.lcp_pct > opts.maxLcpRegressionPct && delta.lcp_ms_diff > 150) {
        failures.push(`LCP regression: +${delta.lcp_pct}% (+${delta.lcp_ms_diff}ms vs baseline, budget <=${opts.maxLcpRegressionPct}%)`);
      }
      if (delta.tbt_ms_diff > opts.maxTbtRegressionMs) {
        failures.push(`TBT regression: +${delta.tbt_ms_diff}ms vs baseline (budget <=${opts.maxTbtRegressionMs}ms)`);
      }
    }
    if (leakReport && leakReport.verdict === 'FAIL') {
      failures.push(`Memory/Listener leak suspected over ${opts.leakCycles} cycles: heap +${leakReport.delta_after_warmup.js_heap_mb}MB, listeners +${leakReport.delta_after_warmup.event_listeners}`);
    }

    const verdict = failures.length > 0 ? 'FAIL' : (warnings.length > 0 ? 'PASS_WITH_WARNINGS' : 'PASS');
    const report = {
      timestamp: new Date().toISOString(),
      viewport: { width: opts.viewport, height: h, dpr },
      mode: { cache_mode: opts.cacheMode, mobile_throttle: opts.mobileThrottle, block_third_party: opts.blockThirdParty },
      verdict,
      failures,
      warnings,
      candidate,
      baseline,
      delta,
      leak_probe: leakReport,
    };

    if (opts.output) {
      fs.mkdirSync(path.dirname(opts.output), { recursive: true });
      fs.writeFileSync(opts.output, JSON.stringify(report, null, 2), 'utf8');
    }

    const cm = candidate.metrics;
    const modeTag = `${opts.viewport}px, cache=${opts.cacheMode}${opts.mobileThrottle ? ', 4xCPU+4G' : ''}${opts.blockThirdParty ? ', 1st-party-only' : ''}`;
    console.log(`=== WEB VITALS & WATERFALL AUDIT [${verdict}] (runs=${opts.runs}, warmup=${opts.warmup}, ${modeTag}) ===`);
    console.log(`  Edge Cache: ${candidate.cache_state} [${candidate.cache_states_per_run.join(',')}]${candidate.cold_run ? ` | Cold#1 TTFB=${candidate.cold_run.ttfb_ms}ms (${candidate.cold_run.cache_state})` : ''}${candidate.server_timing ? ` | Server-Timing: ${candidate.server_timing}` : ''}`);
    console.log(`  TTFB p50=${cm.ttfb_ms.p50}ms | FCP p50=${cm.fcp_ms.p50}ms | LCP p50=${cm.lcp_ms.p50}ms (CV=${cm.lcp_ms.cv_pct}%) | ClientRender(LCP-TTFB)=${cm.client_render_ms.p50}ms | TBT=${cm.tbt_ms.p50}ms | CLS=${cm.cls.p50}`);
    console.log(`  Network: reqs=${candidate.last_run_details.request_count} (1P=${candidate.last_run_details.first_party_reqs}/${cm.first_party_kb.p50}KB, 3P=${candidate.last_run_details.third_party_reqs}/${cm.third_party_kb.p50}KB) | JS=${cm.js_kb.p50}KB CSS=${candidate.last_run_details.css_kb}KB Img=${candidate.last_run_details.img_kb}KB | DOM=${candidate.last_run_details.dom_nodes} | dup=${candidate.last_run_details.duplicate_requests.length}`);
    if (delta) {
      console.log(`  Delta vs Baseline (interleaved A/B): LCP ${delta.lcp_ms_diff >= 0 ? '+' : ''}${delta.lcp_ms_diff}ms (${delta.lcp_pct >= 0 ? '+' : ''}${delta.lcp_pct}%) | ClientRender ${delta.client_render_ms_diff >= 0 ? '+' : ''}${delta.client_render_ms_diff}ms | TBT ${delta.tbt_ms_diff >= 0 ? '+' : ''}${delta.tbt_ms_diff}ms | 1P ${delta.first_party_kb_diff >= 0 ? '+' : ''}${delta.first_party_kb_diff}KB`);
    }
    if (leakReport) {
      console.log(`  Leak Probe (${leakReport.cycles} cycles) [${leakReport.verdict}]: heap ${leakReport.delta_after_warmup.js_heap_mb >= 0 ? '+' : ''}${leakReport.delta_after_warmup.js_heap_mb}MB | nodes ${leakReport.delta_after_warmup.dom_nodes >= 0 ? '+' : ''}${leakReport.delta_after_warmup.dom_nodes} | listeners ${leakReport.delta_after_warmup.event_listeners >= 0 ? '+' : ''}${leakReport.delta_after_warmup.event_listeners}`);
    }
    for (const f of failures) console.log(`  [FAIL] ${f}`);
    for (const w of warnings) console.log(`  [WARN] ${w}`);
    if (failures.length > 0) process.exitCode = 1;
  } finally {
    if (opts.mobileThrottle) {
      try { await send('Emulation.setCPUThrottlingRate', { rate: 1 }); } catch (_) {}
      try { await send('Network.emulateNetworkConditions', { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 }); } catch (_) {}
    }
    if (session.isPersistent) {
      try { await send('Emulation.clearDeviceMetricsOverride'); } catch (_) {}
    }
    await session.cleanup();
  }
}

main().catch((err) => {
  console.error('Fatal error:', err.message || err);
  process.exit(1);
});
