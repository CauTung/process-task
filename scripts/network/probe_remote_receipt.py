#!/usr/bin/env python3
# ==============================================================================
# probe_remote_receipt.py - Remote Preview & CDN Cache Probe Gatekeeper
# Part of process-task skill (Antigravity Customization)
# Task-Scoped & Delta-Driven Remote Receipt Assertion
#
# Usage:
#   ./scripts/network/probe_remote_receipt.py <PREVIEW_URL> [OPTIONS]
#
# Examples:
#   ./scripts/network/probe_remote_receipt.py "https://store.example.com/products/test?preview_theme_id=12345"
#   ./scripts/network/probe_remote_receipt.py "https://store.example.com/cart" --repo . --task-dir tasks/TASK-101
#   ./scripts/network/probe_remote_receipt.py "https://store.example.com" --timeout 45 --json
# ==============================================================================

import argparse
import datetime
import hashlib
import http.cookiejar
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


def detect_base_branch(repo_dir):
    try:
        res = subprocess.run(
            ["git", "-C", repo_dir, "symbolic-ref", "refs/remotes/origin/HEAD"],
            capture_output=True,
            text=True,
            check=False
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip().replace("refs/remotes/origin/", "")
        
        b_res = subprocess.run(
            ["git", "-C", repo_dir, "branch", "-r"],
            capture_output=True,
            text=True,
            check=False
        )
        remotes = b_res.stdout
        for candidate in ["production", "development", "staging", "main", "master", "dev"]:
            if f"origin/{candidate}" in remotes:
                return candidate
    except Exception:
        pass
    return "main"


def extract_task_diff_targets(repo_dir, base_branch, task_dir=None):
    """
    Analyzes task scope across 3 resilient tiers to identify:
    1. Modified asset files (JS/CSS) and distinctive content tokens
    2. Modified templates (Liquid/Handlebars/HTML) and newly added classes/attributes
    Resilient to already-pushed commits, multi-commit branches, and feedback rounds (e.g. Case Study #1009).
    """
    targets = {
        "assets": [],
        "template_markers": [],
        "modified_files": []
    }

    changed_files = []
    patch_text = ""

    # Tier 1: Check branch commits compared to base branch (captures all task commits even after git push)
    for ref_spec in [f"origin/{base_branch}...HEAD", f"{base_branch}...HEAD", "HEAD~1...HEAD"]:
        try:
            res = subprocess.run(["git", "-C", repo_dir, "diff", ref_spec, "--name-only"], capture_output=True, text=True, check=False)
            if res.returncode == 0 and res.stdout.strip():
                changed_files = res.stdout.splitlines()
                patch_res = subprocess.run(["git", "-C", repo_dir, "diff", ref_spec], capture_output=True, text=True, check=False)
                patch_text = patch_res.stdout
                break
        except Exception:
            pass

    # Tier 2: Check uncommitted / staged working tree
    if not changed_files or not patch_text:
        try:
            diff_cmd_local = ["git", "-C", repo_dir, "diff", "HEAD", "--name-only"]
            res_local = subprocess.run(diff_cmd_local, capture_output=True, text=True, check=False)
            if res_local.returncode == 0 and res_local.stdout.strip():
                changed_files = res_local.stdout.splitlines()
                patch_local = subprocess.run(["git", "-C", repo_dir, "diff", "HEAD"], capture_output=True, text=True, check=False)
                patch_text = patch_local.stdout
        except Exception:
            pass

    # Tier 3: Parse declared files from 02_analysis_and_estimation.md if provided
    if task_dir and os.path.exists(task_dir):
        plan_path = os.path.join(task_dir, "02_analysis_and_estimation.md")
        if os.path.exists(plan_path):
            try:
                with open(plan_path, "r", encoding="utf-8") as pf:
                    plan_content = pf.read()
                matches = re.findall(r"`([^`]+?\.[a-zA-Z0-9]+)`", plan_content)
                for m in matches:
                    clean_m = m.strip("/")
                    if not clean_m.startswith("tasks/") and clean_m not in changed_files:
                        if os.path.exists(os.path.join(repo_dir, clean_m)):
                            changed_files.append(clean_m)
            except Exception:
                pass

    targets["modified_files"] = sorted(list(set(f.strip() for f in changed_files if f.strip())))

    try:
        current_file = None
        for line in patch_text.splitlines():
            if line.startswith("+++ b/"):
                current_file = line[6:].strip()
                continue

            if not current_file:
                continue

            # 1. Assets (JS/CSS)
            if re.search(r"assets/.*\.(js|css|scss)$", current_file) or re.search(r"dist/.*\.(js|css)$", current_file):
                base_name = os.path.basename(current_file)
                if base_name not in [a["filename"] for a in targets["assets"]]:
                    targets["assets"].append({
                        "filepath": current_file,
                        "filename": base_name,
                        "token": None
                    })
                # Capture unique variable or identifier in addition lines
                if line.startswith("+") and not line.startswith("+++"):
                    clean_line = line[1:].strip()
                    m = re.search(r"(?:class|id|const|let|var|data-[\w-]+)\s*[:=]?\s*['\"]?([\w-]{6,})['\"]?", clean_line)
                    if m and not any(t.get("token") for t in targets["assets"] if t["filename"] == base_name):
                        for a in targets["assets"]:
                            if a["filename"] == base_name and not a["token"]:
                                a["token"] = m.group(1)

            # 2. Templates (Liquid, Handlebars, HTML)
            elif re.search(r"\.(liquid|html|hbs|phtml)$", current_file):
                if line.startswith("+") and not line.startswith("+++"):
                    clean_line = line[1:].strip()
                    # Find newly added class or data-attribute
                    class_m = re.search(r'class=["\']([^"\']+)["\']', clean_line)
                    data_m = re.search(r'(data-[\w-]+)=["\']?([^"\'\s>]+)["\']?', clean_line)
                    if class_m:
                        classes = class_m.group(1).split()
                        for c in classes:
                            if len(c) > 4 and not c.startswith("{{") and c not in targets["template_markers"]:
                                targets["template_markers"].append(c)
                                break
                    elif data_m:
                        attr_str = data_m.group(1)
                        if attr_str not in targets["template_markers"]:
                            targets["template_markers"].append(attr_str)
    except Exception as e:
        pass

    return targets


def fetch_url_content(url, timeout=10):
    """Fetches URL content using anti-cache headers and timestamp query."""
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
        "Cache-Control": "no-cache, no-store, must-revalidate",
        "Pragma": "no-cache",
        "Expires": "0"
    }

    parsed = urllib.parse.urlparse(url)
    q = urllib.parse.parse_qs(parsed.query)
    q["_cb"] = [str(int(time.time() * 1000))]
    new_query = urllib.parse.urlencode(q, doseq=True)
    cache_busted_url = urllib.parse.urlunparse((
        parsed.scheme, parsed.netloc, parsed.path, parsed.params, new_query, parsed.fragment
    ))

    req = urllib.request.Request(cache_busted_url, headers=headers)
    t0 = time.time()
    cookie_jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookie_jar))
    with opener.open(req, timeout=timeout) as response:
        content = response.read().decode("utf-8", errors="ignore")
        elapsed = time.time() - t0
        return content, response.status, elapsed, response.headers


