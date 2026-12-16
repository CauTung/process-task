#!/usr/bin/env bash
# ==============================================================================
# capture_responsive_viewports.sh - Automated Responsive Screenshot Capture
# Part of process-task skill (Antigravity Customization)
# Prefers repo-browser-session (.browser/) CDP when present so authenticated
# or preview-cookie sessions work seamlessly; falls back to headless Chrome.
# Usage: ./scripts/visual/capture_responsive_viewports.sh <URL> <OUTPUT_DIR> [ROUND] [AC_ID] [PRESET_GROUP] [--repo DIR] [--cdp URL]
# ==============================================================================

set -euo pipefail

if [ $# -lt 2 ]; then
    echo "Usage: $0 <URL> <OUTPUT_DIR> [ROUND_PREFIX] [AC_ID] [PRESET_GROUP] [--repo DIR] [--cdp URL]"
    echo "Example: $0 'https://example.com' 'tasks/TASK-1/evidence/screenshots' 'r1' 'ac1' 'standard'"
    exit 1
fi

POSITIONAL=()
REPO_DIR="."
CDP_URL=""
while [ $# -gt 0 ]; do
    case "$1" in
        --repo) REPO_DIR="${2:-.}"; shift 2 ;;
        --cdp) CDP_URL="${2:-}"; shift 2 ;;
        *) POSITIONAL+=("$1"); shift ;;
    esac
done

URL="${POSITIONAL[0]}"
OUT_DIR="${POSITIONAL[1]}"
ROUND="${POSITIONAL[2]:-r1}"
AC_ID="${POSITIONAL[3]:-ui}"
PRESET_GROUP="${POSITIONAL[4]:-standard}"

mkdir -p "$OUT_DIR"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PRESET_FILE="$SCRIPT_DIR/../../presets/responsive_viewports.json"

# Read viewports from preset JSON if available, otherwise use built-in fallbacks
TARGET_VIEWPORTS=()
if [ -f "$PRESET_FILE" ] && command -v python3 >/dev/null 2>&1; then
    while IFS= read -r line; do
        [ -n "$line" ] && TARGET_VIEWPORTS+=("$line")
    done < <(python3 -c "
import json
with open('$PRESET_FILE') as f:
    data = json.load(f)
group = data.get('groups', {}).get('$PRESET_GROUP', data.get('groups', {}).get('standard', []))
for k in group:
    vp = data.get('viewports', {}).get(k, {})
    if vp:
        print(f\"{k}|{vp.get('width', 375)},{vp.get('height', 667)}\")
")
fi

if [ ${#TARGET_VIEWPORTS[@]} -eq 0 ]; then
    TARGET_VIEWPORTS=(
        "mobile_compact|375,667"
        "mobile_large|430,932"
        "tablet_portrait|768,1024"
        "desktop_fhd|1440,900"
    )
fi

echo "Capturing ${#TARGET_VIEWPORTS[@]} responsive viewports for: $URL (Preset: $PRESET_GROUP)"
echo "Destination: $OUT_DIR (Prefix: ${ROUND}_${AC_ID})"

# Prefer CDP capture via _cdp_helper.js whenever Node is available (uses .browser/, --cdp, or ephemeral headless)
USE_CDP=false
if command -v node >/dev/null 2>&1; then
    USE_CDP=true
fi

if [ "$USE_CDP" = true ]; then
    VIEWPORTS_CSV=$(IFS=";"; echo "${TARGET_VIEWPORTS[*]}")
    node - "$SCRIPT_DIR/_cdp_helper.js" "$URL" "$OUT_DIR" "$ROUND" "$AC_ID" "$VIEWPORTS_CSV" "$REPO_DIR" "$CDP_URL" <<'NODE_EOF'
const fs = require('fs');
const path = require('path');
const [helperPath, url, outDir, round, acId, viewportsCsv, repoDir, cdpArg] = process.argv.slice(2);
const { openCdpSession, dismissObstructions, navigateAndWait } = require(helperPath);

(async () => {
  const session = await openCdpSession({ repoDir, cdp: cdpArg || undefined });
  const { send, onEvent, setViewport } = session;
  console.log(`  [CDP] Attached via ${session.source}`);
  try {
    await send('Page.enable');
    await send('Runtime.enable');
    await navigateAndWait(send, onEvent, url, { timeoutMs: 10000, settleMs: 800 });
    await dismissObstructions(send);

    for (const entry of viewportsCsv.split(';').filter(Boolean)) {
      const [vpName, dim] = entry.split('|');
      const [w, h] = dim.split(',').map(n => parseInt(n, 10));
      const outFile = path.join(outDir, `${round}_${acId}_${vpName}.png`);
      await setViewport(w, h, w <= 430 ? 2 : 1, w <= 768);
      await new Promise(r => setTimeout(r, 450));
      const shot = await send('Page.captureScreenshot', { format: 'png' });
      fs.writeFileSync(outFile, Buffer.from(shot.data, 'base64'));
      console.log(`  [OK] ${vpName} (${dim}) -> ${outFile}`);
    }
  } finally {
    if (session.isPersistent) {
      try { await send('Emulation.clearDeviceMetricsOverride'); } catch (_) {}
    }
    await session.cleanup();
  }
})().catch(err => {
  console.error('CDP capture failed:', err.message || err);
  process.exit(1);
});
NODE_EOF
    echo "Screenshot sweep complete."
    exit 0
fi

CHROME_BIN=$(which google-chrome-stable || which google-chrome || which chromium || echo "")
if [ -z "$CHROME_BIN" ]; then
    echo "Error: google-chrome not found in PATH." >&2
    exit 1
fi

for entry in "${TARGET_VIEWPORTS[@]}"; do
    vp_name="${entry%%|*}"
    dim="${entry##*|}"
    out_file="$OUT_DIR/${ROUND}_${AC_ID}_${vp_name}.png"

    "$CHROME_BIN" --headless=new \
        --window-size="$dim" \
        --hide-scrollbars \
        --virtual-time-budget=3500 \
        --screenshot="$out_file" \
        "$URL" >/dev/null 2>&1 || {
            echo "Warning: Failed capturing $vp_name ($dim)" >&2
            continue
        }
    echo "  [OK] $vp_name ($dim) -> $out_file"
done

echo "Screenshot sweep complete."
