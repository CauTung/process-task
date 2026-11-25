#!/usr/bin/env python3
# ==============================================================================
# pt.py - Unified CLI Orchestrator for process-task
# Part of process-task skill (Antigravity Customization)
# Commands:
#   pt.py init <TASK_ID_OR_PATH> [--repo DIR] [--epic] [--et-only] [--json]
#   pt.py check-local <TASK_ID_OR_PATH> [--repo DIR]
#   pt.py check-ui <TASK_ID_OR_PATH> <URL> [OPTIONS]
#   pt.py handover <TASK_ID_OR_PATH> [--out FILE]
# ==============================================================================

import argparse
import glob
import json
import os
import re
import subprocess
import sys
from urllib.parse import urlparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))


def script_path(*parts):
    return os.path.join(SKILL_ROOT, "scripts", *parts)


def resolve_task_dir(target, repo_hint=None, allow_create=False):
    raw = target.rstrip("/")
    if os.path.isdir(raw):
        return os.path.abspath(raw)

    roots = []
    if repo_hint:
        roots.append(os.path.abspath(repo_hint))
    cwd = os.getcwd()
    if cwd not in roots:
        roots.append(cwd)

    # Search direct tasks/<TASK_ID> and subtasks under candidate roots
    for r in roots:
        direct = os.path.join(r, "tasks", raw)
        if os.path.isdir(direct):
            return os.path.abspath(direct)
        for pattern in (
            os.path.join(r, "tasks", f"{raw}*"),
            os.path.join(r, "tasks", "*", "subtasks", f"{raw}*"),
        ):
            matches = sorted(p for p in glob.glob(pattern) if os.path.isdir(p))
            if matches:
                return os.path.abspath(matches[0])

        # ClickUp ID resolution in 00_clickup_ticket.md or raw_data*.json
        for ticket in glob.glob(os.path.join(r, "tasks", "*", "00_clickup_ticket.md")):
            try:
                txt = open(ticket, encoding="utf-8", errors="ignore").read()
                if raw in txt:
                    return os.path.abspath(os.path.dirname(ticket))
            except Exception:
                pass

    # Fallback global scan across /var/www/html/*/tasks/<TASK_ID>
    if os.path.isdir("/var/www/html"):
        for m in sorted(glob.glob(f"/var/www/html/*/tasks/{raw}")):
            if os.path.isdir(m):
                return os.path.abspath(m)

    if allow_create:
        base = os.path.abspath(repo_hint) if repo_hint else cwd
        if os.path.basename(base) == "tasks":
            return os.path.join(base, raw)
        if raw.startswith("tasks/"):
            return os.path.abspath(os.path.join(base, raw))
        return os.path.join(base, "tasks", raw)

    return os.path.abspath(raw)


def infer_repo_dir(task_dir, explicit_repo=None):
    if explicit_repo:
        return os.path.abspath(explicit_repo)
    norm = os.path.abspath(task_dir)
    parts = norm.split(os.sep)
    if "tasks" in parts:
        idx = len(parts) - 1 - parts[::-1].index("tasks")
        if idx > 0:
            return os.sep.join(parts[:idx]) or "/"
    return os.getcwd()


def run_cmd(cmd, cwd=None, check=False):
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=check)


