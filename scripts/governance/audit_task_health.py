#!/usr/bin/env python3
# ==============================================================================
# audit_task_health.py - Deterministic Task Health & Gate Readiness Inspector
# Part of process-task skill (Antigravity Customization)
# Usage: ./scripts/governance/audit_task_health.py <TASK_DIR> [--repo REPO_DIR] [--strict]
# Example: ./scripts/governance/audit_task_health.py tasks/TASK-1024
# ==============================================================================

import argparse
import glob
import json
import os
import re
import sys


def check_file_hygiene(task_dir):
    violations = []
    canonical_files = {
        "01_requirement.md",
        "02_analysis_and_estimation.md",
        "03_verification_and_handover.md",
        "raw_data.json"
    }

    try:
        entries = os.listdir(task_dir)
    except Exception as e:
        return [f"Cannot read task directory {task_dir}: {e}"]

    script_or_source_exts = (
        ".py", ".sh", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx",
        ".php", ".liquid", ".scss", ".css", ".rb", ".go",
    )

    for entry in entries:
        fp = os.path.join(task_dir, entry)
        if os.path.isfile(fp):
            # Check for tracker ticket files 00_*.md
            if entry.startswith("00_") and entry.endswith(".md"):
                continue
            if entry in canonical_files:
                continue

            # Flag illegal draft comment files at root
            if entry.endswith(".md"):
                violations.append(
                    f"Illegal markdown file at task root: `{entry}`. "
                    "Draft comments and ET files MUST be saved strictly inside `evidence/changelog/` (Rule 7)."
                )
            elif entry.startswith("04_") or entry.startswith("05_"):
                violations.append(f"Forbidden satellite document `{entry}` violates 3-file hard cap.")
            elif entry.lower().endswith(script_or_source_exts):
                violations.append(
                    f"Illegal scratch/source file at task root: `{entry}`. "
                    "Keep one-off scripts in `brain/<conversation-id>/scratch/` and reusable CDP flows strictly in `evidence/.probes/ux_flow_*.js`."
                )

    evidence_dir = os.path.join(task_dir, "evidence")
    if os.path.isdir(evidence_dir):
        # 1. Forbid workspace pre-edit source checkpoints inside evidence/attempts/
        attempts_dir = os.path.join(evidence_dir, "attempts")
        if os.path.isdir(attempts_dir):
            leaked_attempts = []
            for r, _, fs in os.walk(attempts_dir):
                for fn in fs:
                    if fn != ".DS_Store":
                        leaked_attempts.append(os.path.relpath(os.path.join(r, fn), task_dir))
            if leaked_attempts:
                sample = ", ".join(sorted(leaked_attempts)[:3])
                violations.append(
                    f"Workspace source checkpoint leak in `evidence/attempts/` ({len(leaked_attempts)} file(s), e.g. `{sample}`). "
                    "Store pre-edit checkpoints outside workspace in `~/.gemini/task-archive/<repo>/<TASK_ID>/attempts/` (or run `pt.py handover` to archive & prune)."
                )

        # 2. Forbid evidence/scripts/ and ad-hoc scratch/source files anywhere under evidence/
        scripts_dir = os.path.join(evidence_dir, "scripts")
        if os.path.isdir(scripts_dir):
            has_scripts = any(
                fn != ".DS_Store"
                for _, _, fs in os.walk(scripts_dir)
                for fn in fs
            )
            if has_scripts:
                violations.append(
                    "Forbidden scratch directory `evidence/scripts/` inside task folder. "
                    "Move one-off investigation scripts to `brain/<conversation-id>/scratch/`."
                )

        for r, dirs, fs in os.walk(evidence_dir):
            dirs[:] = [d for d in dirs if d not in ("attempts", "scripts", "__pycache__", "node_modules")]
            for fn in fs:
                if fn == ".DS_Store":
                    continue
                rel = os.path.relpath(os.path.join(r, fn), task_dir).replace(os.sep, "/")
                if fn.lower().endswith(script_or_source_exts):
                    # Allow ONLY reusable ux_flow_*.{js,mjs,cjs} inside evidence/.probes/ (or legacy evidence/probes/)
                    if re.match(r"^evidence/\.?probes/ux_flow_[A-Za-z0-9._-]+\.(?:js|mjs|cjs)$", rel):
                        continue
                    violations.append(
                        f"Illegal scratch/source file inside task folder: `{rel}`. "
                        "Keep one-off scripts in `brain/<conversation-id>/scratch/` and reusable CDP flows strictly as `evidence/.probes/ux_flow_*.{js,mjs}`."
                    )
    return violations


