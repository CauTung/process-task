#!/usr/bin/env node
// ==============================================================================
// sanitize_browser_session.js - Automated Clean Session & Zero-Ghost-Theme Resetter
// Part of process-task skill (Antigravity Customization)
// Usage: ./scripts/visual/sanitize_browser_session.js <URL> [OPTIONS]
// Example: ./scripts/visual/sanitize_browser_session.js "https://store.com" --mode live --clear-storage --screenshot clean.png
// ==============================================================================

const fs = require('fs');
const { openCdpSession } = require('./_cdp_helper');

const args = process.argv.slice(2);
if (args.length === 0 || args[0].startsWith('--')) {
  console.error("Usage: sanitize_browser_session.js <URL> [--mode live|preview] [--theme-id <ID>] [--clear-storage] [--dismiss-overlays] [--screenshot <FILE>]");
  process.exit(1);
}

const targetUrl = args[0];
let mode = 'live';
let expectedThemeId = null;
let clearStorage = false;
let dismissOverlays = true;
let screenshotPath = null;
let width = 375;
let height = 667;

for (let i = 1; i < args.length; i++) {
  if (args[i] === '--mode' && args[i + 1]) mode = args[++i].toLowerCase();
  else if (args[i] === '--theme-id' && args[i + 1]) expectedThemeId = args[++i];
  else if (args[i] === '--clear-storage') clearStorage = true;
  else if (args[i] === '--no-dismiss') dismissOverlays = false;
  else if (args[i] === '--screenshot' && args[i + 1]) screenshotPath = args[++i];
  else if (args[i] === '--width' && args[i + 1]) width = parseInt(args[++i], 10);
  else if (args[i] === '--height' && args[i + 1]) height = parseInt(args[++i], 10);
}

async function main() {
  const session = await openCdpSession({ argv: args, width, height });
  const { send, setViewport } = session;

  try {
    await send('Network.enable');
    await send('Page.enable');
    await send('Runtime.enable');
    await setViewport(width, height, width <= 430 ? 2 : 1, width <= 768);

    if (clearStorage) {
      console.log("[Sanitizer] Clearing browser cookies, origin storage & session tokens...");
      await send('Network.clearBrowserCookies');
      await send('Storage.clearDataForOrigin', {
        origin: new URL(targetUrl).origin,
        storageTypes: 'all'
      });
    }

    console.log(`[Navigation] Loading ${targetUrl} (Mode: ${mode.toUpperCase()})...`);
    await send('Page.navigate', { url: targetUrl });
    await new Promise(r => setTimeout(r, 3000));

    // Runtime Environment & Ghost-Theme Check
    const envCheck = await send('Runtime.evaluate', {
      expression: `
        (() => {
          const shopifyTheme = window.Shopify && window.Shopify.theme ? window.Shopify.theme : null;
          const cookies = document.cookie || '';
          const hasPreviewCookie = /preview_theme_id/i.test(cookies) || /preview_theme/i.test(cookies);
          const previewBarEl = document.querySelector('#PBarNextFrameWrapper, #admin-bar-iframe, iframe[src*="preview_bar"]');

          return {
            platform: window.Shopify ? 'Shopify' : (window.stencilBootstrap ? 'BigCommerce Stencil' : 'Generic'),
            shopifyTheme: shopifyTheme,
            cookiesDetected: cookies.length > 0,
            hasPreviewCookie: hasPreviewCookie,
            previewBarPresent: Boolean(previewBarEl),
            locationHref: window.location.href
          };
        })()
      `,
      returnByValue: true
    });

    const env = envCheck.result.value;
    let isDirtyGhostTheme = false;
    let errorReason = null;

    if (mode === 'live') {
      if (env.hasPreviewCookie) {
        isDirtyGhostTheme = true;
        errorReason = "DIRTY_SESSION_PREVIEW_COOKIE_DETECTED: Browser contains `preview_theme_id` cookie while testing Live!";
      } else if (env.shopifyTheme && env.shopifyTheme.role === 'unpublished') {
        isDirtyGhostTheme = true;
        errorReason = `DIRTY_SESSION_PREVIEW_COOKIE_DETECTED: Active Shopify theme role is 'unpublished' (ID: ${env.shopifyTheme.id}), not Live 'main'!`;
      }
    } else if (mode === 'preview' && expectedThemeId && env.shopifyTheme) {
      if (String(env.shopifyTheme.id) !== String(expectedThemeId)) {
        isDirtyGhostTheme = true;
        errorReason = `PREVIEW_THEME_MISMATCH: Expected preview theme ${expectedThemeId}, but active theme is ${env.shopifyTheme.id}!`;
      }
    }

    if (isDirtyGhostTheme) {
      console.error(`\n[FATAL ERROR] ${errorReason}`);
      console.error("Rule 2 Iron Law Violated: Live testing must run on genuine Production theme without preview cookies.");
      process.exitCode = 1;
      return;
    }

    console.log(`[Verified Environment] Source: ${session.source} | Platform: ${env.platform} | Theme Role: ${env.shopifyTheme?.role || 'N/A'} (ID: ${env.shopifyTheme?.id || 'N/A'})`);

    // Dismiss Overlays (Zero-Obstruction Law)
    if (dismissOverlays) {
      console.log("[Zero-Obstruction] Dismissing preview bars, cookie banners and newsletter overlays...");
      await send('Runtime.evaluate', {
        expression: `
          (() => {
            // Remove Shopify preview bar
            const pbar = document.querySelector('#PBarNextFrameWrapper, #admin-bar-iframe, iframe[src*="preview_bar"]');
            if (pbar) pbar.remove();

            // Dismiss common modals & backdrops
            const popups = document.querySelectorAll('.modal, .popup, .newsletter-popup, [id*="klaviyo"], [class*="privy"], .cc-banner, #onetrust-banner-sdk');
            popups.forEach(p => {
              p.style.display = 'none';
              p.style.visibility = 'hidden';
            });

            // Re-enable document scroll if modal froze it
            document.body.style.overflow = 'auto';
            document.documentElement.style.overflow = 'auto';
          })()
        `
      });
      await new Promise(r => setTimeout(r, 500));
    }

    // Capture clean screenshot if requested
    if (screenshotPath) {
      console.log(`[Capture] Saving sanitized screenshot to: ${screenshotPath}`);
      const shotRes = await send('Page.captureScreenshot', { format: 'png' });
      fs.writeFileSync(screenshotPath, Buffer.from(shotRes.data, 'base64'));
      console.log("[OK] Screenshot captured cleanly with zero obstruction.");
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
