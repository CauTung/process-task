#!/usr/bin/env node
// ==============================================================================
// check_ui_bundle.js - Dual-Fresh & UX-Aware CDP Verification Engine
// Part of process-task skill (Antigravity Customization)
// Default mode: Dual-Fresh (2 independent loads: Fresh Mobile 375px + Fresh
// Desktop 1440px, ~9-10s) to catch viewport-dependent JS init, carousel, srcset,
// and dynamic UX bugs without cross-device resize artifacts.
// Supports --single-load / --viewport for fast 1-load CSS checks (~5s).
// ==============================================================================

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { pathToFileURL } = require('url');
const {
  openCdpSession,
  dismissObstructions,
  classifyErrorSource,
  extractStackUrl,
  extractExceptionUrl,
  navigateAndWait,
  runActions,
  buildLiveUrl,
  clearPreviewCookiesOnly,
  loadRepoBrowserCore,
} = require('./_cdp_helper');

const CLS_OBSERVER_SCRIPT = `
  (() => {
    window.__pt_cls = 0;
    try {
      if (typeof PerformanceObserver !== 'undefined') {
        new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) {
            if (!entry.hadRecentInput) {
              window.__pt_cls += entry.value || 0;
            }
          }
        }).observe({ type: 'layout-shift', buffered: true });
      }
    } catch (_) {}
  })();
`;

function parseArgs(argv) {
  const opts = {
    url: null,
    urls: [],
    urlsFile: null,
    repo: '.',
    cdp: null,
    mode: null,
    themeId: null,
    skipProbe: false,
    probeTargets: { assets: [], template_markers: [], modified_files: [] },
    remoteReceipt: null,
    probeRetries: 3,
    probeBackoffMs: 5000,
    shotsDir: null,
    round: 'r1',
    ac: 'ui',
    acExplicit: false,
    presets: 'standard',
    auditOut: null,
    selector: null,
    strictA11y: false,
    strictConsole: false,
    singleLoad: false,
    viewport: null,
    actions: [],
    mobileActions: [],
    desktopActions: [],
    flow: null,
    actionViewport: null,
    assertNoReload: false,
    assertScrollPreserved: false,
    expectText: [],
    expectAbsent: [],
    expectVisible: [],
    compareLive: false,
    noAutoLiveDiff: false,
    liveUrl: null,
    expectEvent: [],
    order: null,
    nowrap: null,
    count: 0,
    singleLine: null,
    visibleInViewport: null,
    dualContext: false,
    tmpProfile: false,
    persistentProfile: false,
    snapshot: false,
    annotate: false,
    breakpoints: [],
    oracleUrl: null,
    oracleSelectors: null,
  };

  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (!a.startsWith('--') && !opts.url) {
      opts.url = a;
    } else if (a === '--url' && argv[i + 1]) opts.urls.push(argv[++i]);
    else if (a === '--urls-file' && argv[i + 1]) opts.urlsFile = argv[++i];
    else if (a === '--repo' && argv[i + 1]) opts.repo = argv[++i];
    else if (a === '--cdp' && argv[i + 1]) opts.cdp = argv[++i];
    else if (a === '--mode' && argv[i + 1]) opts.mode = argv[++i].toLowerCase();
    else if (a === '--theme-id' && argv[i + 1]) opts.themeId = argv[++i];
    else if (a === '--skip-probe') opts.skipProbe = true;
    else if (a === '--probe-targets' && argv[i + 1]) {
      try {
        const raw = argv[++i];
        opts.probeTargets = fs.existsSync(raw) ? JSON.parse(fs.readFileSync(raw, 'utf8')) : JSON.parse(raw);
      } catch (_) {}
    } else if (a === '--remote-receipt' && argv[i + 1]) opts.remoteReceipt = argv[++i];
    else if (a === '--probe-retries' && argv[i + 1]) opts.probeRetries = Math.max(1, parseInt(argv[++i], 10) || 3);
    else if (a === '--probe-backoff' && argv[i + 1]) opts.probeBackoffMs = Math.max(1000, parseInt(argv[++i], 10) || 5000);
    else if (a === '--shots-dir' && argv[i + 1]) opts.shotsDir = argv[++i];
    else if (a === '--round' && argv[i + 1]) opts.round = argv[++i];
    else if (a === '--ac' && argv[i + 1]) {
      opts.ac = argv[++i];
      opts.acExplicit = true;
    } else if (a === '--label' && argv[i + 1]) {
      const lbl = argv[++i];
      if (!opts.acExplicit) opts.ac = lbl;
    } else if (a === '--presets' && argv[i + 1]) opts.presets = argv[++i];
    else if (a === '--audit-out' && argv[i + 1]) opts.auditOut = argv[++i];
    else if ((a === '--selector' || a === '--scope') && argv[i + 1]) opts.selector = argv[++i];
    else if (a === '--strict-a11y') opts.strictA11y = true;
    else if (a === '--strict-console') opts.strictConsole = true;
    else if (a === '--single-load') opts.singleLoad = true;
    else if (a === '--viewport' && argv[i + 1]) opts.viewport = parseInt(argv[++i], 10) || null;
    else if (a === '--breakpoints' && argv[i + 1]) opts.breakpoints = argv[++i].split(',').map((x) => parseInt(x.trim(), 10)).filter((n) => n > 0);
    else if (a === '--oracle-url' && argv[i + 1]) opts.oracleUrl = argv[++i];
    else if (a === '--oracle-selectors' && argv[i + 1]) opts.oracleSelectors = argv[++i];
    else if (a === '--action' && argv[i + 1]) opts.actions.push(argv[++i]);
    else if (a === '--mobile-action' && argv[i + 1]) opts.mobileActions.push(argv[++i]);
    else if (a === '--desktop-action' && argv[i + 1]) opts.desktopActions.push(argv[++i]);
    else if (a === '--flow' && argv[i + 1]) opts.flow = argv[++i];
    else if (a === '--action-viewport' && argv[i + 1]) opts.actionViewport = parseInt(argv[++i], 10) || null;
    else if (a === '--assert-no-reload') opts.assertNoReload = true;
    else if (a === '--assert-scroll-preserved') opts.assertScrollPreserved = true;
    else if (a === '--expect-text' && argv[i + 1]) opts.expectText.push(argv[++i]);
    else if ((a === '--expect-absent' || a === '--expect-hidden') && argv[i + 1]) opts.expectAbsent.push(argv[++i]);
    else if (a === '--expect-visible' && argv[i + 1]) opts.expectVisible.push(argv[++i]);
    else if (a === '--compare-live') opts.compareLive = true;
    else if (a === '--no-auto-live-diff') opts.noAutoLiveDiff = true;
    else if (a === '--live-url' && argv[i + 1]) opts.liveUrl = argv[++i];
    else if (a === '--expect-event' && argv[i + 1]) opts.expectEvent.push(argv[++i]);
    else if (a === '--order' && argv[i + 1]) opts.order = argv[++i];
    else if (a === '--nowrap' && argv[i + 1]) opts.nowrap = argv[++i];
    else if (a === '--count' && argv[i + 1]) opts.count = parseInt(argv[++i], 10) || 0;
    else if (a === '--single-line' && argv[i + 1]) opts.singleLine = argv[++i];
    else if (a === '--visible-in-viewport' && argv[i + 1]) opts.visibleInViewport = argv[++i];
    else if (a === '--dual-context') opts.dualContext = true;
    else if (a === '--tmp-profile') opts.tmpProfile = true;
    else if (a === '--persistent-profile') opts.persistentProfile = true;
    else if (a === '--snapshot') opts.snapshot = true;
    else if (a === '--annotate') opts.annotate = true;
  }

  return opts;
}

function collectTargetUrls(opts) {
  const seen = new Set();
  const out = [];
  const push = (u) => {
    const clean = String(u || '').trim();
    if (!clean || clean.startsWith('#') || seen.has(clean)) return;
    seen.add(clean);
    out.push(clean);
  };
  if (opts.url) push(opts.url);
  for (const u of opts.urls) push(u);
  if (opts.urlsFile) {
    const resolved = path.resolve(opts.urlsFile);
    if (!fs.existsSync(resolved)) {
      throw new Error(`--urls-file not found: ${resolved}`);
    }
    const rawLines = fs.readFileSync(resolved, 'utf8').split(/\r?\n/);
    for (const line of rawLines) push(line);
  }
  return out;
}

function loadViewports(presetGroup) {
  const fallback = [
    { name: 'mobile_compact', width: 375, height: 667, dpr: 2 },
    { name: 'mobile_large', width: 430, height: 932, dpr: 2 },
    { name: 'tablet_portrait', width: 768, height: 1024, dpr: 1 },
    { name: 'desktop_fhd', width: 1440, height: 900, dpr: 1 },
  ];
  const presetsPath = path.resolve(__dirname, '../../presets/responsive_viewports.json');
  if (!fs.existsSync(presetsPath)) return fallback;
  try {
    const data = JSON.parse(fs.readFileSync(presetsPath, 'utf8'));
    const group = (data.groups && (data.groups[presetGroup] || data.groups.standard)) || [];
    const list = [];
    for (const k of group) {
      const vp = data.viewports && data.viewports[k];
      if (vp) {
        list.push({
          name: k,
          width: vp.width || 375,
          height: vp.height || 667,
          dpr: vp.deviceScaleFactor || (vp.width <= 430 ? 2 : 1),
        });
      }
    }
    return list.length > 0 ? list : fallback;
  } catch (_) {
    return fallback;
  }
}