def cmd_init(args):
    task_dir = resolve_task_dir(args.task, repo_hint=args.repo, allow_create=True)
    repo_dir = infer_repo_dir(task_dir, args.repo)

    scaffold_cmd = ["bash", script_path("governance", "scaffold_task.sh"), task_dir]
    if args.epic:
        scaffold_cmd.append("--epic")
    if args.et_only:
        scaffold_cmd.append("--et-only")
    sc_res = run_cmd(scaffold_cmd)

    tc_res = run_cmd([sys.executable, script_path("governance", "detect_toolchain.py"), repo_dir, "--json"])
    toolchain = {}
    if tc_res.returncode == 0 and tc_res.stdout.strip():
        try:
            toolchain = json.loads(tc_res.stdout)
        except Exception:
            toolchain = {"raw": tc_res.stdout.strip()}

    # Pending feedback summary
    ledger_path = os.path.join(task_dir, "evidence", "sync", "feedback_ledger.json")
    pending_items = []
    if os.path.exists(ledger_path):
        try:
            ledger = json.loads(open(ledger_path, encoding="utf-8").read())
            pending_items = [i for i in ledger.get("items", []) if i.get("status") == "pending"]
        except Exception:
            pass

    existing_docs = sorted(
        f for f in os.listdir(task_dir)
        if os.path.isfile(os.path.join(task_dir, f)) and f.endswith(".md")
    ) if os.path.isdir(task_dir) else []

    has_agents = any(os.path.exists(os.path.join(repo_dir, f)) for f in ("AGENTS.md", "CLAUDE.md", ".gemini.md"))
    has_constraints = os.path.exists(os.path.join(repo_dir, "tasks", "CONSTRAINTS.md"))
    has_browser = os.path.exists(os.path.join(repo_dir, ".browser", "bin", "chrome.sh"))

    summary = {
        "task_dir": task_dir,
        "repo_dir": repo_dir,
        "mode": "et-only" if args.et_only else ("epic" if args.epic else "standard"),
        "docs_present": existing_docs,
        "pending_feedback_count": len(pending_items),
        "has_agents_md": has_agents,
        "has_constraints_md": has_constraints,
        "has_repo_browser_session": has_browser,
        "toolchain": toolchain,
    }

    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(f"=== PROCESS-TASK INIT ({summary['mode'].upper()}) ===")
        print(f"Task Dir      : {task_dir}")
        print(f"Repo Dir      : {repo_dir}")
        print(f"Context Files : AGENTS.md={has_agents} | CONSTRAINTS.md={has_constraints} | .browser={has_browser}")
        print(f"Docs Present  : {', '.join(existing_docs) or 'None'}")
        print(f"Pending FB    : {len(pending_items)} item(s) in feedback_ledger.json")
        if toolchain:
            print(f"Toolchain     : {toolchain.get('framework', 'unknown')} | {toolchain.get('package_manager', 'n/a')} | archetype={toolchain.get('archetype', 'n/a')}")
            if toolchain.get("build_command") or toolchain.get("lint_command"):
                print(f"Commands      : build=`{toolchain.get('build_command')}` lint=`{toolchain.get('lint_command')}` test=`{toolchain.get('test_command')}`")
        if sc_res.stdout.strip():
            print("\n" + sc_res.stdout.strip())
    return 0 if sc_res.returncode == 0 else sc_res.returncode


def cmd_check_local(args):
    task_dir = resolve_task_dir(args.task, repo_hint=args.repo)
    repo_dir = infer_repo_dir(task_dir, args.repo)
    if not os.path.isdir(task_dir):
        print(f"Error: Task directory not found: {task_dir}", file=sys.stderr)
        return 1

    os.makedirs(os.path.join(task_dir, "evidence", "probes"), exist_ok=True)
    blast_out = os.path.join(task_dir, "evidence", "probes", "blast_radius_receipt.json")

    t1 = run_cmd(["bash", script_path("runners", "verify_tier1.sh"), repo_dir], cwd=repo_dir)
    br = run_cmd([sys.executable, script_path("security", "audit_blast_radius.py"), task_dir, repo_dir, "--output", blast_out], cwd=repo_dir)
    fp = run_cmd(["bash", script_path("git", "diff_fingerprint.sh"), repo_dir], cwd=repo_dir)

    print("=== PT CHECK-LOCAL SUMMARY ===")
    print(t1.stdout.strip())
    if t1.stderr.strip():
        print(t1.stderr.strip(), file=sys.stderr)
    print("\n--- Blast Radius Audit ---")
    print(br.stdout.strip())
    if br.stderr.strip():
        print(br.stderr.strip(), file=sys.stderr)
    print("\n--- Diff Fingerprint ---")
    print(fp.stdout.strip())

    all_ok = (t1.returncode == 0) and (br.returncode == 0)
    return 0 if all_ok else 1


