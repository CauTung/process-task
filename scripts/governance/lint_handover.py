#!/usr/bin/env python3
# ==============================================================================
# lint_handover.py - Client & QA Handover Comment Quality Linter
# Part of process-task skill (Antigravity Customization)
# Usage: ./scripts/governance/lint_handover.py <TASK_DIR_OR_COMMENT_FILE>
# Example: ./scripts/governance/lint_handover.py tasks/TASK-1024
# ==============================================================================

import argparse
import json
import os
import re
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))


def load_forbidden_identity_terms():
    env_val = os.environ.get("PT_FORBIDDEN_IDENTITY_TERMS")
    if env_val is not None:
        return [t.strip() for t in env_val.split(",") if t.strip()]
    candidates = []
    env_cfg = os.environ.get("PT_LOCAL_CONFIG", "").strip()
    if env_cfg:
        candidates.append(os.path.expanduser(env_cfg))
    candidates.extend([
        os.path.join(SKILL_ROOT, "config", "local.json"),
        os.path.expanduser("~/.config/process-task/local.json"),
    ])
    for cand in candidates:
        if os.path.isfile(cand):
            try:
                data = json.loads(open(cand, encoding="utf-8").read())
                terms = data.get("forbidden_identity_terms") or []
                if isinstance(terms, list):
                    return [str(t).strip() for t in terms if str(t).strip()]
            except Exception:
                pass
    return []


def extract_handover_comment(target_path):
    if os.path.isfile(target_path):
        with open(target_path, "r", encoding="utf-8") as f:
            return f.read(), target_path, "file"

    # Check 03_verification_and_handover.md
    path_03 = os.path.join(target_path, "03_verification_and_handover.md")
    if os.path.exists(path_03):
        with open(path_03, "r", encoding="utf-8") as f:
            content = f.read()
        # Extract Section 5 (bounded before Section 6 if present)
        sec5_match = re.search(r"##\s*5\.\s*[^\n]*Handover[^\n]*\n(.*?)(?=\n##\s*6\.|\Z)", content, re.DOTALL | re.IGNORECASE)
        if sec5_match:
            sec5 = sec5_match.group(1)
            opt_b = re.search(r"###\s*(?:Option\s*B|QA\s*Handover)[^\n]*\n(.+)$", sec5, re.DOTALL | re.IGNORECASE)
            if opt_b and "<QA_or_PM_Name>" not in opt_b.group(1):
                return opt_b.group(1).strip(), path_03, "option_b"
            opt_a = re.search(r"###\s*Option\s*A[^\n]*\n(.+?)(?=\n###\s*(?:Option\s*B|QA\s*Handover)|\Z)", sec5, re.DOTALL | re.IGNORECASE)
            if opt_a:
                return opt_a.group(1).strip(), path_03, "option_a"
            return sec5.strip(), path_03, "option_b"

    # Check evidence/changelog/
    changelog_dir = os.path.join(target_path, "evidence/changelog")
    if os.path.exists(changelog_dir):
        files = sorted(os.path.join(changelog_dir, f) for f in os.listdir(changelog_dir) if f.endswith(".md"))
        if files:
            with open(files[-1], "r", encoding="utf-8") as f:
                return f.read(), files[-1], "file"

    return None, None, None