function loadThresholds() {
  const defaults = {
    image_aspect_ratio_distortion_tolerance: 0.15,
    minimum_touch_target_size_px: 44,
    maximum_horizontal_overflow_px: 0,
    maximum_cls_threshold: 0.25,
  };
  const cfgPath = path.resolve(__dirname, '../../config/default_thresholds.json');
  if (!fs.existsSync(cfgPath)) return defaults;
  try {
    const loaded = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
    return Object.assign(defaults, loaded.thresholds || {});
  } catch (_) {
    return defaults;
  }
}

async function evaluateDomAudit(send, opts, thresholds) {
  const evalScript = `
    (() => {
      const distortionTolerance = ${thresholds.image_aspect_ratio_distortion_tolerance};
      const minTouchPx = ${thresholds.minimum_touch_target_size_px};
      const targetSel = ${JSON.stringify(opts.selector)};
      const clsScore = typeof window.__pt_cls === 'number' ? +window.__pt_cls.toFixed(4) : 0;

      let scopeRoot = document.body;
      if (targetSel) {
        scopeRoot = document.querySelector(targetSel);
        if (!scopeRoot) {
          return {
            error: "Scope selector not found on page: " + targetSel,
            scope_selector: targetSel,
            cls: clsScore,
            viewport: { width: window.innerWidth, height: window.innerHeight, dpr: window.devicePixelRatio || 1 },
            horizontal_overflow: { detected: false, scroll_width: 0, client_width: 0, offending_elements: [] },
            broken_images: [],
            broken_videos: [],
            distorted_images: [],
            touch_target_violations: []
          };
        }
      }

      const scrollWidth = targetSel
        ? scopeRoot.scrollWidth
        : Math.max(document.documentElement.scrollWidth, document.body ? document.body.scrollWidth : 0);
      const clientWidth = targetSel ? scopeRoot.clientWidth : document.documentElement.clientWidth;
      const hasHorizontalOverflow = scrollWidth > clientWidth + 2;
      const overflowingElements = [];
      if (hasHorizontalOverflow) {
        const rootRect = targetSel ? scopeRoot.getBoundingClientRect() : { right: clientWidth };
        scopeRoot.querySelectorAll('*').forEach(el => {
          const rect = el.getBoundingClientRect();
          if (rect.right > rootRect.right + 2) {
            const tag = el.tagName.toLowerCase();
            const cls = el.className ? '.' + String(el.className).trim().split(/\\s+/).slice(0, 2).join('.') : '';
            overflowingElements.push(tag + cls + ' (right: ' + Math.round(rect.right) + 'px)');
          }
        });
      }

      const allImages = Array.from(scopeRoot.querySelectorAll('img'));
      const trackingPixelRe = /(?:bat\\.bing\\.net|facebook\\.com\\/tr|doubleclick\\.net|googleadservices\\.com|ct\\.pinterest\\.com|analytics\\.tiktok\\.com|px\\.ads\\.linkedin\\.com)/i;
      const brokenImages = allImages
        .filter(img => {
          if (!img.src || img.src.startsWith('data:') || !img.complete || img.naturalWidth !== 0) return false;
          if (trackingPixelRe.test(img.src)) return false;
          const st = window.getComputedStyle(img);
          const r = img.getBoundingClientRect();
          // Ignore 1x1 or hidden invisible tracking beacons
          if (st.display === 'none' || st.visibility === 'hidden' || (r.width <= 1 && r.height <= 1 && (img.width <= 1 || img.height <= 1))) return false;
          return true;
        })
        .map(img => ({
          selector: 'img' + (img.className ? '.' + String(img.className).trim().split(/\\s+/).slice(0, 2).join('.') : ''),
          src: img.src.substring(0, 120)
        }));

      const brokenVideos = Array.from(scopeRoot.querySelectorAll('video'))
        .filter(v => {
          const r = v.getBoundingClientRect();
          if (r.width === 0 && r.height === 0) return false;
          const hasSource = Boolean(v.currentSrc || v.src || v.querySelector('source[src]'));
          return Boolean(v.error) || (hasSource && v.networkState === 3);
        })
        .map(v => ({
          selector: 'video' + (v.className ? '.' + String(v.className).trim().split(/\\s+/).slice(0, 2).join('.') : ''),
          src: (v.currentSrc || v.src || (v.querySelector('source[src]') && v.querySelector('source[src]').src) || '').substring(0, 120),
          error_code: v.error ? v.error.code : null,
          network_state: v.networkState
        }));

      const distortedImages = allImages
        .filter(img => {
          if (!img.naturalWidth || !img.naturalHeight || img.clientWidth < 40 || img.clientHeight < 40) return false;
          const style = window.getComputedStyle(img);
          if (style.objectFit === 'cover' || style.objectFit === 'contain') return false;
          const nat = img.naturalWidth / img.naturalHeight;
          const ren = img.clientWidth / img.clientHeight;
          return Math.abs(nat - ren) / nat > distortionTolerance;
        })
        .map(img => {
          const nat = +(img.naturalWidth / img.naturalHeight).toFixed(3);
          const ren = +(img.clientWidth / img.clientHeight).toFixed(3);
          return {
            selector: 'img' + (img.className ? '.' + String(img.className).trim().split(/\\s+/).slice(0, 2).join('.') : ''),
            natural_ratio: nat,
            rendered_ratio: ren,
            distortion_percent: +((Math.abs(nat - ren) / nat) * 100).toFixed(1)
          };
        });

      const isInlineProseLink = (el) => {
        if (el.tagName !== 'A') return false;
        const style = window.getComputedStyle(el);
        if (style.display !== 'inline') return false;
        const parent = el.closest('p, li, span, td, dd, blockquote, figcaption');
        if (!parent) return false;
        const parentText = (parent.innerText || '').trim();
        const linkText = (el.innerText || '').trim();
        return parent.tagName === 'P' || parentText.length > linkText.length + 2;
      };

      const touchViolations = [];
      if (window.innerWidth <= 768) {
        scopeRoot.querySelectorAll('button, a, input[type="button"], input[type="submit"]').forEach(el => {
          if (isInlineProseLink(el)) return;
          const rect = el.getBoundingClientRect();
          if (rect.width > 0 && rect.height > 0 && rect.top >= 0) {
            if (rect.width < minTouchPx || rect.height < minTouchPx) {
              const tag = el.tagName.toLowerCase();
              const cls = el.className ? '.' + String(el.className).trim().split(/\\s+/).slice(0, 2).join('.') : '';
              touchViolations.push({
                selector: tag + cls,
                width: Math.round(rect.width),
                height: Math.round(rect.height),
                text: (el.innerText || el.value || '').trim().substring(0, 30)
              });
            }
          }
        });
      }

      return {
        scope_selector: targetSel || "document.body (Full Page)",
        cls: clsScore,
        viewport: { width: window.innerWidth, height: window.innerHeight, dpr: window.devicePixelRatio || 1 },
        horizontal_overflow: {
          detected: hasHorizontalOverflow,
          scroll_width: scrollWidth,
          client_width: clientWidth,
          offending_elements: overflowingElements.slice(0, 5)
        },
        broken_images: brokenImages,
        broken_videos: brokenVideos,
        distorted_images: distortedImages,
        touch_target_violations: touchViolations.slice(0, 8)
      };
    })()
  `;
  const res = await send('Runtime.evaluate', { expression: evalScript, returnByValue: true });
  return res.result.value;
}