def cmd_check_ui(args):
    task_dir = resolve_task_dir(args.task, repo_hint=args.repo)
    repo_dir = infer_repo_dir(task_dir, args.repo)
    if not os.path.isdir(task_dir):
        print(f"Error: Task directory not found: {task_dir}", file=sys.stderr)
        return 1

    probes_dir = os.path.join(task_dir, "evidence", "probes")
    shots_dir = os.path.join(task_dir, "evidence", "screenshots")
    os.makedirs(probes_dir, exist_ok=True)
    os.makedirs(shots_dir, exist_ok=True)

    host = (urlparse(args.url).hostname or "").lower()
    is_local = host in ("localhost", "127.0.0.1", "0.0.0.0")

    # 1. Remote Deployment Gatekeeper
    if not args.skip_probe and not is_local:
        print("[1/4] Remote Deployment Receipt Probe...")
        probe_cmd = [
            sys.executable,
            script_path("network", "probe_remote_receipt.py"),
            args.url,
            "--repo", repo_dir,
            "--task-dir", task_dir,
            "--json",
        ]
        pr = run_cmd(probe_cmd, cwd=repo_dir)
        receipt_path = os.path.join(probes_dir, "remote_receipt.json")
        if pr.stdout.strip():
            with open(receipt_path, "w", encoding="utf-8") as f:
                f.write(pr.stdout)
        if pr.returncode != 0:
            print(pr.stdout.strip())
            print(pr.stderr.strip(), file=sys.stderr)
            print("STOPPED: Remote Deployment Gate failed. Mark PRE-CHECK PASS (Pending Remote Deploy).")
            return pr.returncode
        print(f"  [OK] Remote receipt saved -> {receipt_path}")
    else:
        print("[1/4] Remote Deployment Receipt Probe: SKIPPED (local URL or --skip-probe)")

    cdp_args = ["--repo", repo_dir]
    if args.cdp:
        cdp_args += ["--cdp", args.cdp]

    # 2. Clean Session & Zero-Ghost-Theme Sanitization
    print("[2/4] Sanitizing Browser Session...")
    san_cmd = ["node", script_path("visual", "sanitize_browser_session.js"), args.url, "--mode", args.mode] + cdp_args
    if args.mode == "live":
        san_cmd.append("--clear-storage")
    if args.theme_id:
        san_cmd += ["--theme-id", args.theme_id]
    sr = run_cmd(san_cmd, cwd=repo_dir)
    print(sr.stdout.strip())
    if sr.returncode != 0:
        print(sr.stderr.strip(), file=sys.stderr)
        return sr.returncode

    # 3. Multi-Viewport Screenshot Capture
    print("[3/4] Capturing Responsive Viewports...")
    cap_cmd = [
        "bash",
        script_path("visual", "capture_responsive_viewports.sh"),
        args.url,
        shots_dir,
        args.round,
        args.ac,
        args.presets,
    ] + cdp_args
    cr = run_cmd(cap_cmd, cwd=repo_dir)
    print(cr.stdout.strip())
    if cr.returncode != 0:
        print(cr.stderr.strip(), file=sys.stderr)
        return cr.returncode

    # 4. DOM & Aesthetic Audit
    print("[4/4] Running Automated UI Page Audit (375px)...")
    audit_out = os.path.join(probes_dir, f"ui_audit_{args.round}_{args.ac}_375.json")
    aud_cmd = [
        "node",
        script_path("visual", "audit_ui_page.js"),
        args.url,
        "375",
        "--output", audit_out,
    ] + cdp_args
    if args.selector:
        aud_cmd += ["--selector", args.selector]
    ar = run_cmd(aud_cmd, cwd=repo_dir)
    if ar.returncode != 0:
        print(ar.stdout.strip())
        print(ar.stderr.strip(), file=sys.stderr)
        return ar.returncode
    print(f"  [OK] UI audit receipt saved -> {audit_out}")

    # Optional Runtime Geometry Assertions
    if args.order or args.nowrap or args.single_line or args.dual_context:
        print("[+] Running Runtime Geometry Assertions...")
        geo_cmd = ["node", script_path("visual", "assert_runtime_geometry.js"), args.url] + cdp_args
        if not args.dual_context:
            geo_cmd.append("375")
        else:
            geo_cmd.append("--dual-context")
        if args.order:
            geo_cmd += ["--order", args.order]
        if args.nowrap:
            geo_cmd += ["--nowrap", args.nowrap]
        if args.count:
            geo_cmd += ["--count", str(args.count)]
        if args.single_line:
            geo_cmd += ["--single-line", args.single_line]
        gr = run_cmd(geo_cmd, cwd=repo_dir)
        print(gr.stdout.strip())
        if gr.returncode != 0:
            print(gr.stderr.strip(), file=sys.stderr)
            return gr.returncode

    return 0


def extract_handover_block(task_dir):
    p03 = os.path.join(task_dir, "03_verification_and_handover.md")
    if not os.path.exists(p03):
        return None, None
    content = open(p03, encoding="utf-8").read()
    sec5_m = re.search(r"##\s*5\.\s*[^\n]*Handover[^\n]*\n(.*?)(?=\n##\s*6\.|\Z)", content, re.DOTALL | re.IGNORECASE)
    if not sec5_m:
        return None, None
    sec5 = sec5_m.group(1)
    opt_b = re.search(r"###\s*Option\s*B[^\n]*\n(.+)$", sec5, re.DOTALL | re.IGNORECASE)
    if opt_b and "<QA_or_PM_Name>" not in opt_b.group(1):
        return "Option B", opt_b.group(1).strip()
    opt_a = re.search(r"###\s*Option\s*A[^\n]*\n(.+?)(?=\n###\s*Option\s*B|\Z)", sec5, re.DOTALL | re.IGNORECASE)
    if opt_a:
        return "Option A", opt_a.group(1).strip()
    return "Section 5", sec5.strip()