def find_sibling_03(source_file):
    if not source_file:
        return None
    abs_src = os.path.abspath(source_file)
    if os.path.basename(abs_src) == "03_verification_and_handover.md":
        return abs_src if os.path.isfile(abs_src) else None
    cur = os.path.dirname(abs_src)
    for _ in range(4):
        cand = os.path.join(cur, "03_verification_and_handover.md")
        if os.path.isfile(cand):
            return cand
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def lint_comment(text, doc_03_text=None, option_kind="option_b"):
    issues = []
    is_option_a = option_kind == "option_a"

    # 1. Emoji check
    emoji_pattern = re.compile(
        "[\U0001F600-\U0001F64F"  # emoticons
        "\U0001F300-\U0001F5FF"  # symbols & pictographs
        "\U0001F680-\U0001F6FF"  # transport & map
        "\U0001F1E0-\U0001F1FF"  # flags
        "\U00002702-\U000027B0"
        "\U000024C2-\U0001F251"
        "]+", flags=re.UNICODE
    )
    emojis_found = emoji_pattern.findall(text)
    if emojis_found:
        issues.append({
            "severity": "FAIL",
            "rule": "ZERO_EMOJI_RULE",
            "message": f"Found forbidden emojis ({''.join(set(emojis_found))}). Handover comments must be strictly professional with zero emojis (Rule 4)."
        })

    # 2. Internal Technical Jargon in Option B (skip for Option A PR/TL handoffs)
    if not is_option_a:
        tech_patterns = [
            (r"\b(?:yarn|npm run|pnpm)\b", "CLI runner command"),
            (r"\b(?:type-check|typecheck|eslint|linter)\b", "Internal compiler/linter check"),
            (r"\b(?:console\.log|window\.[a-zA-Z0-9_]+)\b", "Raw JavaScript/DOM object reference"),
            (r"`(?:src|app|theme|assets)/[^`]+`", "Internal source code file path list"),
            (r"\b(?:100%\s*pass|all\s*tests\s*passed)\b", "Generic self-praise without specific proof")
        ]
        for pattern, label in tech_patterns:
            m = re.search(pattern, text, re.IGNORECASE)
            if m:
                issues.append({
                    "severity": "FAIL",
                    "rule": "NO_INTERNAL_JARGON",
                    "message": f"Found internal technical artifact `{m.group(0)}` ({label}). Option B is strictly for QA/Clients — move technical logs to Option A (PR review)."
                })

    # 3. Vague Link Instruction (Option B only)
    if not is_option_a:
        vague_patterns = [
            r"\b(?:visit|go to|check)\s+any\s+(?:page|product|link|url)\b",
            r"\bany\s+product\b"
        ]
        for pattern in vague_patterns:
            m = re.search(pattern, text, re.IGNORECASE)
            if m:
                issues.append({
                    "severity": "FAIL",
                    "rule": "SPECIFIC_LINKS_MANDATE",
                    "message": f"Found vague instruction `{m.group(0)}`. Handover MUST specify exact test URLs/SKUs with all data preconditions met."
                })

    # 4. Forbidden Console Scripting for QA (Option B only)
    if not is_option_a:
        console_instructions = [
            r"\bopen\s+(?:the\s+)?console\b",
            r"\btype\s+in\s+console\b",
            r"\bevaluate\s+in\s+devtools\b",
            r"\bdecode\s+(?:the\s+)?jwt\b"
        ]
        for pattern in console_instructions:
            m = re.search(pattern, text, re.IGNORECASE)
            if m:
                issues.append({
                    "severity": "FAIL",
                    "rule": "NON_TECHNICAL_QA_STEPS",
                    "message": f"Found instruction instructing QA to run scripts: `{m.group(0)}`. Guide QA via visual UI actions or friendly browser extensions (Omnibug, Dataslayer)."
                })

    # 5. Forbidden Local Filesystem / Task-Internal Paths in Tracker/Client Comments
    local_path_pattern = re.compile(
        r"(?:file:///[^\s\)\]`'\"]+|"
        r"(?:/var/www|/home|/Users)/[^\s\)\]`'\"]+|"
        r"(?<![A-Za-z0-9_.-])[A-Za-z]:[\\/][^\s\)\]`'\"]+|"
        r"(?<![A-Za-z0-9_./:-])(?:tasks|evidence)/[A-Za-z0-9_.*-]+(?:/[^\s\)\]`'\"]*)?)",
        re.IGNORECASE,
    )
    local_hits = local_path_pattern.findall(text)
    if local_hits:
        issues.append({
            "severity": "FAIL",
            "rule": "NO_LOCAL_EVIDENCE_PATHS",
            "message": f"Found local filesystem/task paths ({', '.join(local_hits[:3])}) that QA/PM cannot open on ClickUp/Jira. Upload files to the ticket (via tracker UI or task-sync --attach) and link remote attachment URLs instead."
        })

    # 6. External Dependency without Action Required Block (Option B only)
    if not is_option_a:
        ext_triggers = [
            r"\b(?:shopify|third[- ]party|external)\s+app\b",
            r"\badmin\s+setting\b",
            r"\bmetafield\b",
            r"\bfeature\s+(?:flag|toggle)\b",
            r"\bthird[- ]party\s+(?:app|integration|plugin|service)\b",
        ]
        has_ext = any(re.search(t, text, re.IGNORECASE) for t in ext_triggers)
        has_action_block = "Action Required from Client" in text or "Action Required" in text
        if has_ext and not has_action_block:
            issues.append({
                "severity": "WARNING",
                "rule": "CLIENT_ACTION_BLOCK_MISSING",
                "message": "Comment references apps/settings/metafields but is missing a formal 'Action Required from Client' block to guide PM/Admin configuration."
            })

    # 7. Configurable Agency / Internal Identity Confidentiality Check (from config/local.json or PT_FORBIDDEN_IDENTITY_TERMS)
    for term in load_forbidden_identity_terms():
        pat = re.compile(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?=[._+\-@0-9]|[^A-Za-z]|$)", re.IGNORECASE)
        m = pat.search(text)
        if m:
            issues.append({
                "severity": "FAIL",
                "rule": "FORBIDDEN_IDENTITY_LEAK",
                "message": f"Found forbidden internal identity term `{m.group(0)}` (configured in `forbidden_identity_terms`). Replace with neutral test identity before posting to client/QA."
            })

    # 8. Unverified / [Needs Human Check] AC Disclosure Gate (Option B only)
    if not is_option_a and doc_03_text and re.search(r"^\s*-\s*\[\s*\]\s*.*NEEDS HUMAN CHECK", doc_03_text, re.IGNORECASE | re.MULTILINE):
        has_unverified_disclosure = bool(
            re.search(
                r"needs\s+(?:qa|client|qa\s*\/\s*client|client\s*\/\s*qa)\s+(?:verification|check)|not\s+tested\s+by\s+dev",
                text,
                re.IGNORECASE,
            )
        )
        if not has_unverified_disclosure:
            issues.append({
                "severity": "FAIL",
                "rule": "UNVERIFIED_SCENARIO_DISCLOSURE_MISSING",
                "message": "03_verification_and_handover.md still has unchecked NEEDS HUMAN CHECK items. Move any unverified flows out of 'Test Scenarios & Steps:' into 'Needs QA / Client Verification (Not Tested by Dev):' instead of presenting them as verified test scenarios."
            })

    return issues