async function evaluateGeometry(send, opts) {
  const evalScript = `
    (() => {
      const results = {
        viewport: { width: window.innerWidth, height: window.innerHeight },
        checks: []
      };

      const orderSpec = ${JSON.stringify(opts.order)};
      if (orderSpec && orderSpec.includes(' above ')) {
        const [selA, selB] = orderSpec.split(' above ').map(s => s.trim());
        const elA = document.querySelector(selA);
        const elB = document.querySelector(selB);
        if (!elA || !elB) {
          results.checks.push({
            type: "SPATIAL_ORDER",
            verdict: "FAIL",
            reason: (!elA ? "Element A not found: " + selA : "") + (!elB ? " Element B not found: " + selB : ""),
            metrics: null
          });
        } else {
          const rA = elA.getBoundingClientRect();
          const rB = elB.getBoundingClientRect();
          const isAbove = rA.bottom <= rB.top + 5;
          results.checks.push({
            type: "SPATIAL_ORDER",
            verdict: isAbove ? "PASS" : "FAIL",
            reason: isAbove ? "Element A strictly above Element B" : "Element A (bottom: " + Math.round(rA.bottom) + "px) overlaps or is below Element B (top: " + Math.round(rB.top) + "px)",
            metrics: {
              elementA: { selector: selA, top: Math.round(rA.top), bottom: Math.round(rA.bottom) },
              elementB: { selector: selB, top: Math.round(rB.top), bottom: Math.round(rB.bottom) },
              vertical_gap_px: Math.round(rB.top - rA.bottom)
            }
          });
        }
      }

      const nowrapSel = ${JSON.stringify(opts.nowrap)};
      const expectedCount = ${opts.count || 0};
      if (nowrapSel) {
        const items = Array.from(document.querySelectorAll(nowrapSel)).filter(el => el.offsetParent !== null);
        if (items.length === 0) {
          results.checks.push({
            type: "ROW_PACKING_NOWRAP",
            verdict: "FAIL",
            reason: "No visible elements matched selector: " + nowrapSel,
            metrics: { matched_count: 0 }
          });
        } else {
          const checkCount = expectedCount > 0 ? Math.min(expectedCount, items.length) : items.length;
          const rects = items.slice(0, checkCount).map(el => {
            const r = el.getBoundingClientRect();
            return { top: Math.round(r.top), bottom: Math.round(r.bottom), left: Math.round(r.left), right: Math.round(r.right) };
          });
          const firstTop = rects[0].top;
          const wrapped = rects.filter(r => Math.abs(r.top - firstTop) > 3);
          const ok = wrapped.length === 0 && (expectedCount === 0 || items.length >= expectedCount);
          results.checks.push({
            type: "ROW_PACKING_NOWRAP",
            verdict: ok ? "PASS" : "FAIL",
            reason: ok
              ? "All " + checkCount + " items cleanly packed on row 1 without wrapping"
              : "Premature row wrapping detected! " + (wrapped.length > 0 ? wrapped.length + " item(s) dropped to next row." : "Fewer items than expected " + expectedCount),
            metrics: { tested_count: checkCount, wrapped_count: wrapped.length, row_top_px: firstTop }
          });
        }
      }

      const singleLineSel = ${JSON.stringify(opts.singleLine)};
      if (singleLineSel) {
        const el = document.querySelector(singleLineSel);
        if (!el) {
          results.checks.push({ type: "SINGLE_LINE_INTEGRITY", verdict: "FAIL", reason: "Element not found: " + singleLineSel, metrics: null });
        } else {
          const ok = el.scrollHeight <= el.clientHeight + 2;
          results.checks.push({
            type: "SINGLE_LINE_INTEGRITY",
            verdict: ok ? "PASS" : "FAIL",
            reason: ok ? "Text renders in exactly 1 line without breaking" : "Text broken into multiple lines (" + el.scrollHeight + "px > " + el.clientHeight + "px)",
            metrics: { scrollHeight: el.scrollHeight, clientHeight: el.clientHeight }
          });
        }
      }

      const inBoundsSel = ${JSON.stringify(opts.visibleInViewport)};
      if (inBoundsSel) {
        const el = document.querySelector(inBoundsSel);
        if (!el) {
          results.checks.push({ type: "VIEWPORT_IN_BOUNDS", verdict: "FAIL", reason: "Element not found: " + inBoundsSel, metrics: null });
        } else {
          const r = el.getBoundingClientRect();
          const ok = r.top >= 0 && r.left >= 0 && r.right <= window.innerWidth + 2 && r.top < 1200;
          results.checks.push({
            type: "VIEWPORT_IN_BOUNDS",
            verdict: ok ? "PASS" : "FAIL",
            reason: ok ? "Element is within immediate viewport bounds" : "Element outside viewport bounds (top: " + Math.round(r.top) + "px, right: " + Math.round(r.right) + "px)",
            metrics: { top: Math.round(r.top), left: Math.round(r.left), width: Math.round(r.width), height: Math.round(r.height) }
          });
        }
      }

      return results;
    })()
  `;
  const res = await send('Runtime.evaluate', { expression: evalScript, returnByValue: true });
  return res.result.value;
}

async function runUxAssertions(send, opts, navToken, dlStartIdx, hasInteractions, scrollBaselineY) {
  const assertions = [];

  if (opts.assertNoReload && navToken) {
    const tokRes = await send('Runtime.evaluate', {
      expression: 'window.__pt_nav_token || null',
      returnByValue: true,
    });
    const currentTok = tokRes.result.value;
    const survived = currentTok === navToken;
    assertions.push({
      type: 'NO_HARD_RELOAD',
      verdict: survived ? 'PASS' : 'FAIL',
      reason: survived
        ? 'Page remained in-place (zero hard reload during interactions)'
        : 'Unintended full-page reload detected during interactions!',
    });
  }

  if (opts.assertScrollPreserved) {
    const syRes = await send('Runtime.evaluate', {
      expression: 'Math.round(window.scrollY || window.pageYOffset || 0)',
      returnByValue: true,
    });
    const currentY = Number(syRes.result.value) || 0;
    const baseline = typeof scrollBaselineY === 'number' ? scrollBaselineY : currentY;
    const delta = Math.abs(currentY - baseline);
    const preserved = delta <= 20;
    assertions.push({
      type: 'SCROLL_PRESERVED',
      baseline_y: baseline,
      observed_y: currentY,
      delta_px: delta,
      verdict: preserved ? 'PASS' : 'FAIL',
      reason: preserved
        ? `Scroll position preserved at y=${currentY}px (baseline=${baseline}px, delta=${delta}px)`
        : `Scroll jump detected: expected y~=${baseline}px (+/-20px), observed y=${currentY}px`,
    });
  }

  for (const spec of opts.expectText || []) {
    const eqIdx = spec.indexOf('=');
    if (eqIdx === -1) {
      assertions.push({
        type: 'EXPECT_TEXT',
        verdict: 'FAIL',
        reason: `Invalid --expect-text format '${spec}'. Expected <selector>=<substring>`,
      });
      continue;
    }
    const sel = spec.slice(0, eqIdx).trim();
    const expected = spec.slice(eqIdx + 1).trim();
    const textRes = await send('Runtime.evaluate', {
      expression: `(() => {
        const els = Array.from(document.querySelectorAll(${JSON.stringify(sel)}));
        if (els.length === 0) return { found: false, text: '' };
        const visible = els.filter(e => e.offsetParent !== null);
        const pool = visible.length > 0 ? visible : els;
        const combined = pool.map(e => (e.innerText || e.textContent || '').trim()).join(' | ');
        return { found: true, text: combined };
      })()`,
      returnByValue: true,
    });
    const info = textRes.result.value;
    if (!info || !info.found) {
      assertions.push({
        type: 'EXPECT_TEXT',
        selector: sel,
        expected,
        verdict: 'FAIL',
        reason: `Selector not found: ${sel}`,
      });
    } else {
      const matched = info.text.toLowerCase().includes(expected.toLowerCase());
      assertions.push({
        type: 'EXPECT_TEXT',
        selector: sel,
        expected,
        observed: info.text.substring(0, 120),
        verdict: matched ? 'PASS' : 'FAIL',
        reason: matched
          ? `Found '${expected}' inside '${sel}'`
          : `Expected '${expected}' in '${sel}', observed: '${info.text.substring(0, 80)}'`,
      });
    }
  }

  // Assert element is visible (--expect-visible)
  for (const sel of opts.expectVisible || []) {
    const visRes = await send('Runtime.evaluate', {
      expression: `(() => {
        const els = Array.from(document.querySelectorAll(${JSON.stringify(sel)}));
        const visible = els.filter(el => {
          const st = window.getComputedStyle(el);
          const r = el.getBoundingClientRect();
          return st.display !== 'none' && st.visibility !== 'hidden' && parseFloat(st.opacity || '1') > 0 && r.width > 0 && r.height > 0;
        });
        return { domCount: els.length, visibleCount: visible.length };
      })()`,
      returnByValue: true,
    });
    const vis = visRes.result.value || { domCount: 0, visibleCount: 0 };
    const ok = vis.visibleCount > 0;
    assertions.push({
      type: 'EXPECT_VISIBLE',
      selector: sel,
      verdict: ok ? 'PASS' : 'FAIL',
      reason: ok
        ? `Confirmed '${sel}' is visible (${vis.visibleCount} visible node(s))`
        : `Expected '${sel}' to be visible, observed visible=0 (dom=${vis.domCount})`,
    });
  }

  // Assert element is absent or hidden (Zero Ghost UI / Empty-data edge case guard)
  for (const sel of opts.expectAbsent || []) {
    const absRes = await send('Runtime.evaluate', {
      expression: `(() => {
        const els = Array.from(document.querySelectorAll(${JSON.stringify(sel)}));
        const visible = els.filter(el => {
          const st = window.getComputedStyle(el);
          const r = el.getBoundingClientRect();
          return st.display !== 'none' && st.visibility !== 'hidden' && parseFloat(st.opacity || '1') > 0 && r.width > 0 && r.height > 0;
        });
        return { domCount: els.length, visibleCount: visible.length };
      })()`,
      returnByValue: true,
    });
    const ab = absRes.result.value || { domCount: 0, visibleCount: 0 };
    const ok = ab.visibleCount === 0;
    assertions.push({
      type: 'EXPECT_ABSENT',
      selector: sel,
      verdict: ok ? 'PASS' : 'FAIL',
      reason: ok
        ? `Confirmed '${sel}' is absent/hidden (visible=0, dom=${ab.domCount})`
        : `Ghost UI detected: '${sel}' rendered visibly (${ab.visibleCount} visible node(s))`,
    });
  }

  // Assert window.dataLayer / GA4 tracking event presence and count (anti-double-fire)
  if ((opts.expectEvent || []).length > 0) {
    const dlRes = await send('Runtime.evaluate', {
      expression: `(() => {
        const dl = Array.isArray(window.dataLayer) ? window.dataLayer : [];
        const names = dl.map(entry => {
          if (!entry) return null;
          if (typeof entry.event === 'string') return entry.event;
          if (Array.isArray(entry) && entry[0] === 'event' && typeof entry[1] === 'string') return entry[1];
          return null;
        });
        return { total: dl.length, names };
      })()`,
      returnByValue: true,
    });
    const dlInfo = dlRes.result.value || { total: 0, names: [] };
    const startIdx = hasInteractions ? Math.min(dlStartIdx || 0, dlInfo.names.length) : 0;
    const postSlice = dlInfo.names.slice(startIdx);
    const loadEvents = new Set(['view_item', 'dl_view_item', 'page_view', 'dl_user_data', 'view_item_list']);

    for (const rawSpec of opts.expectEvent) {
      let scope = hasInteractions ? 'post-action' : 'page-load';
      let spec = rawSpec.trim();
      if (spec.startsWith('load:')) {
        scope = 'page-load';
        spec = spec.slice(5);
      }
      const colonIdx = spec.lastIndexOf(':');
      let eventName = spec;
      let expectedCount = null;
      if (colonIdx !== -1 && /^\d+$/.test(spec.slice(colonIdx + 1))) {
        eventName = spec.slice(0, colonIdx).trim();
        expectedCount = parseInt(spec.slice(colonIdx + 1), 10);
      }

      let pool = scope === 'post-action' ? postSlice : dlInfo.names;
      let observedCount = pool.filter((n) => n === eventName).length;
      // Allow page-load events (e.g. view_item) to match full dataLayer even when --action ran
      if (scope === 'post-action' && expectedCount === null && observedCount === 0 && loadEvents.has(eventName)) {
        pool = dlInfo.names;
        observedCount = pool.filter((n) => n === eventName).length;
        scope = 'page-load';
      }

      const ok = expectedCount !== null ? observedCount === expectedCount : observedCount >= 1;
      assertions.push({
        type: 'EXPECT_EVENT',
        event: eventName,
        scope,
        expected_count: expectedCount !== null ? expectedCount : '>=1',
        observed_count: observedCount,
        verdict: ok ? 'PASS' : 'FAIL',
        reason: ok
          ? `dataLayer event '${eventName}' matched (${observedCount}x in ${scope})`
          : `dataLayer event '${eventName}' mismatch in ${scope}: expected ${expectedCount !== null ? expectedCount : '>=1'}, observed ${observedCount}`,
      });
    }
  }

  return assertions;
}