def check_brain_leak_links(task_dir):
    """Fail if canonical 01/02/03 docs link to ephemeral Antigravity brain/<id>/ paths."""
    leaks = []
    brain_re = re.compile(r"file://[^\s)>\"']*?/\.gemini/antigravity/brain/[^\s)>\"']+|/\.gemini/antigravity/brain/[^\s)>\"']+", re.IGNORECASE)
    for fname in ("01_requirement.md", "02_analysis_and_estimation.md", "03_verification_and_handover.md"):
        fpath = os.path.join(task_dir, fname)
        if not os.path.isfile(fpath):
            continue
        try:
            in_code_block = False
            with open(fpath, "r", encoding="utf-8") as f:
                for idx, line in enumerate(f, 1):
                    if line.strip().startswith("```"):
                        in_code_block = not in_code_block
                        continue
                    if in_code_block:
                        continue
                    for m in brain_re.finditer(line):
                        leaked = m.group(0)
                        hint = "evidence/user_inputs/" if ".user_uploaded" in leaked else "evidence/screenshots/ or evidence/.probes/"
                        leaks.append(
                            f"Brain-path leak in `{fname}` (Line {idx}): `{leaked}` -> Copy/save durable files inside `tasks/<TASK_DIR>/{hint}`."
                        )
        except Exception:
            pass
    return leaks


def parse_01_status(task_dir):
    path = os.path.join(task_dir, "01_requirement.md")
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        # Match markdown metadata line like "- **Status**: COMPLETED" or "Status: IN PROGRESS"
        m = re.search(
            r"^(?:\s*[-*]?\s*)?(?:\*{1,2})?(?:Status|Trạng thái)(?:\*{1,2})?\s*:\s*([^\n]+)",
            content,
            re.IGNORECASE | re.MULTILINE,
        )
        if not m:
            m = re.search(
                r"(?:\*{1,2})(?:Status|Trạng thái)(?:\*{1,2})\s*:\s*([^\n]+)",
                content,
                re.IGNORECASE,
            )
        if m:
            return m.group(1).strip().strip("`").strip("*").strip()
    except Exception:
        pass
    return None


