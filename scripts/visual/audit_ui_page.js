#!/usr/bin/env node
// ==============================================================================
// audit_ui_page.js - Automated Aesthetic & Glaring Defect Scanner
// Part of process-task skill (Antigravity Customization)
// Usage: ./scripts/visual/audit_ui_page.js <URL> [PRESET_OR_WIDTH=mobile_compact|375] [HEIGHT] [OUTPUT_JSON]
// Example: ./scripts/visual/audit_ui_page.js "https://example.com" 375
//          ./scripts/visual/audit_ui_page.js "https://example.com" mobile_compact
//          ./scripts/visual/audit_ui_page.js "https://example.com" 1440
// ==============================================================================

const fs = require('fs');
const path = require('path');
const { openCdpSession, getArgFrom, dismissObstructions, classifyErrorSource, extractExceptionUrl, navigateAndWait } = require('./_cdp_helper');

const rawArgs = process.argv.slice(2);
const targetSelector = getArgFrom(rawArgs, '--selector') || getArgFrom(rawArgs, '--scope') || null;
const explicitOutput = getArgFrom(rawArgs, '--output') || null;
const dismissOverlays = rawArgs.includes('--dismiss-overlays');
const strictA11y = rawArgs.includes('--strict-a11y');
const strictConsole = rawArgs.includes('--strict-console');

const valueFlags = new Set(['--selector', '--scope', '--output', '--cdp', '--repo']);
const positionalArgs = [];
for (let i = 0; i < rawArgs.length; i++) {
  if (valueFlags.has(rawArgs[i])) {
    i++;
  } else if (!rawArgs[i].startsWith('--')) {
    positionalArgs.push(rawArgs[i]);
  }
}

const url = positionalArgs[0];
const rawViewportArg = positionalArgs[1] || 'mobile_compact';
const explicitHeightArg = positionalArgs[2] && !isNaN(parseInt(positionalArgs[2], 10)) ? parseInt(positionalArgs[2], 10) : null;
const outputFile = explicitOutput || (explicitHeightArg ? positionalArgs[4] : positionalArgs[3]) || null;

if (!url) {
  console.error("Usage: audit_ui_page.js <URL> [PRESET_OR_WIDTH=mobile_compact|375] [HEIGHT] [OUTPUT_JSON] [--selector CSS_SELECTOR]");
  console.error("Example: audit_ui_page.js 'https://example.com' 375 --selector '.product-form'");
  console.error("         audit_ui_page.js 'https://example.com' mobile_compact --selector 'cart-drawer'");
  process.exit(1);
}

// 1. Load presets from presets/responsive_viewports.json
let presets = null;
const presetsPath = path.resolve(__dirname, '../../presets/responsive_viewports.json');
if (fs.existsSync(presetsPath)) {
  try {
    presets = JSON.parse(fs.readFileSync(presetsPath, 'utf8'));
  } catch (err) {
    // Fall back to built-in presets
  }
}

// Resolve dimensions
let width = 375;
let height = 667;
let dpr = 2;

if (presets && presets.viewports) {
  if (presets.viewports[rawViewportArg]) {
    const vp = presets.viewports[rawViewportArg];
    width = vp.width;
    height = vp.height;
    dpr = vp.deviceScaleFactor || 1;
  } else if (!isNaN(parseInt(rawViewportArg, 10))) {
    const parsedWidth = parseInt(rawViewportArg, 10);
    const match = Object.values(presets.viewports).find(v => v.width === parsedWidth);
    if (match) {
      width = match.width;
      height = match.height;
      dpr = match.deviceScaleFactor || 1;
    } else {
      width = parsedWidth;
      height = parsedWidth <= 430 ? 667 : (parsedWidth <= 1024 ? 1024 : 900);
      dpr = parsedWidth <= 430 ? 2 : 1;
    }
  }
} else {
  width = isNaN(parseInt(rawViewportArg, 10)) ? 375 : parseInt(rawViewportArg, 10);
  height = width <= 430 ? 667 : (width <= 1024 ? 1024 : 900);
}

if (explicitHeightArg) {
  height = explicitHeightArg;
}

// 2. Load thresholds configuration
let config = {
  thresholds: {
    image_aspect_ratio_distortion_tolerance: 0.15,
    minimum_touch_target_size_px: 44,
    maximum_horizontal_overflow_px: 0,
    network_idle_timeout_ms: 2500
  }
};

const configPath = path.resolve(__dirname, '../../config/default_thresholds.json');
if (fs.existsSync(configPath)) {
  try {
    const loaded = JSON.parse(fs.readFileSync(configPath, 'utf8'));
    if (loaded.thresholds) {
      config.thresholds = Object.assign(config.thresholds, loaded.thresholds);
    }
  } catch (err) {
    // Fall back to built-in defaults
  }
}