function buildContextAuditReport(checkResults, consoleMessages, thirdPartyWarnings, uxAssertions, geoChecks, opts, thresholds) {
  const scopeError = checkResults.error || null;
  const clsScore = typeof checkResults.cls === 'number' ? checkResults.cls : 0;
  const clsThreshold = thresholds.maximum_cls_threshold || 0.25;
  const clsHigh = clsScore > clsThreshold;
  const brokenVideos = checkResults.broken_videos || [];
  const uxFailedCount = uxAssertions.filter((a) => a.verdict === 'FAIL').length;
  const geoFailedCount = geoChecks.filter((c) => c.verdict === 'FAIL').length;

  const blockingIssues = (scopeError ? 1 : 0) +
    (checkResults.horizontal_overflow.detected ? 1 : 0) +
    checkResults.broken_images.length +
    brokenVideos.length +
    checkResults.distorted_images.length +
    consoleMessages.length +
    uxFailedCount +
    geoFailedCount +
    (opts.strictA11y ? (checkResults.touch_target_violations.length + (clsHigh ? 1 : 0)) : 0) +
    (opts.strictConsole ? thirdPartyWarnings.length : 0);

  const warningCount = (opts.strictA11y ? 0 : (checkResults.touch_target_violations.length + (clsHigh ? 1 : 0))) +
    (opts.strictConsole ? 0 : thirdPartyWarnings.length);

  const verdict = blockingIssues > 0 ? 'FAIL' : (warningCount > 0 ? 'PASS_WITH_WARNINGS' : 'PASS');

  return {
    viewport: checkResults.viewport,
    cls: clsScore,
    summary: {
      total_issues: blockingIssues,
      total_warnings: warningCount,
      verdict,
      breakdown: {
        scope_error: scopeError ? 1 : 0,
        horizontal_overflow: checkResults.horizontal_overflow.detected ? 1 : 0,
        distorted_images: checkResults.distorted_images.length,
        broken_images: checkResults.broken_images.length,
        broken_videos: brokenVideos.length,
        console_errors: consoleMessages.length,
        ux_assertion_failures: uxFailedCount,
        geometry_failures: geoFailedCount,
        cls_warning: clsHigh ? 1 : 0,
        undersized_touch_targets: checkResults.touch_target_violations.length,
        third_party_network_warnings: thirdPartyWarnings.length,
      },
    },
    checks: {
      scope_error: scopeError,
      horizontal_overflow: checkResults.horizontal_overflow,
      distorted_images: checkResults.distorted_images,
      broken_images: checkResults.broken_images,
      broken_videos: brokenVideos,
      console_errors: consoleMessages.slice(0, 5),
      _all_console_errors: consoleMessages.slice(),
      ux_assertions: uxAssertions,
      geometry: geoChecks,
      touch_target_violations: checkResults.touch_target_violations,
      third_party_network_warnings: thirdPartyWarnings.slice(0, 5),
    },
  };
}

