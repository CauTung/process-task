#!/usr/bin/env node
// ==============================================================================
// assert_runtime_geometry.js - Spatial Geometry & Runtime Defect Assertion Engine
// Part of process-task skill (Antigravity Customization)
// Built on the field principle: code pushed to remote != runtime geometry fixed.
//
// Capabilities:
//   1. Spatial Ordering: Assert Element A renders strictly above/before Element B
//   2. Row Packing (No-Wrap): Assert N items (e.g. 4-across size buttons) share the same top row
//   3. Single-Line Integrity: Assert badges/pills never break into 2 lines
//   4. Viewport In-Bounds: Assert elements are not pushed outside the viewport (e.g. flex wrap traps)
//   5. Dual-Context Cross-Sweep: Assert mobile fixes don't regress desktop layouts
//
// Usage:
//   ./scripts/visual/assert_runtime_geometry.js <URL> [OPTIONS]
//
// Examples:
//   ./scripts/visual/assert_runtime_geometry.js "https://store.example.com/pdp" 375 --order ".copy-block above .video-player"
//   ./scripts/visual/assert_runtime_geometry.js "https://store.example.com/pdp" 375 --nowrap ".size-buttons button" --count 4
//   ./scripts/visual/assert_runtime_geometry.js "https://store.example.com/pdp" 375 --single-line ".promo-badge"
//   ./scripts/visual/assert_runtime_geometry.js "https://store.example.com/pdp" --dual-context --order ".hero-copy above .hero-video"
// ==============================================================================

const { openCdpSession, navigateAndWait } = require('./_cdp_helper');

const rawArgs = process.argv.slice(2);
function getArg(flag) {
  const idx = rawArgs.indexOf(flag);
  return idx !== -1 && idx + 1 < rawArgs.length ? rawArgs[idx + 1] : null;
}
function hasFlag(flag) {
  return rawArgs.includes(flag);
}

const url = rawArgs[0];
if (!url || url.startsWith('--')) {
  console.error("Usage: assert_runtime_geometry.js <URL> [VIEWPORT] [OPTIONS]");
  console.error("Examples:");
  console.error("  assert_runtime_geometry.js 'https://store.example.com' 375 --order '.copy above .video'");
  console.error("  assert_runtime_geometry.js 'https://store.example.com' 375 --nowrap '.size-btn' --count 4");
  console.error("  assert_runtime_geometry.js 'https://store.example.com' 375 --single-line '.badge'");
  console.error("  assert_runtime_geometry.js 'https://store.example.com' --dual-context --order '.copy above .video'");
  process.exit(1);
}

// Parse viewport
let targetViewport = 375;
const secondArg = rawArgs[1];
if (secondArg && !secondArg.startsWith('--')) {
  if (!isNaN(parseInt(secondArg, 10))) {
    targetViewport = parseInt(secondArg, 10);
  } else if (secondArg === 'mobile_compact') targetViewport = 375;
  else if (secondArg === 'desktop_fhd' || secondArg === 'desktop') targetViewport = 1440;
  else if (secondArg === 'tablet_portrait' || secondArg === 'tablet') targetViewport = 768;
}

const orderArg = getArg('--order'); // e.g. ".copy above .video"
const nowrapArg = getArg('--nowrap'); // e.g. ".size-button"
const nowrapCount = parseInt(getArg('--count') || '0', 10);
const singleLineArg = getArg('--single-line');
const visibleInViewportArg = getArg('--visible-in-viewport');
const isDualContext = hasFlag('--dual-context');
const isJson = hasFlag('--json');

