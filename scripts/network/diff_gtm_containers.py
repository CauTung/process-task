#!/usr/bin/env python3
# ==============================================================================
# diff_gtm_containers.py - Live vs Staging GTM Container Parity & Variable Auditor
# Part of process-task skill (Antigravity Customization)
# Fetches (or reads local) GTM container JS, extracts embedded `resource` JSON
# (macros/DataLayer variables, Custom JS, tags/events), and flags Live-vs-Staging
# discrepancies that cause staging-pass / production-fail tracking regressions.
# ==============================================================================

import argparse
import json
import os
import re
import sys
import time
import urllib.request


def load_gtm_source(target, timeout=15):
    if os.path.isfile(target):
        with open(target, "r", encoding="utf-8", errors="ignore") as f:
            return f.read(), target
    if re.match(r"^GTM-[A-Z0-9]+$", target, re.IGNORECASE):
        url = f"https://www.googletagmanager.com/gtm.js?id={target.upper()}"
        req = urllib.request.Request(url, headers={"User-Agent": "process-task-gtm-auditor/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore"), url
    raise ValueError(f"Unsupported GTM target '{target}': provide a GTM-XXXXXX ID or local .js file path")


def extract_resource_json(js_text):
    """Balanced-brace extraction of GTM's embedded `\"resource\": { ... }` JSON object."""
    m = re.search(r'"resource"\s*:\s*\{', js_text)
    if not m:
        raise ValueError("Could not locate '\"resource\": {' block inside GTM payload")
    start = m.end() - 1
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(js_text)):
        ch = js_text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(js_text[start:i + 1])
    raise ValueError("Unbalanced braces while parsing GTM resource JSON")


def summarize_container(res_json):
    dl_vars = {}
    custom_js = []
    tags_summary = []

    for idx, mac in enumerate(res_json.get("macros", []) or []):
        fn = mac.get("function", "")
        if fn == "__v":
            name = mac.get("vtp_name")
            if name:
                dl_vars[name] = {
                    "index": idx,
                    "version": mac.get("vtp_dataLayerVersion"),
                    "default": mac.get("vtp_defaultValue") if mac.get("vtp_setDefaultValue") else None,
                }
        elif fn == "__jsm":
            raw_js = str(mac.get("vtp_javascript", ""))
            custom_js.append({"index": idx, "preview": raw_js[:180]})

    for idx, tag in enumerate(res_json.get("tags", []) or []):
        fn = tag.get("function", "")
        ev = tag.get("vtp_eventName")
        mid = tag.get("vtp_measurementIdOverride") or tag.get("vtp_tagId") or tag.get("vtp_measurementId")
        html = str(tag.get("vtp_html", ""))[:180] if tag.get("vtp_html") else ""
        tags_summary.append({
            "index": idx,
            "function": fn,
            "event_name": ev if isinstance(ev, str) else (str(ev) if ev is not None else ""),
            "target_id": mid if isinstance(mid, str) else "",
            "html_preview": html,
            "raw": json.dumps(tag),
        })

    return {
        "version": res_json.get("version"),
        "macro_count": len(res_json.get("macros", []) or []),
        "tag_count": len(res_json.get("tags", []) or []),
        "datalayer_vars": dl_vars,
        "custom_js_macros": custom_js,
        "tags": tags_summary,
    }


def search_container(summary, term):
    tl = term.lower()
    hits = []
    for k, v in summary["datalayer_vars"].items():
        if tl in k.lower():
            hits.append(f"Macro[{v['index']}] DLVar `{k}` (v={v['version']}, default={v['default']})")
    for cjs in summary["custom_js_macros"]:
        if tl in cjs["preview"].lower():
            hits.append(f"Macro[{cjs['index']}] CustomJS `{cjs['preview'][:100]}`")
    for t in summary["tags"]:
        if tl in t["raw"].lower():
            hits.append(f"Tag[{t['index']}] fn={t['function']} ev={t['event_name']} id={t['target_id']}")
    return hits