def main():
    parser = argparse.ArgumentParser(description="Handover Comment Quality Linter")
    parser.add_argument("target", help="Task directory or path to handover markdown file")
    parser.add_argument("--json", action="store_true", help="Output JSON")

    args = parser.parse_args()
    target = os.path.abspath(args.target)

    text, source_file, option_kind = extract_handover_comment(target)
    if not text:
        print(f"Error: Could not locate Section 5 handover comment in {target}", file=sys.stderr)
        sys.exit(1)

    doc_03_text = None
    sibling_03 = find_sibling_03(source_file)
    if sibling_03:
        with open(sibling_03, "r", encoding="utf-8") as f:
            doc_03_text = f.read()

    issues = lint_handover(text) if "lint_handover" in globals() else lint_comment(text, doc_03_text=doc_03_text, option_kind=option_kind)
    fails = [i for i in issues if i["severity"] == "FAIL"]
    warnings = [i for i in issues if i["severity"] == "WARNING"]

    verdict = "FAIL" if fails else ("WARNING" if warnings else "PASS")

    if args.json:
        report = {
            "source_file": source_file,
            "option_kind": option_kind,
            "verdict": verdict,
            "total_issues": len(issues),
            "fails": fails,
            "warnings": warnings
        }
        print(json.dumps(report, indent=2))
        sys.exit(1 if fails else 0)

    print(f"=== HANDOVER COMMENT QUALITY AUDIT: [{verdict}] ===")
    print(f"Source: {source_file}\n")

    if not issues:
        print("[OK] Zero emojis.")
        print("[OK] Zero internal technical logs or file lists.")
        print("[OK] Clear, non-technical QA verification steps.")
        print("\n=> Handover comment is 100% professional and client-ready.")
        sys.exit(0)
    else:
        for idx, issue in enumerate(issues, 1):
            sev = issue["severity"]
            print(f"{idx}. [{sev}] {issue['rule']}: {issue['message']}")

        if fails:
            print("\n=> Action Required: Fix violations before posting to tracker or sharing with client.")
            sys.exit(1)
        sys.exit(0)


if __name__ == "__main__":
    main()