async function evaluateViewport(testUrl, width, height) {
  const session = await openCdpSession({ argv: rawArgs, width, height });
  const { send, onEvent, setViewport } = session;

  try {
    await send('Page.enable');
    await setViewport(width, height, width <= 430 ? 3 : 1, width <= 768);

    await navigateAndWait(send, onEvent, testUrl, { timeoutMs: 10000, settleMs: 800 });

    // Execution payload
    const evalScript = `
      (() => {
        const results = {
          viewport: { width: window.innerWidth, height: window.innerHeight },
          checks: []
        };

        // 1. Spatial Ordering Assertion: "selectorA above selectorB"
        const orderSpec = ${JSON.stringify(orderArg)};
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
            const rectA = elA.getBoundingClientRect();
            const rectB = elB.getBoundingClientRect();
            const isAbove = rectA.bottom <= rectB.top + 5; // 5px tolerance
            results.checks.push({
              type: "SPATIAL_ORDER",
              verdict: isAbove ? "PASS" : "FAIL",
              reason: isAbove ? "Element A strictly above Element B" : "Element A (bottom: " + Math.round(rectA.bottom) + "px) overlaps or is below Element B (top: " + Math.round(rectB.top) + "px)",
              metrics: {
                elementA: { selector: selA, top: Math.round(rectA.top), bottom: Math.round(rectA.bottom) },
                elementB: { selector: selB, top: Math.round(rectB.top), bottom: Math.round(rectB.bottom) },
                vertical_gap_px: Math.round(rectB.top - rectA.bottom)
              }
            });
          }
        }

        // 2. Row Packing (No-Wrap) Assertion: e.g. 4 size buttons across on row 1
        const nowrapSelector = ${JSON.stringify(nowrapArg)};
        const expectedCount = ${nowrapCount};
        if (nowrapSelector) {
          const items = Array.from(document.querySelectorAll(nowrapSelector)).filter(el => el.offsetParent !== null);
          if (items.length === 0) {
            results.checks.push({
              type: "ROW_PACKING_NOWRAP",
              verdict: "FAIL",
              reason: "No visible elements matched selector: " + nowrapSelector,
              metrics: { matched_count: 0 }
            });
          } else {
            const checkCount = expectedCount > 0 ? Math.min(expectedCount, items.length) : items.length;
            const targetItems = items.slice(0, checkCount);
            const rects = targetItems.map(el => {
              const r = el.getBoundingClientRect();
              return { top: Math.round(r.top), bottom: Math.round(r.bottom), left: Math.round(r.left), right: Math.round(r.right) };
            });

            // Check if all target items share the same top row (tolerance 3px for sub-pixel borders)
            const firstTop = rects[0].top;
            const wrappedItems = rects.filter((r, idx) => Math.abs(r.top - firstTop) > 3);
            const allInOneRow = wrappedItems.length === 0 && (expectedCount === 0 || items.length >= expectedCount);

            results.checks.push({
              type: "ROW_PACKING_NOWRAP",
              verdict: allInOneRow ? "PASS" : "FAIL",
              reason: allInOneRow
                ? "All " + checkCount + " items cleanly packed on row 1 without wrapping"
                : "Premature row wrapping detected! " + (wrappedItems.length > 0 ? "Items dropped to next row." : "Fewer items than expected " + expectedCount),
              metrics: {
                tested_count: checkCount,
                items_in_row_1: checkCount - wrappedItems.length,
                wrapped_count: wrappedItems.length,
                row_top_px: firstTop,
                items: rects
              }
            });
          }
        }

        // 3. Single-Line Text Integrity (Zero Ugly Line Breaks on Badges/Buttons)
        const singleLineSel = ${JSON.stringify(singleLineArg)};
        if (singleLineSel) {
          const el = document.querySelector(singleLineSel);
          if (!el) {
            results.checks.push({
              type: "SINGLE_LINE_INTEGRITY",
              verdict: "FAIL",
              reason: "Element not found: " + singleLineSel,
              metrics: null
            });
          } else {
            const isSingleLine = el.scrollHeight <= el.clientHeight + 2;
            const computedStyle = window.getComputedStyle(el);
            results.checks.push({
              type: "SINGLE_LINE_INTEGRITY",
              verdict: isSingleLine ? "PASS" : "FAIL",
              reason: isSingleLine ? "Text renders in exactly 1 line without breaking" : "Text broken into multiple lines! (scrollHeight: " + el.scrollHeight + "px > clientHeight: " + el.clientHeight + "px)",
              metrics: {
                selector: singleLineSel,
                scrollHeight: el.scrollHeight,
                clientHeight: el.clientHeight,
                whiteSpace: computedStyle.whiteSpace
              }
            });
          }
        }

        // 4. Viewport In-Bounds (Catches Parent Flex-Wrap Out-Of-Bounds Traps)
        const inBoundsSel = ${JSON.stringify(visibleInViewportArg)};
        if (inBoundsSel) {
          const el = document.querySelector(inBoundsSel);
          if (!el) {
            results.checks.push({
              type: "VIEWPORT_IN_BOUNDS",
              verdict: "FAIL",
              reason: "Element not found: " + inBoundsSel,
              metrics: null
            });
          } else {
            const rect = el.getBoundingClientRect();
            const isWithinBounds = rect.top >= 0 && rect.left >= 0 && rect.right <= window.innerWidth + 2 && rect.top < 1200;
            results.checks.push({
              type: "VIEWPORT_IN_BOUNDS",
              verdict: isWithinBounds ? "PASS" : "FAIL",
              reason: isWithinBounds ? "Element is within immediate viewport bounds" : "Element wrapped or pushed outside visible viewport! (top: " + Math.round(rect.top) + "px, right: " + Math.round(rect.right) + "px)",
              metrics: {
                selector: inBoundsSel,
                top: Math.round(rect.top),
                left: Math.round(rect.left),
                width: Math.round(rect.width),
                height: Math.round(rect.height)
              }
            });
          }
        }

        return results;
      })()
    `;

    const res = await send('Runtime.evaluate', {
      expression: evalScript,
      returnByValue: true
    });

    return res.result.value;
  } finally {
    if (session.isPersistent) {
      try { await send('Emulation.clearDeviceMetricsOverride'); } catch (_) {}
    }
    await session.cleanup();
  }
}

