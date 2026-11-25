#!/usr/bin/env node
// ==============================================================================
// extract_reference_styles.js - Canonical Reference DNA Extractor
// Part of process-task skill (Antigravity Customization)
// Usage: ./scripts/visual/extract_reference_styles.js <URL> <CSS_SELECTOR>
// Example: ./scripts/visual/extract_reference_styles.js "https://store.com/collections/all" ".product-card"
// ==============================================================================

const { openCdpSession } = require('./_cdp_helper');

const rawArgs = process.argv.slice(2);
const valueFlags = new Set(['--cdp', '--repo']);
const positional = [];
for (let i = 0; i < rawArgs.length; i++) {
  if (valueFlags.has(rawArgs[i])) { i++; }
  else if (!rawArgs[i].startsWith('--')) { positional.push(rawArgs[i]); }
}
const url = positional[0];
const selector = positional[1];

if (!url || !selector) {
  console.error("Usage: extract_reference_styles.js <URL> <CSS_SELECTOR> [--repo DIR] [--cdp URL_OR_PORT]");
  console.error("Example: ./scripts/visual/extract_reference_styles.js 'https://store.com/plp' '.product-card'");
  process.exit(1);
}

async function main() {
  const session = await openCdpSession({ argv: rawArgs });
  const { send } = session;

  try {
    await send('Page.enable');
    await send('Page.navigate', { url });
    // Wait 2.5s for dynamic content / fonts to settle
    await new Promise(r => setTimeout(r, 2500));

    const evalRes = await send('Runtime.evaluate', {
      expression: `
        (() => {
          const el = document.querySelector(${JSON.stringify(selector)});
          if (!el) return { error: "Element not found for selector: " + ${JSON.stringify(selector)} };
          const s = window.getComputedStyle(el);
          return {
            selector: ${JSON.stringify(selector)},
            tagName: el.tagName.toLowerCase(),
            typography: {
              fontFamily: s.fontFamily,
              fontSize: s.fontSize,
              fontWeight: s.fontWeight,
              lineHeight: s.lineHeight,
              letterSpacing: s.letterSpacing,
              color: s.color,
              textTransform: s.textTransform
            },
            boxModel: {
              padding: s.padding,
              margin: s.margin,
              gap: s.gap,
              width: s.width,
              maxWidth: s.maxWidth,
              height: s.height
            },
            visual: {
              backgroundColor: s.backgroundColor,
              borderColor: s.borderColor,
              borderWidth: s.borderWidth,
              borderRadius: s.borderRadius,
              boxShadow: s.boxShadow
            },
            layout: {
              display: s.display,
              flexDirection: s.flexDirection,
              aspectRatio: s.aspectRatio,
              objectFit: s.objectFit
            }
          };
        })()
      `,
      returnByValue: true
    });

    const result = evalRes.result.value;
    if (result.error) {
      console.error("ERROR:", result.error);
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
