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
                        hint = "evidence/user_inputs/" if ".user_uploaded" in leaked else "evidence/screenshots/ or evidence/probes/"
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

            # Match Overall Verdict first (header line), else fallback to Verdict lines
            if re.search(r"\b(?:Overall\s+)?Verdict\b", line, re.IGNORECASE) or "VERDICT:" in line.upper():
                m = re.search(r"VERDICT:\s*([^\n`]+)", line, re.IGNORECASE)
                if m:
                    val = m.group(1).strip().rstrip("`").strip()
                    if "overall verdict" in line.lower() and not overall_verdict:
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

    probes_dir = os.path.join(task_dir, "evidence", "probes")
    gaps = []

    # 1. Tier 1 / Blast Radius receipt check
    tier1_pass = bool(re.search(
        r"^\s*-\s*(?:\[[xX]\]\s*)?(?:\*{1,2})?(?:Tier 1[^:*\n]*|Blast Radius Local Audit)(?:\*{1,2})?\s*:\s*PASS\b",
        content_03,
        re.IGNORECASE | re.MULTILINE,
    ))
    if tier1_pass:
        blast_files = glob.glob(os.path.join(probes_dir, "blast_radius_receipt*.json")) if os.path.isdir(probes_dir) else []
        has_blast = bool(blast_files) or os.path.exists(os.path.join(probes_dir, "blast_receipt.json"))
        if not has_blast:
            gaps.append(
                "Missing Tier 1 receipt (`evidence/probes/blast_radius_receipt.json`) despite `03` claiming Tier 1/Blast Radius PASS. Run `pt.py check-local`."
            )

    # 2. UI Audit receipt check (only when UI screenshots are linked in 03)
    has_ui_screenshots = any(
        item["link"].startswith("evidence/screenshots/") and item["link"].lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
        for item in evidence_links
    )
    if has_ui_screenshots:
        ui_audits = glob.glob(os.path.join(probes_dir, "ui_audit_*.json")) if os.path.isdir(probes_dir) else []
        if not ui_audits:
            gaps.append(
                "Missing UI audit receipt (`evidence/probes/ui_audit_*.json`) for UI screenshots linked in `03`. Run `pt.py check-ui`."
            )

    # 3. Tier 2 Remote Receipt check (only when Tier 2 explicitly PASSes on a non-local URL)
    tier2_pass = bool(re.search(
        r"^\s*-\s*\[[xX]\]\s*\*\*Tier 2[^*]*\*\*\s*:\s*PASS\b(?![^\n]*(?:PENDING|BLOCKED|WAIVED|N/A))",
        content_03,
        re.IGNORECASE | re.MULTILINE,
    ))
    has_remote_url = bool(re.search(r"https?://(?!(?:localhost|127\.0\.0\.1|0\.0\.0\.0)\b)[^\s)>\"']+", content_03, re.IGNORECASE))
    if tier2_pass and has_remote_url:
        if not os.path.exists(os.path.join(probes_dir, "remote_receipt.json")):
            gaps.append(
                "Missing remote preview receipt (`evidence/probes/remote_receipt.json`) despite `03` claiming Tier 2 PASS. Run `pt.py check-ui` or `probe_remote_receipt.py`."
            )

    return gaps


def check_status_alignment(status_01, verdict_03):
    if not status_01 or not verdict_03:
        return ["Missing Status in 01 or Verdict in 03"]

    s_upper = status_01.upper()
    v_upper = verdict_03.upper()

    if "COMPLETED" in s_upper and not ("READY / PASS" in v_upper or "READY — WITH APPROVED EXCEPTIONS" in v_upper):
        return [f"Status Mismatch: `01` claims COMPLETED, but `03` Verdict is `{verdict_03}`. premature completion forbidden."]
    if "PRE-CHECK PASS" in v_upper and "COMPLETED" in s_upper:
        return [f"Status Mismatch: `03` is PRE-CHECK PASS (Awaiting deploy/data), but `01` is marked COMPLETED."]
    return []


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
    verdict_03, criteria, evidence_links = parse_03_verdict_and_matrix(task_dir)
    missing_evidence = check_evidence_file_existence(task_dir, evidence_links)
    alignment_errors = check_status_alignment(status_01, verdict_03)
    receipt_gaps = check_machine_receipts(task_dir, evidence_links, verdict_03)

    # Check incomplete criteria
    incomplete_criteria = []
    for c in criteria:
        st = c["status"].upper()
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

    v_upper = (verdict_03 or "").upper()
    is_handover_ready_verdict = (
        "READY / PASS" in v_upper
        or "READY — WITH APPROVED EXCEPTIONS" in v_upper
        or "READY - WITH APPROVED EXCEPTIONS" in v_upper
    )
    readiness = "READY_FOR_HANDOVER" if len(gaps) == 0 and is_handover_ready_verdict else "GAPS_DETECTED"

    report = {
        "task_dir": task_dir,
        "readiness": readiness,
        "health_score": f"{score}%",
        "status_01": status_01,
        "verdict_03": verdict_03,
        "total_criteria": len(criteria),
        "verified_evidence_files": len(evidence_links) - len(missing_evidence),
        "total_gaps": len(gaps),
        "gaps": gaps
    }

    if args.json:
        print(json.dumps(report, indent=2))
        sys.exit(0 if readiness == "READY_FOR_HANDOVER" else 1)

    print(f"=== TASK HEALTH & READINESS AUDIT: [{readiness}] ({score}%) ===")
    print(f"Task Folder   : {os.path.basename(task_dir)}")
    print(f"01 Status     : {status_01 or '[Not Found]'}")
    print(f"03 Verdict    : {verdict_03 or '[Not Found]'}")
    print(f"Living Matrix : {len(criteria)} criteria evaluated | {len(evidence_links)} evidence files checked\n")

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