def cmd_handover(args):
    task_dir = resolve_task_dir(args.task, repo_hint=args.repo)
    if not os.path.isdir(task_dir):
        print(f"Error: Task directory not found: {task_dir}", file=sys.stderr)
        return 1

    health = run_cmd([sys.executable, script_path("governance", "audit_task_health.py"), task_dir])
    print(health.stdout.strip())
    if health.stderr.strip():
        print(health.stderr.strip(), file=sys.stderr)

    option_kind, text = extract_handover_block(task_dir)
    out_path = args.out or os.path.join(task_dir, "evidence", "changelog", "handover.md")
    if text:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        print(f"\n[Exported {option_kind}] -> {out_path}")

    lint_target = out_path if (option_kind == "Option B" and os.path.exists(out_path)) else task_dir
    if option_kind == "Option A":
        print("[Notice] Extracted Option A (PR Handoff). Skipping Option B QA handover lint.")
        return 0 if health.returncode == 0 else 1

    lint = run_cmd([sys.executable, script_path("governance", "lint_handover.py"), lint_target])
    print("\n" + lint.stdout.strip())
    if lint.stderr.strip():
        print(lint.stderr.strip(), file=sys.stderr)

    return 0 if (health.returncode == 0 and lint.returncode == 0) else 1


def main():
    parser = argparse.ArgumentParser(description="Unified CLI Orchestrator for process-task")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Resolve task, scaffold workspace, detect toolchain & pending feedback")
    p_init.add_argument("task", help="Task ID or directory path")
    p_init.add_argument("--repo", help="Target repository directory")
    p_init.add_argument("--epic", action="store_true", help="Scaffold EPIC templates")
    p_init.add_argument("--et-only", action="store_true", help="Scaffold 01+02 only (skip 03)")
    p_init.add_argument("--json", action="store_true", help="Output JSON summary")

    p_local = sub.add_parser("check-local", help="Run Tier 1 + blast radius + diff fingerprint")
    p_local.add_argument("task", help="Task ID or directory path")
    p_local.add_argument("--repo", help="Target repository directory")

    p_ui = sub.add_parser("check-ui", help="Run remote probe + session sanitize + viewports + UI audit + geometry")
    p_ui.add_argument("task", help="Task ID or directory path")
    p_ui.add_argument("url", help="Target URL to verify")
    p_ui.add_argument("--repo", help="Target repository directory")
    p_ui.add_argument("--round", default="r1", help="Verification round prefix (default: r1)")
    p_ui.add_argument("--ac", default="ui", help="AC label prefix (default: ui)")
    p_ui.add_argument("--mode", default="live", choices=["live", "preview"], help="Session mode")
    p_ui.add_argument("--theme-id", help="Expected Shopify preview theme ID")
    p_ui.add_argument("--selector", help="Component CSS selector for scoped audit_ui_page")
    p_ui.add_argument("--presets", default="standard", help="Viewport preset group")
    p_ui.add_argument("--skip-probe", action="store_true", help="Skip remote deployment receipt probe")
    p_ui.add_argument("--cdp", help="Explicit CDP URL or port")
    p_ui.add_argument("--order", help="Spatial order assertion e.g. '.a above .b'")
    p_ui.add_argument("--nowrap", help="Selector for single-row packing check")
    p_ui.add_argument("--count", type=int, help="Expected count for --nowrap")
    p_ui.add_argument("--single-line", help="Selector for single-line check")
    p_ui.add_argument("--dual-context", action="store_true", help="Run geometry check on 375px + 1440px")

    p_ho = sub.add_parser("handover", help="Audit task health, extract Option A/B to evidence/changelog/, and lint")
    p_ho.add_argument("task", help="Task ID or directory path")
    p_ho.add_argument("--repo", help="Target repository directory")
    p_ho.add_argument("--out", help="Optional custom output path inside evidence/changelog/")

    args = parser.parse_args()
    handlers = {
        "init": cmd_init,
        "check-local": cmd_check_local,
        "check-ui": cmd_check_ui,
        "handover": cmd_handover,
    }
    sys.exit(handlers[args.command](args))


if __name__ == "__main__":
    main()