def parse_03_verdict_and_matrix(task_dir):
    path = os.path.join(task_dir, "03_verification_and_handover.md")
    if not os.path.exists(path):
        return None, [], []

    verdict = None
    overall_verdict = None
    criteria = []
    evidence_links = []

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        in_code_block = False
        for idx, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith("```"):
                in_code_block = not in_code_block
                continue
            if in_code_block:
                continue

            # Match Overall Verdict / Overall Epic Verdict / Verdict header lines (with or without inner VERDICT: prefix)
            m = re.match(
                r"^\s*(?:[-*>#]+\s*)?(?:\*{1,2})?(?:Overall\s+(?:Epic\s+)?)?Verdict(?:\*{1,2})?\s*:\s*(.+)$",
                line,
                re.IGNORECASE,
            )
            if not m and "VERDICT:" in line.upper():
                m = re.search(r"\bVERDICT:\s*([^\n]+)", line, re.IGNORECASE)
            if m:
                val = m.group(1).strip()
                # Strip outer markdown bold/backtick wrappers while preserving internal backticks
                for _ in range(2):
                    if val.startswith("**") and val.endswith("**") and len(val) > 4:
                        val = val[2:-2].strip()
                    if val.startswith("`") and val.endswith("`") and len(val) > 2:
                        val = val[1:-1].strip()
                val = re.sub(r"^VERDICT:\s*", "", val, flags=re.IGNORECASE).strip()
                if val:
                    if re.search(r"\boverall\s+(?:epic\s+)?verdict\b", line, re.IGNORECASE) and not overall_verdict:
                        overall_verdict = val
                    verdict = val

            # Match criteria lines, e.g.:
            # - [x] **AC 1 [Title with brackets/slashes]**: PASS (notes)
            # - [ ] **QA 2**: RE-CHECK NEEDED
            c_match = re.search(
                r"^\s*-\s*\[([ xX])\]\s*\*\*([^*]+?)\*\*\s*:\s*\[?([A-Za-z0-9_\-\s—/]+?)(?:\s*\(|\s*$|\])",
                line,
            )
            if c_match:
                checked = c_match.group(1).lower() == "x"
                cid = c_match.group(2).strip()
                status = c_match.group(3).strip()
                criteria.append({"id": cid, "status": status, "checked": checked, "line": idx})
            else:
                # Also match markdown table criteria rows: | **AC 1** | ... | **PASS** | ...
                t_match = re.match(
                    r"^\|\s*\*\*((?:AC|BA|QA|UX|Gate)\s*[^*]+?)\*\*\s*\|(?:[^|]*\|){0,2}\s*\*{0,2}(PASS|FAILED|BLOCKED|NOT RUN|RE-CHECK NEEDED|Needs Human Check|WAIVED|N/A[^|]*)\*{0,2}\s*\|",
                    stripped,
                    re.IGNORECASE,
                )
                if t_match:
                    cid = t_match.group(1).strip()
                    status = t_match.group(2).strip()
                    criteria.append({
                        "id": cid,
                        "status": status,
                        "checked": "PASS" in status.upper() or "N/A" in status.upper() or "WAIVED" in status.upper(),
                        "line": idx,
                    })

            # Match relative evidence links: (evidence/...) or clickable (file://.../evidence/...)
            links = re.findall(r"\((evidence/[^)\s#]+)", line)
            for link in links:
                evidence_links.append({"link": link, "line": idx})
            abs_links = re.findall(r"\(file://[^)\s#]+/(evidence/[^)\s#]+)", line)
            for link in abs_links:
                evidence_links.append({"link": link, "line": idx})

    except Exception as e:
        print(f"[Warning] Failed parsing 03: {e}", file=sys.stderr)

    return (overall_verdict or verdict), criteria, evidence_links


def check_evidence_file_existence(task_dir, evidence_links):
    missing = []
    for item in evidence_links:
        rel_path = item["link"]
        full_path = os.path.join(task_dir, rel_path)
        if not os.path.exists(full_path):
            missing.append(f"Line {item['line']}: Linked evidence does not exist on disk -> `{rel_path}`")
    return missing