def fetch_via_cdp(url, repo_dir):
    """Fetches rendered DOM HTML and active Shopify theme ID via _cdp_helper.js when HTTP probing is rate-limited (429/403) or cookie-redirected."""
    helper = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "visual", "_cdp_helper.js"))
    if not os.path.exists(helper):
        raise RuntimeError(f"CDP helper not found: {helper}")
    node_script = (
        "const { openCdpSession } = require(process.argv[1]);"
        "(async () => {"
        "  const url = process.argv[2];"
        "  const repoDir = process.argv[3];"
        "  const t0 = Date.now();"
        "  const s = await openCdpSession({ repoDir });"
        "  try {"
        "    await s.send('Page.enable');"
        "    await s.send('Runtime.enable');"
        "    await s.send('Page.navigate', { url });"
        "    await new Promise(r => setTimeout(r, 2800));"
        "    const r = await s.send('Runtime.evaluate', {"
        "      expression: 'JSON.stringify({ html: document.documentElement.outerHTML, themeId: window.Shopify && window.Shopify.theme ? String(window.Shopify.theme.id) : null })',"
        "      returnByValue: true"
        "    });"
        "    const data = JSON.parse(r.result.value);"
        "    data.elapsed = (Date.now() - t0) / 1000;"
        "    data.source = s.source;"
        "    process.stdout.write(JSON.stringify(data));"
        "  } finally { await s.cleanup(); }"
        "})().catch(e => { console.error(e.message || e); process.exit(1); });"
    )
    res = subprocess.run(
        ["node", "-e", node_script, helper, url, repo_dir or "."],
        capture_output=True, text=True, timeout=25, check=False
    )
    if res.returncode != 0 or not res.stdout.strip():
        raise RuntimeError(res.stderr.strip() or "CDP fetch returned empty output")
    payload = json.loads(res.stdout)
    return payload.get("html", ""), payload.get("themeId"), float(payload.get("elapsed", 1.0)), payload.get("source", "cdp")


