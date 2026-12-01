#!/usr/bin/env node
// ==============================================================================
// extract_reference_styles.js - Canonical Reference DNA Extractor
// Part of process-task skill (Antigravity Customization)
// Usage:
//   1. DNA Extract: ./scripts/visual/extract_reference_styles.js <URL> <CSS_SELECTOR>
//   2. Oracle Diff: ./scripts/visual/extract_reference_styles.js <ORACLE_URL> "<SEL1,SEL2>" --compare-url <DEV_URL> [--breakpoints 390,1440] [--tol-px 2] [--output receipt.json]
// ==============================================================================

const fs = require('fs');
const path = require('path');
const { openCdpSession, navigateAndWait } = require('./_cdp_helper');

const rawArgs = process.argv.slice(2);
const valueFlags = new Set(['--cdp', '--repo', '--compare-url', '--breakpoints', '--tol-px', '--output', '--viewport']);
const opts = { compareUrl: null, breakpoints: [1440], tolPx: 2, output: null };
const positional = [];
for (let i = 0; i < rawArgs.length; i++) {
  const a = rawArgs[i];
  if (a === '--help' || a === '-h') {
    console.log('Usage: extract_reference_styles.js <URL> <SELECTOR[,SEL2]> [--compare-url <DEV_URL>] [--breakpoints 390,1440] [--tol-px 2] [--output <file>]');
    process.exit(0);
  }
  if (a === '--compare-url' && rawArgs[i + 1]) opts.compareUrl = rawArgs[++i];
  else if (a === '--breakpoints' && rawArgs[i + 1]) opts.breakpoints = rawArgs[++i].split(',').map((x) => parseInt(x.trim(), 10)).filter((n) => n > 0);
  else if (a === '--viewport' && rawArgs[i + 1]) opts.breakpoints = [parseInt(rawArgs[++i], 10) || 1440];
  else if (a === '--tol-px' && rawArgs[i + 1]) opts.tolPx = Math.max(0, parseFloat(rawArgs[++i]) || 2);
  else if (a === '--output' && rawArgs[i + 1]) opts.output = rawArgs[++i];
  else if (valueFlags.has(a)) { i++; }
  else if (!a.startsWith('--')) { positional.push(a); }
}
const url = positional[0];
const selector = positional[1];

if (!url || !selector) {
  console.error("Usage: extract_reference_styles.js <URL> <CSS_SELECTOR[,SEL2]> [--compare-url DEV_URL] [--breakpoints 390,1440] [--output receipt.json]");
  process.exit(1);
}