def check_machine_receipts(task_dir, evidence_links, verdict_03):
    path_03 = os.path.join(task_dir, "03_verification_and_handover.md")
    if not os.path.exists(path_03):
        return []

    v_upper = (verdict_03 or "").upper()
    is_final_or_precheck = any(
        tok in v_upper
        for tok in ("READY / PASS", "READY — WITH APPROVED EXCEPTIONS", "READY - WITH APPROVED EXCEPTIONS", "PRE-CHECK PASS")
    )
    if not is_final_or_precheck:
        return []

    try:
        content_03 = open(path_03, "r", encoding="utf-8").read()
    except Exception:
        return []

    probe_dirs = [
        d for d in (
            os.path.join(task_dir, "evidence", ".probes"),
            os.path.join(task_dir, "evidence", "probes"),
        )
        if os.path.isdir(d)
    ]
    gaps = []

    def find_probe_files(pattern):
        found = []
        for pd in probe_dirs:
            found.extend(glob.glob(os.path.join(pd, pattern)))
        return found

    # 1. Tier 1 / Blast Radius receipt check
    tier1_pass = bool(re.search(
        r"^\s*-\s*(?:\[[xX]\]\s*)?(?:\*{1,2})?(?:Tier 1[^:*\n]*|Blast Radius Local Audit)(?:\*{1,2})?\s*:\s*PASS\b",
        content_03,
        re.IGNORECASE | re.MULTILINE,
    ))
    if tier1_pass:
        blast_files = find_probe_files("blast_radius_receipt*.json") + find_probe_files("blast_receipt.json")
        if not blast_files:
            gaps.append(
                "Missing Tier 1 receipt (`evidence/.probes/blast_radius_receipt.json`) despite `03` claiming Tier 1/Blast Radius PASS. Run `pt.py check-local`."
            )

    # 2. UI Audit receipt check (for post-fix UI screenshots, or any UI screenshots on final READY verdict)
    is_precheck_verdict = "PRE-CHECK PASS" in v_upper
    ui_screenshots = [
        item["link"]
        for item in evidence_links
        if item["link"].startswith("evidence/screenshots/")
        and item["link"].lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
    ]
    needs_ui_audit = (
        any(not os.path.basename(p).lower().startswith("r0_") for p in ui_screenshots)
        if is_precheck_verdict
        else bool(ui_screenshots)
    )
    if needs_ui_audit:
        ui_audits = find_probe_files("ui_audit_*.json")
        if not ui_audits:
            gaps.append(
                "Missing UI audit receipt (`evidence/.probes/ui_audit_*.json`) for UI screenshots linked in `03`. Run `pt.py check-ui`."
            )

    # 3. Tier 2 Remote Receipt check (only when Tier 2 explicitly PASSes on a code-deploy task with non-local URL)
    is_non_code_audit = bool(re.search(
        r"^\s*-\s*\*\*Feature Branch\*\*\s*:\s*`?N/A\b",
        content_03,
        re.IGNORECASE | re.MULTILINE,
    ))
    tier2_pass = bool(re.search(
        r"^\s*-\s*\[[xX]\]\s*\*\*Tier 2[^*]*\*\*\s*:\s*PASS\b(?![^\n]*(?:PENDING|BLOCKED|WAIVED|N/A))",
        content_03,
        re.IGNORECASE | re.MULTILINE,
    ))
    has_remote_url = bool(re.search(r"https?://(?!(?:localhost|127\.0\.0\.1|0\.0\.0\.0)\b)[^\s)>\"']+", content_03, re.IGNORECASE))
    if tier2_pass and has_remote_url and not is_non_code_audit:
        if not find_probe_files("remote_receipt.json"):
            gaps.append(
                "Missing remote preview receipt (`evidence/.probes/remote_receipt.json`) despite `03` claiming Tier 2 PASS. Run `pt.py check-ui` or `probe_remote_receipt.py`."
            )

    return gaps


def is_et_only_task(task_dir, status_01):
    if os.path.exists(os.path.join(task_dir, "03_verification_and_handover.md")):
        return False
    if status_01 and any(k in status_01.upper() for k in ("ET-ONLY", "ET ONLY", "INVESTIGATE")):
        return True
    p02 = os.path.join(task_dir, "02_analysis_and_estimation.md")
    if os.path.exists(p02):
        try:
            txt = open(p02, "r", encoding="utf-8", errors="ignore").read(2500)
            if re.search(r"Execution Profile\*\*\s*:\s*[^\n]*(?:ET-ONLY|ET ONLY|INVESTIGATE)", txt, re.IGNORECASE):
                return True
        except Exception:
            pass
    return False


def is_final_pass_verdict(v_upper):
    return (
        "READY / PASS" in v_upper
        or "READY — WITH APPROVED EXCEPTIONS" in v_upper
        or "READY - WITH APPROVED EXCEPTIONS" in v_upper
        or (
            bool(re.match(r"^PASS\b", v_upper))
            and "PRE-CHECK" not in v_upper
            and "PENDING" not in v_upper
            and "NOT " not in v_upper
        )
    )