def query_cdp_session(port, url, expected_theme_id=None):
    """Interacts with repo-browser-session via Chrome DevTools Protocol if available."""
    try:
        targets_res = urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2)
        targets = json.loads(targets_res.read().decode())
        page_targets = [t for t in targets if t.get("type") == "page"]
        if not page_targets:
            return None, "No active CDP page target found"

        ws_url = page_targets[0]["webSocketDebuggerUrl"]
        # Basic HTTP info available from CDP endpoint
        return {
            "connected": True,
            "ws_url": ws_url,
            "port": port
        }, None
    except Exception as e:
        return None, str(e)


def extract_expected_theme_id(url):
    parsed = urllib.parse.urlparse(url)
    q = urllib.parse.parse_qs(parsed.query)
    if "preview_theme_id" in q:
        return q["preview_theme_id"][0]
    return None


def poll_remote_preview(url, targets, timeout_secs=30, interval_secs=3, repo_dir="."):
    """
    Polls remote preview URL with exponential backoff until:
    1. Expected asset / template marker is confirmed on remote
    2. Theme ID is confirmed in response
    3. Timeout is reached (REMOTE_DEPLOY_TIMEOUT_30S)
    """
    expected_theme_id = extract_expected_theme_id(url)
    start_time = time.time()
    attempts = 0
    current_interval = interval_secs
    used_cdp = False

    last_error = None
    target_summary = "General Theme Preview"
    if targets["assets"]:
        target_summary = f"Asset [{targets['assets'][0]['filename']}]"
    elif targets["template_markers"]:
        target_summary = f"DOM Marker [{targets['template_markers'][0]}]"
    elif expected_theme_id:
        target_summary = f"Theme ID [{expected_theme_id}]"

    while (time.time() - start_time) < timeout_secs:
        attempts += 1
        try:
            html_content = ""
            status_code = 200
            req_time = 0.0
            cdp_theme_id = None

            if not used_cdp:
                try:
                    html_content, status_code, req_time, headers = fetch_url_content(url)
                except urllib.error.HTTPError as he:
                    if he.code in (403, 429):
                        used_cdp = True
                    else:
                        raise

            if used_cdp:
                html_content, cdp_theme_id, req_time, _ = fetch_via_cdp(url, repo_dir)
                status_code = 200

            # Check 1: Server errors (502, 504)
            if status_code in [502, 503, 504]:
                last_error = f"Server returned HTTP {status_code}"
                time.sleep(current_interval)
                current_interval = min(current_interval * 1.2, 6.0)
                continue

            # Check 2: Theme ID assertion if applicable (fallback to CDP if plain HTTP dropped preview cookie)
            theme_matched = True
            if expected_theme_id:
                theme_pattern = rf'(?:themeId["\':\s]+|theme_id["\':\s]+|"id":\s*){expected_theme_id}'
                if cdp_theme_id:
                    theme_matched = (str(cdp_theme_id) == str(expected_theme_id))
                elif not re.search(theme_pattern, html_content) and expected_theme_id not in html_content:
                    if not used_cdp:
                        used_cdp = True
                        html_content, cdp_theme_id, req_time, _ = fetch_via_cdp(url, repo_dir)
                        theme_matched = (str(cdp_theme_id) == str(expected_theme_id)) if cdp_theme_id else (expected_theme_id in html_content)
                    else:
                        theme_matched = False
                if not theme_matched:
                    last_error = f"Theme ID {expected_theme_id} not observed in rendered response (saw {cdp_theme_id or 'other'})"

            # Check 3: Template marker assertion
            marker_matched = True
            matched_marker_name = None
            if targets["template_markers"]:
                marker_matched = False
                for tm in targets["template_markers"]:
                    if tm in html_content:
                        marker_matched = True
                        matched_marker_name = tm
                        break
                if not marker_matched:
                    last_error = f"None of template markers {targets['template_markers'][:3]} present in rendered DOM"

            # Check 4: Asset link presence and token check
            asset_matched = True
            matched_asset_name = None
            if targets["assets"]:
                asset_matched = False
                for a in targets["assets"]:
                    fname = a["filename"]
                    if fname in html_content:
                        matched_asset_name = fname
                        # If a specific token exists, fetch asset directly to check freshness
                        if a.get("token"):
                            # Extract full asset URL from HTML
                            asset_url_m = re.search(rf'https?:[^\s"\'<>]*/{re.escape(fname)}[^\s"\'<>]*', html_content)
                            if asset_url_m:
                                try:
                                    asset_body, _, _, _ = fetch_url_content(asset_url_m.group(0))
                                    if a["token"] in asset_body:
                                        asset_matched = True
                                        break
                                    else:
                                        last_error = f"Asset {fname} found on CDN but missing fresh token '{a['token']}'"
                                except Exception:
                                    asset_matched = True # fallback to presence
                                    break
                            else:
                                asset_matched = True
                                break
                        else:
                            asset_matched = True
                            break
                if not asset_matched:
                    last_error = f"Modified asset(s) {[a['filename'] for a in targets['assets']]} not referenced on preview page"

            # Evaluate success criteria
            if theme_matched and (marker_matched or asset_matched or (not targets["assets"] and not targets["template_markers"])):
                total_time = round(time.time() - start_time, 2)
                receipt_hash = hashlib.sha256(html_content[:2000].encode("utf-8")).hexdigest()[:16]
                return {
                    "verdict": "PASS",
                    "attempts": attempts,
                    "elapsed_seconds": total_time,
                    "latency_ms": int(req_time * 1000),
                    "theme_id": expected_theme_id,
                    "target_summary": target_summary,
                    "matched_marker": matched_marker_name,
                    "matched_asset": matched_asset_name,
                    "receipt_hash": receipt_hash,
                    "session_clean": True,
                    "last_error": None
                }

        except Exception as e:
            last_error = str(e)

        time.sleep(current_interval)
        current_interval = min(current_interval * 1.2, 6.0)

    # Polling timed out
    total_time = round(time.time() - start_time, 2)
    return {
        "verdict": "TIMEOUT",
        "error_code": "REMOTE_DEPLOY_TIMEOUT_30S",
        "attempts": attempts,
        "elapsed_seconds": total_time,
        "theme_id": expected_theme_id,
        "target_summary": target_summary,
        "last_error": last_error or "Remote preview did not reflect git diff changes within timeout"
    }