async function main() {
  const viewportsToTest = isDualContext ? [
    { name: "Mobile (375px)", width: 375, height: 812 },
    { name: "Desktop (1440px)", width: 1440, height: 900 }
  ] : [
    { name: `Viewport (${targetViewport}px)`, width: targetViewport, height: targetViewport <= 768 ? 812 : 900 }
  ];

  const overallResults = {
    url: url,
    timestamp: new Date().toISOString(),
    contexts: []
  };

  let allChecksPass = true;

  for (const vp of viewportsToTest) {
    const vpResult = await evaluateViewport(url, vp.width, vp.height);
    vpResult.context_name = vp.name;
    overallResults.contexts.push(vpResult);

    for (const c of vpResult.checks) {
      if (c.verdict === 'FAIL') {
        allChecksPass = false;
      }
    }
  }

  overallResults.overall_verdict = allChecksPass ? "PASS" : "FAIL";

  if (isJson) {
    console.log(JSON.stringify(overallResults, null, 2));
    process.exit(allChecksPass ? 0 : 1);
  }

  console.log(`=== RUNTIME GEOMETRY & BEHAVIORAL AUDIT: [${overallResults.overall_verdict}] ===`);
  console.log(`Target URL : ${url}`);
  console.log(`Sweep Mode : ${isDualContext ? "Dual-Context Cross Sweep (Mobile 375px + Desktop 1440px)" : `Single Viewport (${targetViewport}px)`}\n`);

  for (const ctx of overallResults.contexts) {
    console.log(`-- Context: ${ctx.context_name} (${ctx.viewport.width}x${ctx.viewport.height}) --`);
    if (ctx.checks.length === 0) {
      console.log("  [Warning] No specific geometry assertions provided (--order, --nowrap, --single-line).");
    }
    for (const c of ctx.checks) {
      console.log(`  [${c.verdict}] ${c.type}: ${c.reason}`);
      if (c.metrics && c.verdict === 'FAIL') {
        console.log(`      Metrics: ${JSON.stringify(c.metrics)}`);
      }
    }
    console.log();
  }

  if (allChecksPass) {
    console.log("Ready-to-Paste Section 3 Receipt:");
    const summaryCheck = overallResults.contexts[0].checks[0];
    const checkType = summaryCheck ? summaryCheck.type : "RUNTIME_GEOMETRY";
    console.log(`- [x] Runtime Geometry Assertion: PASS (Context: ${isDualContext ? "Dual-Context 375/1440" : targetViewport + "px"} | Check: ${checkType} | Evidence: Machine DOM Geometry Confirmed)`);
    process.exit(0);
  } else {
    console.log("[!] FAILED: Runtime layout regression or geometry defect detected.");
    console.log("Action Required: Fix CSS cascade / container wrap / layout collision before claiming PASS.");
    process.exit(1);
  }
}

main().catch(err => {
  console.error("Fatal error:", err);
  process.exit(1);
});