def check_status_alignment(status_01, verdict_03, et_only=False):
    if et_only:
        return [] if status_01 else ["Missing Status in 01 (ET-ONLY task)"]
    if not status_01 or not verdict_03:
        return ["Missing Status in 01 or Verdict in 03"]

    errors = []
    if status_01.startswith("[") and "|" in status_01:
        errors.append(f"Unreplaced template placeholder in `01` Status: `{status_01[:90]}`. Select one concrete status.")
    if re.search(r"\|\s*(?:VERDICT:)?\s*(?:READY|IN PROGRESS|PRE-CHECK|BLOCKED)|\b[XY]/[XY]\s+PASS\b|<TASK_ID>", verdict_03, re.IGNORECASE):
        errors.append(f"Unreplaced template placeholder in `03` Verdict: `{verdict_03[:90]}`. Select one concrete verdict.")

    s_upper = status_01.upper()
    v_upper = verdict_03.upper()
    final_ready = is_final_pass_verdict(v_upper)

    if "COMPLETED" in s_upper and not final_ready:
        errors.append(f"Status Mismatch: `01` claims COMPLETED, but `03` Verdict is `{verdict_03}`. Premature completion forbidden.")
    if "PRE-CHECK PASS" in v_upper and "COMPLETED" in s_upper:
        errors.append(f"Status Mismatch: `03` is PRE-CHECK PASS (Awaiting deploy/data), but `01` is marked COMPLETED.")
    if final_ready and "COMPLETED" not in s_upper:
        errors.append(
            f"Status Mismatch: `03` Verdict is `{verdict_03[:60]}`, but `01` Status is still `{status_01}` "
            "(update `01` Status to `COMPLETED` or run `pt.py handover <ID>` to auto-sync)."
        )
    return errors


def check_feedback_ledger_warnings(task_dir, verdict_03):
    warnings = []
    v_upper = (verdict_03 or "").upper()
    if not is_final_pass_verdict(v_upper):
        return warnings
    p02 = os.path.join(task_dir, "02_analysis_and_estimation.md")
    fl = os.path.join(task_dir, "evidence", "sync", "feedback_ledger.json")
    if not (os.path.isfile(p02) and os.path.isfile(fl)):
        return warnings
    try:
        with open(p02, "r", encoding="utf-8", errors="ignore") as f2:
            txt02 = f2.read()
        has_real_delta = bool(re.search(r"^##+\s*7\.\s*Delta Plan", txt02, re.MULTILINE)) and "<Bucket>" not in txt02
        if not has_real_delta:
            return warnings
        with open(fl, "r", encoding="utf-8", errors="ignore") as f_fl:
            ledger = json.load(f_fl)
        items = ledger.get("items", ledger) if isinstance(ledger, dict) else ledger
        if isinstance(items, list):
            untriaged = [
                it for it in items
                if isinstance(it, dict)
                and it.get("status") == "pending"
                and it.get("type") == "comment"
                and not (it.get("triage_bucket") or it.get("classification"))
            ]
            if untriaged:
                warnings.append(
                    f"{len(untriaged)} pending comment(s) in `feedback_ledger.json` remain untriaged after Delta Plan "
                    "(close via `pt.py feedback <ID> --resolve all --bucket \"Defect in Scope\" --round 2`)."
                )
    except Exception:
        pass
    return warnings