async function main() {
  const session = await openCdpSession({ argv: rawArgs, width, height });
  const { send, onEvent, setViewport } = session;

  try {
    const consoleMessages = [];
    const thirdPartyWarnings = [];
    onEvent((msg) => {
      if (msg.method === 'Runtime.exceptionThrown') {
        const details = msg.params?.exceptionDetails;
        const desc = details?.exception?.description || details?.text || 'Uncaught JS exception';
        const firstLine = String(desc).split('\n')[0];
        const scriptUrl = extractExceptionUrl(details);
        const formatted = scriptUrl ? `${firstLine} (${scriptUrl.substring(0, 120)})` : firstLine;
        if (scriptUrl && classifyErrorSource(scriptUrl, url) === 'third-party') {
          thirdPartyWarnings.push(formatted);
        } else {
          consoleMessages.push(formatted);
        }
        return;
      }
      if (msg.method === 'Log.entryAdded' && msg.params?.entry?.level === 'error') {
        const entry = msg.params.entry;
        const entryUrl = entry.url || '';
        if (entryUrl.endsWith('/favicon.ico')) return;
        const formatted = entryUrl ? `${entry.text} (${entryUrl.substring(0, 120)})` : entry.text;
        const textUrls = String(entry.text || '').match(/https?:\/\/[^\s'"`)]+/g) || [];
        const isThirdParty =
          (entryUrl && classifyErrorSource(entryUrl, url) === 'third-party') ||
          (entry.source === 'security' && textUrls.some((u) => classifyErrorSource(u, url) === 'third-party'));
        if ((entry.source === 'network' || entry.source === 'security') && isThirdParty) {
          thirdPartyWarnings.push(formatted);
        } else {
          consoleMessages.push(formatted);
        }
      }
      if (msg.method === 'Runtime.consoleAPICalled' && msg.params?.type === 'error') {
        consoleMessages.push(msg.params.args.map(a => a.value || a.description).join(' '));
      }
    });

    await send('Log.enable');
    await send('Runtime.enable');
    await send('Page.enable');
    await setViewport(width, height, dpr, width <= 768);
    await navigateAndWait(send, onEvent, url, {
      timeoutMs: 10000,
      settleMs: Math.min(config.thresholds.network_idle_timeout_ms || 1200, 1500)
    });

    if (dismissOverlays) {
      await dismissObstructions(send);
    }

    const evalScript = `
      (() => {
        const distortionTolerance = ${config.thresholds.image_aspect_ratio_distortion_tolerance};
        const minTouchPx = ${config.thresholds.minimum_touch_target_size_px};
        const targetSel = ${JSON.stringify(targetSelector)};

        let scopeRoot = document.body;
        if (targetSel) {
          scopeRoot = document.querySelector(targetSel);
          if (!scopeRoot) {
            return {
              error: "Scope selector not found on page: " + targetSel,
              scope_selector: targetSel,
              viewport: { width: window.innerWidth, height: window.innerHeight, dpr: window.devicePixelRatio || 1 },
              horizontal_overflow: { detected: false, scroll_width: 0, client_width: 0, offending_elements: [] },
              broken_images: [],
              distorted_images: [],
              touch_target_violations: []
            };
          }
        }

        // 1. Horizontal Overflow (within component or viewport)
        const scrollWidth = targetSel
          ? scopeRoot.scrollWidth
          : Math.max(document.documentElement.scrollWidth, document.body ? document.body.scrollWidth : 0);
        const clientWidth = targetSel ? scopeRoot.clientWidth : document.documentElement.clientWidth;
        const hasHorizontalOverflow = scrollWidth > clientWidth + 2;
        const overflowingElements = [];
        if (hasHorizontalOverflow) {
          scopeRoot.querySelectorAll('*').forEach(el => {
            const rect = el.getBoundingClientRect();
            const rootRect = targetSel ? scopeRoot.getBoundingClientRect() : { right: clientWidth };
            if (rect.right > rootRect.right + 2) {
              const tag = el.tagName.toLowerCase();
              const cls = el.className ? '.' + String(el.className).trim().split(/\\s+/).slice(0, 2).join('.') : '';
              overflowingElements.push(tag + cls + ' (right: ' + Math.round(rect.right) + 'px)');
            }
          });
        }

        // 2. Broken Images (Scoped to target component)
        const allImages = Array.from(scopeRoot.querySelectorAll('img'));
        const brokenImages = allImages
          .filter(img => img.src && !img.src.startsWith('data:') && img.complete && img.naturalWidth === 0)
          .map(img => {
            const tag = 'img';
            const cls = img.className ? '.' + String(img.className).trim().split(/\\s+/).slice(0, 2).join('.') : '';
            return {
              selector: tag + cls,
              src: img.src.substring(0, 120)
            };
          });

        // 3. Distorted Images (Aspect Ratio Mismatch)
        const distortedImages = allImages
          .filter(img => {
            if (!img.naturalWidth || !img.naturalHeight || img.clientWidth < 40 || img.clientHeight < 40) return false;
            const naturalRatio = img.naturalWidth / img.naturalHeight;
            const renderedRatio = img.clientWidth / img.clientHeight;
            const style = window.getComputedStyle(img);
            if (style.objectFit === 'cover' || style.objectFit === 'contain') return false;
            const divergence = Math.abs(naturalRatio - renderedRatio) / naturalRatio;
            return divergence > distortionTolerance;
          })
          .map(img => {
            const naturalRatio = +(img.naturalWidth / img.naturalHeight).toFixed(3);
            const renderedRatio = +(img.clientWidth / img.clientHeight).toFixed(3);
            const divergence = +((Math.abs(naturalRatio - renderedRatio) / naturalRatio) * 100).toFixed(1);
            const tag = 'img';
            const cls = img.className ? '.' + String(img.className).trim().split(/\\s+/).slice(0, 2).join('.') : '';
            return {
              selector: tag + cls,
              natural_ratio: naturalRatio,
              rendered_ratio: renderedRatio,
              distortion_percent: divergence
            };
          });

        // 4. Undersized Touch Targets on Interactive Elements (Mobile viewports; exempt inline prose links per WCAG 2.5.8)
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
          const interactives = Array.from(scopeRoot.querySelectorAll('button, a, input[type="button"], input[type="submit"]'));
          interactives.forEach(el => {
            if (isInlineProseLink(el)) return;
            const rect = el.getBoundingClientRect();
            // Visible only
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
          viewport: { width: window.innerWidth, height: window.innerHeight, dpr: window.devicePixelRatio || 1 },
          horizontal_overflow: {
            detected: hasHorizontalOverflow,
            scroll_width: scrollWidth,
            client_width: clientWidth,
            offending_elements: overflowingElements.slice(0, 5)
          },
          broken_images: brokenImages,
          distorted_images: distortedImages,
          touch_target_violations: touchViolations.slice(0, 8)
        };
      })()
    `;

    const auditRes = await send('Runtime.evaluate', {
      expression: evalScript,
      returnByValue: true
    });

    const checkResults = auditRes.result.value;
    const scopeError = checkResults.error || null;

    const blockingIssues = (scopeError ? 1 : 0) +
                           (checkResults.horizontal_overflow.detected ? 1 : 0) +
                           checkResults.broken_images.length +
                           checkResults.distorted_images.length +
                           consoleMessages.length +
                           (strictA11y ? checkResults.touch_target_violations.length : 0) +
                           (strictConsole ? thirdPartyWarnings.length : 0);

    const warningCount = (strictA11y ? 0 : checkResults.touch_target_violations.length) +
                         (strictConsole ? 0 : thirdPartyWarnings.length);

    const verdict = blockingIssues > 0 ? "FAIL" : (warningCount > 0 ? "PASS_WITH_WARNINGS" : "PASS");

    const receipt = {
      url: url,
      cdp_source: session.source,
      scope: targetSelector ? `Component [${targetSelector}]` : "Full Page (Unscoped)",
      timestamp: new Date().toISOString(),
      viewport: checkResults.viewport,
      summary: {
        total_issues: blockingIssues,
        total_warnings: warningCount,
        verdict: verdict,
        breakdown: {
          scope_error: scopeError ? 1 : 0,
          horizontal_overflow: checkResults.horizontal_overflow.detected ? 1 : 0,
          distorted_images: checkResults.distorted_images.length,
          broken_images: checkResults.broken_images.length,
          console_errors: consoleMessages.length,
          undersized_touch_targets: checkResults.touch_target_violations.length,
          third_party_network_warnings: thirdPartyWarnings.length
        }
      },
      checks: {
        scope_error: scopeError,
        horizontal_overflow: checkResults.horizontal_overflow,
        distorted_images: checkResults.distorted_images,
        broken_images: checkResults.broken_images,
        console_errors: consoleMessages.slice(0, 5),
        touch_target_violations: checkResults.touch_target_violations,
        third_party_network_warnings: thirdPartyWarnings.slice(0, 5)
      }
    };

    const outputJson = JSON.stringify(receipt, null, 2);
    if (outputFile) {
      fs.writeFileSync(outputFile, outputJson, 'utf8');
      console.log(`Receipt saved to: ${outputFile}`);
    }
    console.log(outputJson);
    if (blockingIssues > 0) {
      process.exitCode = 1;
    }
  } finally {
    if (session.isPersistent) {
      try { await send('Emulation.clearDeviceMetricsOverride'); } catch (_) {}
    }
    await session.cleanup();
  }
}

main().catch(err => {
  console.error("Fatal error:", err);
  process.exit(1);
});