async function main() {
  const tStart = Date.now();
  const opts = parseArgs(process.argv.slice(2));
  const targetUrls = collectTargetUrls(opts);
  if (targetUrls.length === 0) {
    console.error('Usage: check_ui_bundle.js <URL> [--url ...] [--urls-file FILE] [--repo DIR] [--single-load] ...');
    process.exit(1);
  }
  opts.url = targetUrls[0];

  const parsedUrl = new URL(opts.url);
  const isLocal = ['localhost', '127.0.0.1', '0.0.0.0'].includes(parsedUrl.hostname.toLowerCase());
  const urlThemeId = parsedUrl.searchParams.get('preview_theme_id');
  const mode = opts.mode || (urlThemeId || opts.themeId ? 'preview' : 'live');
  const expectedThemeId = opts.themeId || (mode === 'preview' ? urlThemeId : null);
  const hasGeo = Boolean(opts.order || opts.nowrap || opts.singleLine || opts.visibleInViewport);
  const dualFresh = targetUrls.length === 1 && !opts.singleLoad && !opts.viewport;

  const viewports = loadViewports(opts.presets);
  const thresholds = loadThresholds();
  if (opts.shotsDir) fs.mkdirSync(opts.shotsDir, { recursive: true });

  const flowFn = await (async () => {
    if (!opts.flow) return null;
    const flowPath = path.resolve(opts.flow);
    let mod;
    if (flowPath.endsWith('.mjs')) {
      mod = await import(pathToFileURL(flowPath).href);
    } else {
      try {
        mod = require(flowPath);
      } catch (err) {
        if (err && err.code === 'ERR_REQUIRE_ESM') {
          mod = await import(pathToFileURL(flowPath).href);
        } else {
          throw err;
        }
      }
    }
    const fn = typeof mod === 'function' ? mod : mod.default || mod.run;
    if (typeof fn !== 'function') throw new Error(`--flow module must export an async function: ${flowPath}`);
    return fn;
  })();

  const startW = dualFresh ? 375 : (opts.viewport || opts.actionViewport || (opts.actions.length > 0 || flowFn ? 1440 : 375));
  const startH = startW <= 430 ? 667 : 900;

  // Global Rule #3: Live checks default to an isolated throwaway BROWSER_TMP_PROFILE=1 session
  // so persistent .browser/profile never loses storefront passwords, B2B logins, or preview cookies.
  const useTmpForPrimary = Boolean(
    opts.tmpProfile || (mode === 'live' && !isLocal && !opts.persistentProfile && !opts.cdp)
  );
  const rbsLoaded = await loadRepoBrowserCore(opts.repo);
  const rbsCore = rbsLoaded ? rbsLoaded.core : null;
  const session = await openCdpSession({
    repoDir: opts.repo,
    cdp: opts.cdp,
    width: startW,
    height: startH,
    tmpProfile: useTmpForPrimary,
  });
  const { send, onEvent, setViewport } = session;
  const cdpAdapter = { send };
  const refHelpers = rbsCore
    ? rbsCore.createRefHelpers({ cdp: cdpAdapter, cdpUrl: session.cdpBaseUrl, cwd: opts.repo })
    : null;
  const captureSnapshot = rbsCore
    ? async (snapOpts = {}) => {
        const snap = await rbsCore.captureA11ySnapshot(cdpAdapter, snapOpts);
        refHelpers.setRefs(snap.refs);
        if (snapOpts.save !== false) {
          rbsCore.saveSnapshotState(refHelpers.statePath, {
            url: snap.url,
            capturedAt: snap.capturedAt,
            modalScoped: snap.modalScoped,
            text: snap.text,
            refs: snap.refs,
          });
        }
        return snap;
      }
    : null;
  const diffSnapshot = rbsCore
    ? async (diffOpts = {}) => {
        const prev = typeof diffOpts.baselineText === 'string'
          ? { text: diffOpts.baselineText }
          : rbsCore.loadSnapshotState(refHelpers.statePath);
        const snap = await captureSnapshot(diffOpts);
        if (!prev || typeof prev.text !== 'string') {
          return { mode: 'initial', changed: false, added: 0, removed: 0, text: '', truncated: false, snapshot: snap };
        }
        return { mode: typeof diffOpts.baselineText === 'string' ? 'baseline' : 'previous', ...rbsCore.diffSnapshots(prev.text, snap.text), snapshot: snap };
      }
    : null;

  let activeConsoleErrors = [];
  let activeThirdPartyWarnings = [];
  let totalLoads = 0;

  function registerConsoleListener(listenFn, getRefUrl, getErrorsArr, getWarningsArr) {
    return listenFn((msg) => {
      const refUrl = getRefUrl();
      if (msg.method === 'Runtime.exceptionThrown') {
        const details = msg.params?.exceptionDetails;
        const desc = details?.exception?.description || details?.text || 'Uncaught JS exception';
        const firstLine = String(desc).split('\n')[0];
        const scriptUrl = extractExceptionUrl(details);
        const formatted = scriptUrl ? `${firstLine} (${scriptUrl.substring(0, 120)})` : firstLine;
        if (scriptUrl && classifyErrorSource(scriptUrl, refUrl) === 'third-party') {
          getWarningsArr().push(formatted);
        } else {
          getErrorsArr().push(formatted);
        }
        return;
      }
      if (msg.method === 'Log.entryAdded' && msg.params?.entry?.level === 'error') {
        const entry = msg.params.entry;
        const entryUrl = entry.url || '';
        if (entryUrl.endsWith('/favicon.ico')) return;
        const formatted = entryUrl ? `${entry.text} (${entryUrl.substring(0, 120)})` : entry.text;
        const textUrls = String(entry.text || '').match(/https?:\/\/[^\s'"`)]+/g) || [];
        const isCorsOrPolicy = /CORS policy|Permissions policy|Content Security Policy|blocked by/i.test(entry.text || '');
        const isThirdParty =
          (entryUrl && classifyErrorSource(entryUrl, refUrl) === 'third-party') ||
          ((entry.source === 'security' || isCorsOrPolicy) && textUrls.some((u) => classifyErrorSource(u, refUrl) === 'third-party'));
        if (['network', 'security', 'violation', 'javascript'].includes(entry.source) && isThirdParty) {
          getWarningsArr().push(formatted);
        } else {
          getErrorsArr().push(formatted);
        }
        return;
      }
      if (msg.method === 'Runtime.consoleAPICalled' && msg.params?.type === 'error') {
        const text = (msg.params.args || []).map((a) => a.value ?? a.description ?? '').join(' ').trim();
        if (!text) return;
        const stackUrl = extractStackUrl(msg.params.stackTrace);
        const formatted = stackUrl ? `${text} (${stackUrl.substring(0, 120)})` : text;
        if (stackUrl && classifyErrorSource(stackUrl, refUrl) === 'third-party') {
          getWarningsArr().push(formatted);
        } else {
          getErrorsArr().push(formatted);
        }
      }
    });
  }

  try {
    registerConsoleListener(onEvent, () => opts.url, () => activeConsoleErrors, () => activeThirdPartyWarnings);

    await send('Network.enable');
    await send('Page.enable');
    await send('Runtime.enable');
    await send('Log.enable');
    await send('Page.addScriptToEvaluateOnNewDocument', { source: CLS_OBSERVER_SCRIPT });

    if (mode === 'live' && session.isPersistent) {
      // Only strip preview_theme cookies when explicitly running --persistent-profile on Live
      await clearPreviewCookiesOnly(send);
    }

    async function loadAndVerify(contextName, w, h, dpr, isMobile, runProbeGate, targetUrl = opts.url) {
      activeConsoleErrors = [];
      activeThirdPartyWarnings = [];
      await setViewport(w, h, dpr, isMobile);

      const doProbe = runProbeGate && !opts.skipProbe && !isLocal;
      const maxAttempts = doProbe ? opts.probeRetries : 1;
      const targets = opts.probeTargets || {};
      const markers = Array.isArray(targets.template_markers) ? targets.template_markers : [];
      const assets = Array.isArray(targets.assets) ? targets.assets : [];

      let probeReceipt = null;
      let env = null;
      const probeStart = Date.now();

      for (let attempt = 1; attempt <= maxAttempts; attempt++) {
        const navStart = Date.now();
        totalLoads++;
        await navigateAndWait(send, onEvent, targetUrl, { timeoutMs: 9000, settleMs: 650 });
        const latencyMs = Date.now() - navStart;

        const snapRes = await send('Runtime.evaluate', {
          expression: `(() => {
            const shopifyTheme = window.Shopify && window.Shopify.theme ? window.Shopify.theme : null;
            const cookies = document.cookie || '';
            const hasPreviewCookie = /preview_theme_id/i.test(cookies) || /preview_theme/i.test(cookies);
            return {
              platform: window.Shopify ? 'Shopify' : (window.stencilBootstrap ? 'BigCommerce Stencil' : 'Generic'),
              shopifyTheme,
              hasPreviewCookie,
              locationHref: window.location.href,
              html: document.documentElement ? document.documentElement.outerHTML : ''
            };
          })()`,
          returnByValue: true,
        }).catch(() => null);
        env = snapRes && snapRes.result && snapRes.result.value ? snapRes.result.value : null;

        if (!env || /^chrome-error:\/\//i.test(env.locationHref || '')) {
          const navErrMsg = `Failed to load reachable DOM at ${targetUrl} (${env ? env.locationHref : 'runtime snapshot unavailable'})`;
          if (attempt < maxAttempts) {
            console.log(`  [Retry ${attempt}/${maxAttempts}] ${navErrMsg} — waiting ${opts.probeBackoffMs / 1000}s...`);
            await new Promise((r) => setTimeout(r, opts.probeBackoffMs));
            continue;
          }
          console.error(`[FATAL ERROR] ${navErrMsg}`);
          return { fatalExit: 2 };
        }

        if (rbsCore && typeof rbsCore.captureGateSnapshot === 'function') {
          const gateSnap = await rbsCore.captureGateSnapshot(cdpAdapter).catch(() => null);
          const gate = gateSnap ? rbsCore.detectBlockingGateSnapshot({ ...gateSnap, allowLoginPage: false }) : null;
          if (gate) {
            console.error(`[NEEDS_MANUAL_ACTION] ${gate.reason}: ${gate.detail} — ${gate.nextStep}`);
            if (opts.auditOut) {
              fs.mkdirSync(path.dirname(opts.auditOut), { recursive: true });
              fs.writeFileSync(opts.auditOut, JSON.stringify({ status: 'NEEDS_MANUAL_ACTION', ...gate, url: gateSnap.url }, null, 2), 'utf8');
            }
            return { fatalExit: 2, gate };
          }
        }

        if (mode === 'live') {
          if (env.hasPreviewCookie || (env.shopifyTheme && env.shopifyTheme.role === 'unpublished')) {
            const msg = env.hasPreviewCookie
              ? 'DIRTY_SESSION_PREVIEW_COOKIE_DETECTED: Browser contains preview_theme_id cookie while testing Live!'
              : `DIRTY_SESSION_PREVIEW_COOKIE_DETECTED: Active Shopify theme role is 'unpublished' (ID: ${env.shopifyTheme.id}), not Live 'main'!`;
            console.error(`[FATAL ERROR] ${msg}`);
            return { fatalExit: 2 };
          }
        }

        const activeThemeId = env.shopifyTheme && env.shopifyTheme.id ? String(env.shopifyTheme.id) : null;
        const themeMatched = !expectedThemeId || !activeThemeId || activeThemeId === String(expectedThemeId);

        if (!doProbe) {
          if (mode === 'preview' && expectedThemeId && activeThemeId && !themeMatched) {
            console.error(`[FATAL ERROR] PREVIEW_THEME_MISMATCH: Expected ${expectedThemeId}, saw ${activeThemeId}`);
            return { fatalExit: 2 };
          }
          break;
        }

        const html = env.html || '';
        let matchedMarker = null;
        let markerOk = markers.length === 0;
        for (const m of markers) {
          const cleanM = String(m).replace(/^\[|\]$/g, '');
          if (cleanM && html.includes(cleanM)) {
            matchedMarker = cleanM;
            markerOk = true;
            break;
          }
        }
        let matchedAsset = null;
        let assetOk = assets.length === 0;
        for (const a of assets) {
          const fname = typeof a === 'string' ? a : a.filename;
          if (fname && html.includes(fname)) {
            matchedAsset = fname;
            assetOk = true;
            break;
          }
        }

        const contentMatched = (markers.length === 0 && assets.length === 0) ? true : (markerOk || assetOk);
        if (themeMatched && contentMatched) {
          const hash = crypto.createHash('sha256').update(html.slice(0, 2000)).digest('hex').slice(0, 16);
          const targetSummary = matchedAsset
            ? `Asset [${matchedAsset}]`
            : matchedMarker
              ? `DOM Marker [${matchedMarker}]`
              : expectedThemeId
                ? `Theme ID [${expectedThemeId}]`
                : 'General Theme Preview';
          probeReceipt = {
            verdict: 'PASS',
            attempts: attempt,
            elapsed_seconds: +((Date.now() - probeStart) / 1000).toFixed(2),
            latency_ms: latencyMs,
            theme_id: activeThemeId || expectedThemeId,
            target_summary: targetSummary,
            matched_marker: matchedMarker,
            matched_asset: matchedAsset,
            receipt_hash: hash,
            session_clean: true,
            cdp_active: true,
            cdp_source: session.source,
            last_error: null,
            url: opts.url,
            timestamp: new Date().toISOString(),
            scoped_files: targets.modified_files || [],
          };
          break;
        }

        const reason = !themeMatched
          ? `Expected theme ${expectedThemeId}, observed ${activeThemeId || 'none'}`
          : `Modified markers/assets (${markers.slice(0, 3).join(', ') || assets.map(a => a.filename).slice(0, 3).join(', ')}) not yet present in rendered DOM`;

        if (attempt < maxAttempts) {
          console.log(`  [Retry ${attempt}/${maxAttempts}] ${reason} — waiting ${opts.probeBackoffMs / 1000}s...`);
          await new Promise((r) => setTimeout(r, opts.probeBackoffMs));
        } else {
          probeReceipt = {
            verdict: 'TIMEOUT',
            error_code: 'REMOTE_DEPLOY_TIMEOUT_30S',
            attempts: attempt,
            elapsed_seconds: +((Date.now() - probeStart) / 1000).toFixed(2),
            theme_id: activeThemeId || expectedThemeId,
            target_summary: markers[0] ? `DOM Marker [${markers[0]}]` : 'Remote Preview',
            last_error: reason,
            cdp_active: true,
            cdp_source: session.source,
            url: opts.url,
            timestamp: new Date().toISOString(),
            scoped_files: targets.modified_files || [],
          };
        }
      }

      if (doProbe && probeReceipt) {
        if (opts.remoteReceipt) {
          fs.mkdirSync(path.dirname(opts.remoteReceipt), { recursive: true });
          fs.writeFileSync(opts.remoteReceipt, JSON.stringify(probeReceipt, null, 2), 'utf8');
        }
        if (probeReceipt.verdict !== 'PASS') {
          console.log(JSON.stringify(probeReceipt, null, 2));
          console.error('STOPPED: Remote Deployment Gate failed. Mark PRE-CHECK PASS (Pending Remote Deploy).');
          return { fatalExit: 2 };
        }
        console.log(`[1/4] Remote Receipt PASS (${probeReceipt.elapsed_seconds}s, attempt ${probeReceipt.attempts}, ${probeReceipt.target_summary}) -> ${opts.remoteReceipt || 'stdout'}`);
      } else if (runProbeGate) {
        console.log('[1/4] Remote Deployment Receipt Probe: SKIPPED (local URL or --skip-probe)');
      }

      if (runProbeGate) {
        console.log(`[2/4] Session Verified: ${session.source} | Platform: ${env.platform} | Theme: ${env.shopifyTheme?.role || 'N/A'} (${env.shopifyTheme?.id || 'N/A'})`);
      }

      await dismissObstructions(send);
      return { fatalExit: 0, env };
    }

    async function executeInteractionsAndAudit(ctxKey, ctxKind, ctxActions, siblingViewports) {
      let navToken = null;
      if (opts.assertNoReload) {
        navToken = crypto.randomBytes(6).toString('hex');
        await send('Runtime.evaluate', { expression: `window.__pt_nav_token = ${JSON.stringify(navToken)};` });
      }

      let dlStartIdx = 0;
      const hasInteractions = ctxActions.length > 0 || Boolean(flowFn);
      if ((opts.expectEvent || []).length > 0 && hasInteractions) {
        const dlSnap = await send('Runtime.evaluate', {
          expression: 'Array.isArray(window.dataLayer) ? window.dataLayer.length : 0',
          returnByValue: true,
        });
        dlStartIdx = Number(dlSnap.result.value) || 0;
      }

      let actionBaselineY = null;
      if (ctxActions.length > 0) {
        const actRes = await runActions(send, ctxActions, {
          core: rbsCore,
          refHelpers,
          cdpUrl: session.cdpBaseUrl,
          cwd: opts.repo,
        });
        actionBaselineY = typeof actRes.scrollBaselineY === 'number' ? actRes.scrollBaselineY : null;
        console.log(`  [${ctxKey}] Actions: ${ctxActions.join(' -> ')}`);
      }

      let flowAssertions = [];
      if (flowFn) {
        const flowOut = await flowFn({
          send,
          cdp: cdpAdapter,
          setViewport,
          url: opts.url,
          context: ctxKind,
          dismissObstructions,
          runActions: (s, acts, o) => runActions(s, acts, { core: rbsCore, refHelpers, cdpUrl: session.cdpBaseUrl, cwd: opts.repo, ...(o || {}) }),
          session,
          captureSnapshot,
          diffSnapshot,
          clickRef: refHelpers ? refHelpers.clickRef : null,
          fillRef: refHelpers ? refHelpers.fillRef : null,
          checkActionability: refHelpers ? refHelpers.checkActionability : null,
          withAnnotatedOverlay: rbsCore ? (refs, fn, o) => rbsCore.withAnnotatedOverlay(cdpAdapter, refs, fn, o) : null,
        });
        if (Array.isArray(flowOut)) flowAssertions = flowOut;
        console.log(`  [${ctxKey}] Custom flow executed (${flowAssertions.length} assertion(s))`);
      }

      const uxAssertions = (await runUxAssertions(send, opts, navToken, dlStartIdx, hasInteractions, actionBaselineY)).concat(flowAssertions);
      const hasExplicitScroll = ctxActions.some((a) => {
        const lower = a.trim().toLowerCase();
        return lower.startsWith('scroll:') || lower.startsWith('scroll-y:');
      });

      // Primary screenshot + DOM/CLS audit + Geometry at this context's native viewport
      const primaryVp = siblingViewports[0];
      if (!hasExplicitScroll) {
        await send('Runtime.evaluate', { expression: 'window.scrollTo(0, 0)' });
        await new Promise((r) => setTimeout(r, 150));
      }
      let ctxSnapshot = null;
      if ((opts.snapshot || opts.annotate) && captureSnapshot) {
        ctxSnapshot = await captureSnapshot();
      }
      const captureShotToFile = async (outFile, refsForShot) => {
        if (opts.annotate && rbsCore && refsForShot) {
          await rbsCore.withAnnotatedOverlay(cdpAdapter, refsForShot, async () => {
            const shot = await send('Page.captureScreenshot', { format: 'png' });
            fs.writeFileSync(outFile, Buffer.from(shot.data, 'base64'));
          });
        } else {
          const shot = await send('Page.captureScreenshot', { format: 'png' });
          fs.writeFileSync(outFile, Buffer.from(shot.data, 'base64'));
        }
      };
      if (opts.shotsDir && primaryVp) {
        const outFile = path.join(opts.shotsDir, `${opts.round}_${opts.ac}_${primaryVp.name}.png`);
        await captureShotToFile(outFile, ctxSnapshot ? ctxSnapshot.refs : null);
        console.log(`  [OK] ${primaryVp.name} (${primaryVp.width}x${primaryVp.height}, fresh ${ctxKind}) -> ${outFile}`);
      }

      const checkResults = await evaluateDomAudit(send, opts, thresholds);
      const geoChecks = hasGeo ? (await evaluateGeometry(send, opts)).checks : [];

      // Capture sibling viewports in the SAME device family (e.g. 430px from fresh 375px; 768px from fresh 1440px)
      for (const vp of siblingViewports.slice(1)) {
        await setViewport(vp.width, vp.height, vp.dpr, vp.width <= 768);
        if (!hasExplicitScroll) {
          await send('Runtime.evaluate', { expression: 'window.scrollTo(0, 0)' });
        }
        await new Promise((r) => setTimeout(r, 220));
        if (opts.shotsDir) {
          const outFile = path.join(opts.shotsDir, `${opts.round}_${opts.ac}_${vp.name}.png`);
          const sibRefs = opts.annotate && captureSnapshot ? (await captureSnapshot({ save: false })).refs : null;
          await captureShotToFile(outFile, sibRefs);
          console.log(`  [OK] ${vp.name} (${vp.width}x${vp.height}) -> ${outFile}`);
        }
      }

      const report = buildContextAuditReport(
        checkResults,
        activeConsoleErrors.slice(),
        activeThirdPartyWarnings.slice(),
        uxAssertions,
        geoChecks,
        opts,
        thresholds
      );
      if (opts.snapshot && ctxSnapshot) {
        report.snapshot = {
          text: ctxSnapshot.text,
          refCount: ctxSnapshot.refCount,
          modalScoped: ctxSnapshot.modalScoped,
          truncated: ctxSnapshot.truncated,
          stateFile: refHelpers.statePath,
        };
      }
      return report;
    }

    if (targetUrls.length > 1) {
      // Multi-URL Batch Sweep reusing 1 CDP browser session
      const batchW = opts.viewport || 1440;
      const batchH = batchW <= 430 ? 667 : (batchW <= 1024 ? 1024 : 900);
      const batchDpr = batchW <= 430 ? 2 : 1;
      const batchMobile = batchW <= 768;
      const batchActions = opts.actions.concat(batchMobile ? opts.mobileActions : opts.desktopActions);
      const batchResults = [];
      let batchIssues = 0;
      let batchWarnings = 0;
      let passedUrls = 0;

      console.log(`[3/4] Running Batch Sweep across ${targetUrls.length} URL(s) (${batchW}x${batchH})...`);
      for (let uIdx = 0; uIdx < targetUrls.length; uIdx++) {
        const curUrl = targetUrls[uIdx];
        opts.url = curUrl;
        const bLoad = await loadAndVerify(`batch_${uIdx + 1}`, batchW, batchH, batchDpr, batchMobile, uIdx === 0, curUrl);
        if (bLoad.fatalExit) {
          batchResults.push({
            url: curUrl,
            summary: { total_issues: 1, total_warnings: 0, verdict: 'FAIL' },
            fatal_error: true,
          });
          batchIssues += 1;
          continue;
        }
        const slug = curUrl.replace(/^https?:\/\//i, '').replace(/[^a-zA-Z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 40) || `url${uIdx + 1}`;
        const report = await executeInteractionsAndAudit(
          `u${uIdx + 1}_${slug}`,
          batchMobile ? 'mobile' : 'desktop',
          batchActions,
          [{ name: `u${uIdx + 1}_${slug}_${batchW}`, width: batchW, height: batchH, dpr: batchDpr }]
        );
        report.url = curUrl;
        batchResults.push(report);
        batchIssues += report.summary.total_issues;
        batchWarnings += report.summary.total_warnings;
        if (report.summary.total_issues === 0) passedUrls++;
        console.log(`  [${report.summary.verdict}] (${uIdx + 1}/${targetUrls.length}) ${curUrl} | issues=${report.summary.total_issues} warn=${report.summary.total_warnings} CLS=${report.cls}`);
      }

      const overallBatchVerdict = batchIssues > 0 ? 'FAIL' : (batchWarnings > 0 ? 'PASS_WITH_WARNINGS' : 'PASS');
      const batchReceipt = {
        batch: true,
        cdp_source: session.source,
        mode,
        viewport: { width: batchW, height: batchH, dpr: batchDpr },
        scope: opts.selector ? `Component [${opts.selector}]` : 'Full Page (Unscoped)',
        timestamp: new Date().toISOString(),
        summary: {
          total_urls: targetUrls.length,
          passed_urls: passedUrls,
          failed_urls: targetUrls.length - passedUrls,
          total_issues: batchIssues,
          total_warnings: batchWarnings,
          verdict: overallBatchVerdict,
          total_page_loads: totalLoads,
        },
        results: batchResults,
      };
      if (opts.auditOut) {
        fs.mkdirSync(path.dirname(opts.auditOut), { recursive: true });
        fs.writeFileSync(opts.auditOut, JSON.stringify(batchReceipt, null, 2), 'utf8');
      }
      const totalSec = ((Date.now() - tStart) / 1000).toFixed(2);
      console.log(`[4/4] Batch Sweep [${overallBatchVerdict}] (${passedUrls}/${targetUrls.length} PASS, issues=${batchIssues}, warnings=${batchWarnings}) -> ${opts.auditOut || 'stdout'}`);
      console.log(`=== BATCH CHECK-UI COMPLETE in ${totalSec}s (${totalLoads} page load(s)) ===`);
      if (batchIssues > 0) process.exitCode = 1;
      return;
    }

    const contextsOut = {};

    if (dualFresh) {
      const mobileVps = viewports.filter((v) => v.width <= 480);
      const desktopVps = viewports.filter((v) => v.width > 480).sort((a, b) => b.width - a.width);
      if (mobileVps.length === 0) mobileVps.push({ name: 'mobile_compact', width: 375, height: 667, dpr: 2 });
      if (desktopVps.length === 0) desktopVps.push({ name: 'desktop_fhd', width: 1440, height: 900, dpr: 1 });

      // Load #1: Fresh Mobile (375px)
      const mLoad = await loadAndVerify('mobile_375', mobileVps[0].width, mobileVps[0].height, mobileVps[0].dpr, true, true);
      if (mLoad.fatalExit) {
        process.exitCode = mLoad.fatalExit;
        return;
      }
      console.log('[3/4] Running Dual-Fresh Context 1: Mobile (375px) + Context 2: Desktop (1440px)...');
      contextsOut.mobile_375 = await executeInteractionsAndAudit(
        'mobile_375',
        'mobile',
        opts.actions.concat(opts.mobileActions),
        mobileVps
      );

      // Load #2: Fresh Desktop (1440px)
      const dLoad = await loadAndVerify('desktop_1440', desktopVps[0].width, desktopVps[0].height, desktopVps[0].dpr, false, false);
      if (dLoad.fatalExit) {
        process.exitCode = dLoad.fatalExit;
        return;
      }
      contextsOut.desktop_1440 = await executeInteractionsAndAudit(
        'desktop_1440',
        'desktop',
        opts.actions.concat(opts.desktopActions),
        desktopVps
      );
    } else {
      // Single-Load Fast Mode
      const singleW = opts.viewport || startW;
      const singleH = singleW <= 430 ? 667 : (singleW <= 1024 ? 1024 : 900);
      const singleDpr = singleW <= 430 ? 2 : 1;
      const sLoad = await loadAndVerify(`single_${singleW}`, singleW, singleH, singleDpr, singleW <= 768, true);
      if (sLoad.fatalExit) {
        process.exitCode = sLoad.fatalExit;
        return;
      }
      console.log(`[3/4] Running Single-Load Check (${singleW}px)...`);
      const targetVps = opts.viewport
        ? [{ name: `vp_${singleW}`, width: singleW, height: singleH, dpr: singleDpr }]
        : viewports;
      const singleActions = opts.actions.concat(singleW <= 768 ? opts.mobileActions : opts.desktopActions);
      contextsOut[`single_${singleW}`] = await executeInteractionsAndAudit(
        `single_${singleW}`,
        singleW <= 768 ? 'mobile' : 'desktop',
        singleActions,
        targetVps
      );
    }

    // Optional or Auto Live Baseline Diff when Preview hits console/image/video/overflow issues
    function normErrSig(msg) {
      return String(msg || '')
        .replace(/\/cdn\/shop\/t\/\d+\/assets\//g, '/cdn/shop/assets/')
        .replace(/\?v=\d+/g, '?v=*')
        .replace(/preview_theme_id=\d+/g, 'preview_theme_id=*')
        .trim();
    }

    const previewHasReconcilableIssues = Object.values(contextsOut).some((ctx) => {
      const b = ctx.summary.breakdown;
      return b.console_errors > 0 || b.broken_images > 0 || b.broken_videos > 0 || b.horizontal_overflow > 0;
    });

    let liveBaselineSummary = null;
    const targetLiveUrl = opts.liveUrl || buildLiveUrl(opts.url);
    // Run Live Baseline Diff in an isolated throwaway BROWSER_TMP_PROFILE=1 session so persistent
    // .browser/profile keeps its preview & login cookies, AND --theme-id clean URLs still diff against Live!
    if (mode === 'preview' && !isLocal && !opts.noAutoLiveDiff && (opts.compareLive || previewHasReconcilableIssues)) {
      const failingEntries = Object.entries(contextsOut).filter(([, ctx]) => {
        const b = ctx.summary.breakdown;
        return b.console_errors > 0 || b.broken_images > 0 || b.broken_videos > 0 || b.horizontal_overflow > 0;
      });
      const refEntry = failingEntries[0] || (contextsOut.desktop_1440 ? ['desktop_1440', contextsOut.desktop_1440] : Object.entries(contextsOut)[0]);
      const refVp = refEntry?.[1]?.viewport || { width: 1440, height: 900, dpr: 1 };
      const refIsMobile = refVp.width <= 768;
      const refActions = opts.actions.concat(refIsMobile ? opts.mobileActions : opts.desktopActions);
      const liveConsoleErrors = [];
      const liveThirdPartyWarns = [];
      let liveSession = null;
      try {
        liveSession = await openCdpSession({
          repoDir: opts.repo,
          width: refVp.width,
          height: refVp.height,
          tmpProfile: true,
        });
        registerConsoleListener(liveSession.onEvent, () => targetLiveUrl, () => liveConsoleErrors, () => liveThirdPartyWarns);
        await liveSession.send('Network.enable');
        await liveSession.send('Page.enable');
        await liveSession.send('Runtime.enable');
        await liveSession.send('Log.enable');
        await liveSession.setViewport(refVp.width, refVp.height, refVp.dpr || (refIsMobile ? 2 : 1), refIsMobile);
        totalLoads++;
        await navigateAndWait(liveSession.send, liveSession.onEvent, targetLiveUrl, { timeoutMs: 9000, settleMs: 650 });
        const liveEnvRes = await liveSession.send('Runtime.evaluate', {
          expression: `(() => ({
            shopifyTheme: window.Shopify && window.Shopify.theme ? window.Shopify.theme : null,
            hasPreviewCookie: /preview_theme_id/i.test(document.cookie || '')
          }))()`,
          returnByValue: true,
        });
        const liveEnv = liveEnvRes.result.value || {};
        const liveClean = !liveEnv.hasPreviewCookie && (!liveEnv.shopifyTheme || liveEnv.shopifyTheme.role === 'main');
        if (liveClean) {
          await dismissObstructions(liveSession.send);
          if (refActions.length > 0) {
            await runActions(liveSession.send, refActions).catch(() => {});
          }
          const liveDom = await evaluateDomAudit(liveSession.send, opts, thresholds);
          const liveErrSet = new Set(liveConsoleErrors.map(normErrSig));
          const liveBrokenImgSet = new Set((liveDom.broken_images || []).map((i) => normErrSig(i.src)));
          const liveBrokenVidSet = new Set((liveDom.broken_videos || []).map((v) => normErrSig(v.src)));
          const liveOverflow = Boolean(liveDom.horizontal_overflow?.detected);

          let movedTotal = 0;
          for (const ctx of Object.values(contextsOut)) {
            const preExisting = [];
            const keptConsole = [];
            const fullConsole = ctx.checks._all_console_errors || ctx.checks.console_errors || [];
            for (const ce of fullConsole) {
              if (liveErrSet.has(normErrSig(ce))) {
                preExisting.push({ category: 'console_error', detail: ce });
                movedTotal++;
              } else {
                keptConsole.push(ce);
              }
            }
            ctx.checks._all_console_errors = keptConsole;
            ctx.checks.console_errors = keptConsole.slice(0, 5);
            ctx.summary.breakdown.console_errors = keptConsole.length;

            if (ctx.checks.horizontal_overflow?.detected && liveOverflow) {
              preExisting.push({ category: 'horizontal_overflow', detail: `Live also overflows (${liveDom.horizontal_overflow.scroll_width}>${liveDom.horizontal_overflow.client_width})` });
              ctx.checks.horizontal_overflow.detected = false;
              ctx.summary.breakdown.horizontal_overflow = 0;
              movedTotal++;
            }

            if ((ctx.checks.broken_images || []).length > 0) {
              const keptImgs = [];
              for (const bi of ctx.checks.broken_images) {
                if (liveBrokenImgSet.has(normErrSig(bi.src))) {
                  preExisting.push({ category: 'broken_image', detail: bi.src });
                  movedTotal++;
                } else keptImgs.push(bi);
              }
              ctx.checks.broken_images = keptImgs;
              ctx.summary.breakdown.broken_images = keptImgs.length;
            }

            if ((ctx.checks.broken_videos || []).length > 0) {
              const keptVids = [];
              for (const bv of ctx.checks.broken_videos) {
                if (liveBrokenVidSet.has(normErrSig(bv.src))) {
                  preExisting.push({ category: 'broken_video', detail: bv.src });
                  movedTotal++;
                } else keptVids.push(bv);
              }
              ctx.checks.broken_videos = keptVids;
              ctx.summary.breakdown.broken_videos = keptVids.length;
            }

            ctx.checks.pre_existing_live = preExisting;
            ctx.summary.breakdown.pre_existing_live = preExisting.length;
            const b = ctx.summary.breakdown;
            const clsHigh = (typeof ctx.cls === 'number' ? ctx.cls : 0) > (thresholds.maximum_cls_threshold || 0.25);
            ctx.summary.total_issues = b.scope_error + b.horizontal_overflow + b.broken_images + b.broken_videos +
              b.distorted_images + b.console_errors + b.ux_assertion_failures + b.geometry_failures +
              (opts.strictA11y ? (b.undersized_touch_targets + (clsHigh ? 1 : 0)) : 0) +
              (opts.strictConsole ? b.third_party_network_warnings : 0);
            ctx.summary.verdict = ctx.summary.total_issues > 0 ? 'FAIL' : (ctx.summary.total_warnings > 0 ? 'PASS_WITH_WARNINGS' : 'PASS');
          }
          liveBaselineSummary = {
            checked: true,
            live_url: targetLiveUrl,
            cdp_source: liveSession.source,
            theme_role: liveEnv.shopifyTheme?.role || 'N/A',
            theme_id: liveEnv.shopifyTheme?.id || 'N/A',
            live_console_errors: liveConsoleErrors.length,
            pre_existing_matched: movedTotal,
          };
        } else {
          liveBaselineSummary = {
            checked: false,
            live_url: targetLiveUrl,
            reason: 'DIRTY_SESSION_PREVIEW_COOKIE_DETECTED on Live check',
          };
        }
      } catch (liveErr) {
        liveBaselineSummary = {
          checked: false,
          live_url: targetLiveUrl,
          reason: `Live baseline check skipped: ${liveErr.message || liveErr}`,
        };
      } finally {
        if (liveSession) await liveSession.cleanup();
      }
    }

    for (const ctx of Object.values(contextsOut)) {
      if (ctx.checks && ctx.checks._all_console_errors) {
        delete ctx.checks._all_console_errors;
      }
    }

    // Optional Boundary Breakpoint Sweep (e.g. --breakpoints 640,641,900,901,1100,1101)
    const boundarySweep = [];
    let boundaryIssues = 0;
    if ((opts.breakpoints || []).length > 0) {
      for (const bw of opts.breakpoints) {
        const bh = bw <= 430 ? 844 : 900;
        await setViewport(bw, bh, bw <= 430 ? 2 : 1, bw <= 768);
        await new Promise((r) => setTimeout(r, 140));
        const bRes = await send('Runtime.evaluate', {
          expression: `(() => {
            const sw = Math.max(document.documentElement.scrollWidth, document.body ? document.body.scrollWidth : 0);
            const iw = window.innerWidth;
            const sel = ${JSON.stringify(opts.selector || null)};
            let gridCols = null;
            if (sel) {
              const el = document.querySelector(sel);
              if (el) gridCols = window.getComputedStyle(el).gridTemplateColumns || null;
            }
            return { width: iw, scroll_width: sw, overflow: sw > iw + 1, grid_columns: gridCols };
          })()`,
          returnByValue: true,
        });
        const info = (bRes && bRes.result && bRes.result.value) || { width: bw, scroll_width: bw, overflow: false };
        info.requested_width = bw;
        if (info.overflow) boundaryIssues++;
        boundarySweep.push(info);
      }
    }

    // Aggregate overall verdict across all fresh contexts
    let totalIssues = boundaryIssues;
    let totalWarnings = 0;
    for (const ctx of Object.values(contextsOut)) {
      totalIssues += ctx.summary.total_issues;
      totalWarnings += ctx.summary.total_warnings;
    }
    const overallVerdict = totalIssues > 0 ? 'FAIL' : (totalWarnings > 0 ? 'PASS_WITH_WARNINGS' : 'PASS');

    const combinedReceipt = {
      url: opts.url,
      cdp_source: session.source,
      mode,
      dual_fresh: dualFresh,
      scope: opts.selector ? `Component [${opts.selector}]` : 'Full Page (Unscoped)',
      live_baseline: liveBaselineSummary,
      boundary_breakpoints: boundarySweep,
      timestamp: new Date().toISOString(),
      summary: {
        total_issues: totalIssues,
        total_warnings: totalWarnings,
        verdict: overallVerdict,
        contexts_tested: Object.keys(contextsOut),
        total_page_loads: totalLoads,
      },
      contexts: contextsOut,
    };

    if (opts.auditOut) {
      fs.mkdirSync(path.dirname(opts.auditOut), { recursive: true });
      fs.writeFileSync(opts.auditOut, JSON.stringify(combinedReceipt, null, 2), 'utf8');
    }

    console.log(`[4/4] UI & UX Audit [${overallVerdict}] (issues=${totalIssues}, warnings=${totalWarnings}) -> ${opts.auditOut || 'stdout'}`);
    if (liveBaselineSummary && liveBaselineSummary.checked) {
      console.log(`  [Live Baseline Diff] theme=${liveBaselineSummary.theme_role} (${liveBaselineSummary.theme_id}) | live_console=${liveBaselineSummary.live_console_errors} | matched_pre_existing=${liveBaselineSummary.pre_existing_matched}`);
    }
    for (const [ctxName, ctx] of Object.entries(contextsOut)) {
      const b = ctx.summary.breakdown;
      console.log(`  • ${ctxName} [${ctx.summary.verdict}] | CLS=${ctx.cls} | overflow=${b.horizontal_overflow} broken_img=${b.broken_images} broken_vid=${b.broken_videos || 0} console_err=${b.console_errors} ux_fail=${b.ux_assertion_failures} geo_fail=${b.geometry_failures} (pre_existing=${b.pre_existing_live || 0} warn: touch=${b.undersized_touch_targets} 3p=${b.third_party_network_warnings})`);
      for (const ce of ctx.checks.console_errors || []) console.log(`      [Console Error] ${ce}`);
      for (const pe of ctx.checks.pre_existing_live || []) console.log(`      [Pre-existing on Live] (${pe.category}) ${pe.detail}`);
      for (const ua of ctx.checks.ux_assertions || []) {
        console.log(`      [UX ${ua.verdict}] ${ua.type}: ${ua.reason}`);
      }
      for (const gc of ctx.checks.geometry || []) {
        console.log(`      [GEO ${gc.verdict}] ${gc.type}: ${gc.reason}`);
      }
    }

    if (boundarySweep.length > 0) {
      const ovs = boundarySweep.filter((b) => b.overflow).map((b) => `${b.requested_width}px(${b.scroll_width}px)`);
      const labels = boundarySweep.map((b) => (b.width !== b.requested_width ? `${b.requested_width}[iw=${b.width}]` : `${b.requested_width}`));
      console.log(`  [Boundary Breakpoints] tested=${labels.join(',')} | overflows=${ovs.length ? ovs.join(', ') : '0'}`);
    }
    const totalSec = ((Date.now() - tStart) / 1000).toFixed(2);
    console.log(`=== ${dualFresh ? 'DUAL-FRESH' : 'SINGLE-LOAD'} CHECK-UI COMPLETE in ${totalSec}s (${totalLoads} page load(s)) ===`);
    if (totalIssues > 0) process.exitCode = 1;
  } finally {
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