def main():
    parser = argparse.ArgumentParser(description="Deterministic Task Health & Readiness Inspector")
    parser.add_argument("task_dir", help="Path to task directory (e.g. tasks/PROJ-123)")
    parser.add_argument("--repo", default=".", help="Path to repository root")
    parser.add_argument("--json", action="store_true", help="Output JSON")

    args = parser.parse_args()
    task_dir = os.path.abspath(args.task_dir)

    if not os.path.isdir(task_dir):
        print(f"Error: Task directory not found: {task_dir}", file=sys.stderr)
        sys.exit(1)

    hygiene_violations = check_file_hygiene(task_dir)
    brain_leaks = check_brain_leak_links(task_dir)
    status_01 = parse_01_status(task_dir)
    et_only = is_et_only_task(task_dir, status_01)
    verdict_03, criteria, evidence_links = parse_03_verdict_and_matrix(task_dir)
    if et_only and not verdict_03:
        verdict_03 = "ET-ONLY / INVESTIGATE (03 exempt)"
    missing_evidence = check_evidence_file_existence(task_dir, evidence_links)
    alignment_errors = check_status_alignment(status_01, verdict_03, et_only=et_only)
    receipt_gaps = check_machine_receipts(task_dir, evidence_links, verdict_03)
    warnings = check_feedback_ledger_warnings(task_dir, verdict_03)

    v_upper = (verdict_03 or "").upper()
    is_precheck_or_blocked = (
        et_only
        or ("PRE-CHECK PASS" in v_upper)
        or ("BLOCKED" in v_upper)
        or ("PENDING HUMAN CHECK" in v_upper)
    )

    # Check incomplete criteria
    incomplete_criteria = []
    for c in criteria:
        st = c["status"].upper()
        # Allow honest `NOT RUN` on remote/deploy-pending items when overall verdict is PRE-CHECK PASS or BLOCKED
        if is_precheck_or_blocked and "NOT RUN" in st and not any(bad in st for bad in ["RE-CHECK NEEDED", "NEEDS FIX"]):
            continue
        if any(bad in st for bad in ["NOT RUN", "RE-CHECK NEEDED", "IN PROGRESS", "NEEDS FIX"]):
            incomplete_criteria.append(f"{c['id']} is `{c['status']}` (Line {c['line']})")

    # Overall score calculation
    gaps = []
    gaps.extend(hygiene_violations)
    gaps.extend(brain_leaks)
    gaps.extend(alignment_errors)
    gaps.extend(missing_evidence)
    gaps.extend(receipt_gaps)
    for ic in incomplete_criteria:
        gaps.append(f"Incomplete Criterion: {ic}")

    total_checks = len(criteria) + 5
    passed_checks = max(0, total_checks - len(gaps))
    score = round((passed_checks / total_checks) * 100) if total_checks > 0 else 0

    is_handover_ready_verdict = is_final_pass_verdict(v_upper)
    if len(gaps) == 0 and is_handover_ready_verdict:
        readiness = "READY_FOR_HANDOVER"
    elif len(gaps) == 0 and is_precheck_or_blocked:
        readiness = "GATE_VERIFIED"
    else:
        readiness = "GAPS_DETECTED"

    report = {
        "task_dir": task_dir,
        "readiness": readiness,
        "health_score": f"{score}%",
        "status_01": status_01,
        "verdict_03": verdict_03,
        "total_criteria": len(criteria),
        "verified_evidence_files": len(evidence_links) - len(missing_evidence),
        "total_gaps": len(gaps),
        "gaps": gaps,
        "warnings": warnings,
    }

    if args.json:
        print(json.dumps(report, indent=2))
        sys.exit(0 if readiness in ("READY_FOR_HANDOVER", "GATE_VERIFIED") else 1)

    print(f"=== TASK HEALTH & READINESS AUDIT: [{readiness}] ({score}%) ===")
    print(f"Task Folder   : {os.path.basename(task_dir)}")
    print(f"01 Status     : {status_01 or '[Not Found]'}")
    print(f"03 Verdict    : {verdict_03 or '[Not Found]'}")
    print(f"Living Matrix : {len(criteria)} criteria evaluated | {len(evidence_links)} evidence files checked\n")

    for w in warnings:
        print(f"[Notice] {w}")

    if not gaps and is_handover_ready_verdict:
        print("[OK] File hygiene: 100% canonical.")
        print("[OK] Status & Verdict aligned.")
        print("[OK] 100% linked evidence exists on disk.")
        print("[OK] 0 incomplete criteria remaining.")
        print("\n=> TASK IS 100% READY FOR HANDOVER.")
        sys.exit(0)
    elif not gaps:
        print("[OK] File hygiene: 100% canonical.")
        print("[OK] Status & Verdict aligned.")
        print("[OK] 100% linked evidence exists on disk.")
        print("[OK] 0 incomplete criteria remaining.")
        print(f"\n=> TASK VERIFIED UP TO CURRENT GATE (Verdict: {verdict_03 or 'Not Ready'}). Not yet READY_FOR_HANDOVER.")
        sys.exit(0)
    else:
        print(f"Detected {len(gaps)} Gap(s) Blocking Delivery:")
        for idx, g in enumerate(gaps, 1):
            print(f"  {idx}. [FAIL] {g}")
        print("\n=> Action Required: Fix gaps before claiming completion.")
        sys.exit(1)


if __name__ == "__main__":
    main()