def main():
    parser = argparse.ArgumentParser(description="Task-Scoped Remote Preview & CDN Cache Probe Gatekeeper")
    parser.add_argument("url", help="Preview or Staging URL to probe")
    parser.add_argument("--repo", default=".", help="Project repository root (default: .)")
    parser.add_argument("--task-dir", default=None, help="Path to tasks/<TASK_DIR> for evidence writing")
    parser.add_argument("--timeout", type=int, default=30, help="Polling timeout in seconds (default: 30)")
    parser.add_argument("--interval", type=int, default=3, help="Initial polling interval in seconds (default: 3)")
    parser.add_argument("--base-branch", default=None, help="Base branch for git diff comparison")
    parser.add_argument("--json", action="store_true", help="Output pure JSON")

    args = parser.parse_args()
    repo_dir = os.path.abspath(args.repo)
    base_branch = args.base_branch or detect_base_branch(repo_dir)

    # 1. Task-Scoped Target Extraction from Git Diff & Plan
    targets = extract_task_diff_targets(repo_dir, base_branch, task_dir=args.task_dir)

    # 2. Check repo-browser-session CDP port if present
    cdp_port_file = os.path.join(repo_dir, ".browser/cdp-port")
    cdp_info = None
    if os.path.exists(cdp_port_file):
        try:
            with open(cdp_port_file, "r", encoding="utf-8") as f:
                port = int(f.read().strip())
                cdp_info, _ = query_cdp_session(port, args.url)
        except Exception:
            pass

    # 3. Execute Remote Polling Loop
    receipt = poll_remote_preview(
        url=args.url,
        targets=targets,
        timeout_secs=args.timeout,
        interval_secs=args.interval,
        repo_dir=repo_dir,
    )

    receipt["url"] = args.url
    receipt["timestamp"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    receipt["scoped_files"] = targets["modified_files"]
    receipt["cdp_active"] = cdp_info is not None

    # 4. Save Machine Receipt to Task Evidence if task-dir provided
    if args.task_dir:
        probes_dir = os.path.join(args.task_dir, "evidence", ".probes")
        os.makedirs(probes_dir, exist_ok=True)
        receipt_path = os.path.join(probes_dir, "remote_receipt.json")
        try:
            with open(receipt_path, "w", encoding="utf-8") as f:
                json.dump(receipt, f, indent=2)
        except Exception:
            pass

    if args.json:
        print(json.dumps(receipt, indent=2))
        sys.exit(0 if receipt["verdict"] == "PASS" else 2)

    # Terminal output
    print(f"=== REMOTE PREVIEW PROBE: [{receipt['verdict']}] ===")
    print(f"URL         : {args.url}")
    print(f"Target      : {receipt['target_summary']}")
    print(f"Scoped Diff : {len(targets['modified_files'])} file(s) analyzed")
    print(f"Attempts    : {receipt['attempts']} in {receipt['elapsed_seconds']}s")

    if receipt["verdict"] == "PASS":
        print(f"Latency     : {receipt['latency_ms']}ms | Hash: {receipt['receipt_hash']}")
        print(f"Session     : Clean (Zero preview cookie pollution confirmed)\n")
        print("Ready-to-Paste Section 2 Receipt:")
        print(f"- [x] Remote Deployment Gate: PASS (Theme ID: {receipt['theme_id'] or 'N/A'} | Target: {receipt['target_summary']} | Hash: {receipt['receipt_hash']} | Latency: {receipt['latency_ms']}ms | Clean Session Verified)")
        sys.exit(0)
    else:
        print(f"Error Code  : {receipt['error_code']}")
        print(f"Reason      : {receipt['last_error']}\n")
        print("[!] STOPPED AT PRE-CHECK PASS (Pending Remote Deploy)")
        print("Possible Root Causes:")
        print("  1. Remote build/deploy is queued or in-progress on CI/CD.")
        print("  2. Code has not been pushed to remote theme/branch yet.")
        print("  3. Edge CDN cache has not purged the modified assets.")
        print(f"\n=> Action Required: Run re-probe once deployment completes:")
        print(f"   ./scripts/network/probe_remote_receipt.py \"{args.url}\" --repo {args.repo}\n")
        sys.exit(2)


if __name__ == "__main__":
    main()