def main():
    parser = argparse.ArgumentParser(description="Live vs Staging GTM Container Parity Auditor")
    parser.add_argument("--live", required=True, help="Live GTM ID (GTM-XXXX) or local gtm.js file")
    parser.add_argument("--staging", required=True, help="Staging GTM ID (GTM-YYYY) or local gtm.js file")
    parser.add_argument("--search", help="Optional keyword to highlight across macros/tags in both containers")
    parser.add_argument("--strict-parity", action="store_true", help="Exit 1 if DataLayer variables or tag events differ")
    parser.add_argument("--output", help="Path to write gtm_diff.json receipt")
    args = parser.parse_args()

    live_js, live_src = load_gtm_source(args.live)
    stg_js, stg_src = load_gtm_source(args.staging)
    live = summarize_container(extract_resource_json(live_js))
    stg = summarize_container(extract_resource_json(stg_js))

    live_dl = set(live["datalayer_vars"].keys())
    stg_dl = set(stg["datalayer_vars"].keys())
    dl_only_stg = sorted(stg_dl - live_dl)
    dl_only_live = sorted(live_dl - stg_dl)
    dl_changed = []
    for k in sorted(live_dl & stg_dl):
        lv, sv = live["datalayer_vars"][k], stg["datalayer_vars"][k]
        if lv["version"] != sv["version"] or lv["default"] != sv["default"]:
            dl_changed.append({"var": k, "live": lv, "staging": sv})

    live_events = sorted({t["event_name"] for t in live["tags"] if t["event_name"]})
    stg_events = sorted({t["event_name"] for t in stg["tags"] if t["event_name"]})
    ev_only_stg = sorted(set(stg_events) - set(live_events))
    ev_only_live = sorted(set(live_events) - set(stg_events))

    has_drift = bool(dl_only_stg or dl_only_live or dl_changed or ev_only_stg or ev_only_live)
    verdict = "DRIFT_DETECTED" if has_drift else "PARITY_OK"

    search_hits = None
    if args.search:
        search_hits = {
            "term": args.search,
            "live": search_container(live, args.search),
            "staging": search_container(stg, args.search),
        }

    report = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "verdict": verdict,
        "live": {"source": live_src, "version": live["version"], "tags": live["tag_count"], "macros": live["macro_count"]},
        "staging": {"source": stg_src, "version": stg["version"], "tags": stg["tag_count"], "macros": stg["macro_count"]},
        "diff": {
            "datalayer_vars_only_in_staging": dl_only_stg,
            "datalayer_vars_only_in_live": dl_only_live,
            "datalayer_vars_changed": dl_changed,
            "tag_events_only_in_staging": ev_only_stg,
            "tag_events_only_in_live": ev_only_live,
        },
        "search": search_hits,
    }

    print(f"=== GTM CONTAINER PARITY AUDIT: [{verdict}] ===")
    print(f"Live    : {live_src} (v={live['version']}, tags={live['tag_count']}, macros={live['macro_count']})")
    print(f"Staging : {stg_src} (v={stg['version']}, tags={stg['tag_count']}, macros={stg['macro_count']})")
    if dl_only_stg:
        print(f"  [DRIFT] DataLayer vars ONLY in Staging (will be missing on Live!): {dl_only_stg}")
    if dl_only_live:
        print(f"  [DRIFT] DataLayer vars ONLY in Live: {dl_only_live}")
    for ch in dl_changed:
        print(f"  [DRIFT] DataLayer var `{ch['var']}` config differs: live={ch['live']} vs staging={ch['staging']}")
    if ev_only_stg:
        print(f"  [DRIFT] Tag events ONLY in Staging: {ev_only_stg}")
    if ev_only_live:
        print(f"  [DRIFT] Tag events ONLY in Live: {ev_only_live}")
    if search_hits:
        print(f"\nSearch `{args.search}`:")
        print(f"  Live ({len(search_hits['live'])}): {search_hits['live'] or '0 matches'}")
        print(f"  Staging ({len(search_hits['staging'])}): {search_hits['staging'] or '0 matches'}")

    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
        print(f"\nReceipt saved to: {args.output}")

    sys.exit(1 if (args.strict_parity and has_drift) else 0)


if __name__ == "__main__":
    main()