function normFont(ff) {
  return String(ff || '').split(',')[0].replace(/["']/g, '').trim().toLowerCase();
}

function parsePx(v) {
  const m = String(v || '').match(/^(-?[0-9.]+)px$/);
  return m ? parseFloat(m[1]) : null;
}

function countGridCols(gtc) {
  const s = String(gtc || '').trim();
  if (!s || s === 'none') return 0;
  return s.split(/\s+/).filter(Boolean).length;
}

async function extractTokensForSelectors(send, selectors) {
  const evalRes = await send('Runtime.evaluate', {
    expression: `(() => {
      const sels = ${JSON.stringify(selectors)};
      const out = {};
      for (const sel of sels) {
        const el = document.querySelector(sel);
        if (!el) { out[sel] = { error: "Element not found: " + sel }; continue; }
        const s = window.getComputedStyle(el);
        const r = el.getBoundingClientRect();
        out[sel] = {
          selector: sel,
          tagName: el.tagName.toLowerCase(),
          typography: { fontFamily: s.fontFamily, fontSize: s.fontSize, fontWeight: s.fontWeight, lineHeight: s.lineHeight, letterSpacing: s.letterSpacing, color: s.color, textTransform: s.textTransform },
          boxModel: { padding: s.padding, margin: s.margin, gap: s.gap, width: Math.round(r.width) + 'px', maxWidth: s.maxWidth, height: Math.round(r.height) + 'px' },
          visual: { backgroundColor: s.backgroundColor, borderColor: s.borderColor, borderWidth: s.borderWidth, borderRadius: s.borderRadius, boxShadow: s.boxShadow },
          layout: { display: s.display, flexDirection: s.flexDirection, gridTemplateColumns: s.gridTemplateColumns, aspectRatio: s.aspectRatio, objectFit: s.objectFit }
        };
      }
      return out;
    })()`,
    returnByValue: true,
  });
  return (evalRes && evalRes.result && evalRes.result.value) || {};
}

function diffTokenPairs(oracleObj, devObj, sel, vp, tolPx) {
  const diffs = [];
  if (oracleObj?.error) { diffs.push({ viewport: vp, selector: sel, token: 'selector', oracle: oracleObj.error, dev: 'N/A' }); return diffs; }
  if (devObj?.error) { diffs.push({ viewport: vp, selector: sel, token: 'selector', oracle: 'present', dev: devObj.error }); return diffs; }

  const checks = [
    ['fontFamily', normFont(oracleObj.typography.fontFamily), normFont(devObj.typography.fontFamily), 'exact'],
    ['fontSize', oracleObj.typography.fontSize, devObj.typography.fontSize, 'px', tolPx],
    ['fontWeight', oracleObj.typography.fontWeight, devObj.typography.fontWeight, 'exact'],
    ['color', oracleObj.typography.color, devObj.typography.color, 'exact'],
    ['backgroundColor', oracleObj.visual.backgroundColor, devObj.visual.backgroundColor, 'exact'],
    ['borderRadius', oracleObj.visual.borderRadius, devObj.visual.borderRadius, 'px', tolPx],
    ['height', oracleObj.boxModel.height, devObj.boxModel.height, 'px', Math.max(6, tolPx * 3)],
    ['maxWidth', oracleObj.boxModel.maxWidth, devObj.boxModel.maxWidth, 'px', Math.max(4, tolPx * 2)],
    ['display', oracleObj.layout.display, devObj.layout.display, 'exact'],
    ['gridColumns', countGridCols(oracleObj.layout.gridTemplateColumns), countGridCols(devObj.layout.gridTemplateColumns), 'exact'],
  ];

  for (const [name, ov, dv, kind, tol] of checks) {
    if (kind === 'px') {
      const op = parsePx(ov);
      const dp = parsePx(dv);
      if (op !== null && dp !== null) {
        if (Math.abs(op - dp) > tol) diffs.push({ viewport: vp, selector: sel, token: name, oracle: ov, dev: dv, delta_px: +(dp - op).toFixed(1) });
      } else if (ov !== dv) {
        diffs.push({ viewport: vp, selector: sel, token: name, oracle: ov, dev: dv });
      }
    } else if (ov !== dv) {
      diffs.push({ viewport: vp, selector: sel, token: name, oracle: ov, dev: dv });
    }
  }
  return diffs;
}

async function main() {
  const session = await openCdpSession({ argv: rawArgs });
  const { send, onEvent, setViewport } = session;

  try {
    await send('Page.enable');

    // Mode 2: Design-Oracle vs Dev Computed-Token Parity Diff
    if (opts.compareUrl) {
      const selectors = selector.split(',').map((s) => s.trim()).filter(Boolean);
      const allDiffs = [];
      const snapshots = {};
      for (const vp of opts.breakpoints) {
        const h = vp <= 430 ? 844 : 900;
        await setViewport(vp, h, vp <= 430 ? 2 : 1, vp <= 768);
        await navigateAndWait(send, onEvent, url, { timeoutMs: 12000, settleMs: 800 });
        const oracleTokens = await extractTokensForSelectors(send, selectors);

        await navigateAndWait(send, onEvent, opts.compareUrl, { timeoutMs: 12000, settleMs: 800 });
        const devTokens = await extractTokensForSelectors(send, selectors);

        snapshots[`vp_${vp}`] = { oracle: oracleTokens, dev: devTokens };
        for (const sel of selectors) {
          allDiffs.push(...diffTokenPairs(oracleTokens[sel], devTokens[sel], sel, vp, opts.tolPx));
        }
      }
      const verdict = allDiffs.length === 0 ? 'PASS' : 'FAIL';
      const report = {
        timestamp: new Date().toISOString(),
        oracle_url: url,
        dev_url: opts.compareUrl,
        selectors,
        breakpoints: opts.breakpoints,
        verdict,
        mismatch_count: allDiffs.length,
        mismatches: allDiffs,
        snapshots,
      };
      if (opts.output) {
        fs.mkdirSync(path.dirname(opts.output), { recursive: true });
        fs.writeFileSync(opts.output, JSON.stringify(report, null, 2), 'utf8');
      }
      console.log(`=== DESIGN-ORACLE TOKEN PARITY DIFF [${verdict}] (${allDiffs.length} mismatch(es) across ${selectors.length} selector(s) x ${opts.breakpoints.length} viewport(s)) ===`);
      for (const d of allDiffs) {
        console.log(`  [FAIL] [${d.viewport}px] ${d.selector} -> ${d.token}: oracle=${JSON.stringify(d.oracle)} vs dev=${JSON.stringify(d.dev)}`);
      }
      if (allDiffs.length > 0) process.exitCode = 1;
      return;
    }

    // Mode 1: Single-URL Canonical Reference DNA Extraction (backward compatible)
    await navigateAndWait(send, onEvent, url, { timeoutMs: 12000, settleMs: 1000 });
    const extracted = await extractTokensForSelectors(send, [selector]);
    const result = extracted[selector];
    if (!result || result.error) {
      console.error("ERROR:", result ? result.error : "Extraction failed");
      process.exit(2);
    }

    console.log("=== CANONICAL REFERENCE STYLES (DNA) ===");
    console.log(JSON.stringify(result, null, 2));

    console.log("\n=== READY-TO-USE CSS TOKENS ===");
    console.log(`/* Extracted from: ${url} -> ${selector} */`);
    console.log(`${selector} {`);
    console.log(`  font-family: ${result.typography.fontFamily};`);
    console.log(`  font-size: ${result.typography.fontSize};`);
    console.log(`  font-weight: ${result.typography.fontWeight};`);
    console.log(`  line-height: ${result.typography.lineHeight};`);
    if (result.typography.letterSpacing !== 'normal') console.log(`  letter-spacing: ${result.typography.letterSpacing};`);
    console.log(`  color: ${result.typography.color};`);
    if (result.boxModel.padding !== '0px') console.log(`  padding: ${result.boxModel.padding};`);
    if (result.boxModel.gap !== 'normal') console.log(`  gap: ${result.boxModel.gap};`);
    if (result.visual.backgroundColor !== 'rgba(0, 0, 0, 0)') console.log(`  background-color: ${result.visual.backgroundColor};`);
    if (result.visual.borderRadius !== '0px') console.log(`  border-radius: ${result.visual.borderRadius};`);
    if (result.layout.aspectRatio !== 'auto') console.log(`  aspect-ratio: ${result.layout.aspectRatio};`);
    console.log(`}`);
  } finally {
    await session.cleanup();
  }
}

main().catch(err => {
  console.error("Fatal error:", err);
  process.exit(1);
});
