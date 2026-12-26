#!/usr/bin/env python3
# ==============================================================================
# audit_blast_radius.py - Blast Radius & Secret Leak Security Audit
# Part of process-task skill (Antigravity Customization)
# Usage: ./scripts/security/audit_blast_radius.py [TASK_DIR] [REPO_DIR] [--output OUTPUT_JSON]
# Example: ./scripts/security/audit_blast_radius.py tasks/PROJ-1234 . --output evidence/.probes/blast_receipt.json
# ==============================================================================

import argparse
import datetime
import json
import os
import re
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "../.."))
DEFAULT_RULES_PATH = os.path.join(SCRIPT_DIR, "../../config/security_rules.json")


def load_forbidden_identity_terms():
    env_val = os.environ.get("PT_FORBIDDEN_IDENTITY_TERMS")
    if env_val is not None:
        return [t.strip() for t in env_val.split(",") if t.strip()]
    for cand in (
        os.path.join(SKILL_ROOT, "config", "local.json"),
        os.path.expanduser("~/.config/process-task/local.json"),
    ):
        if os.path.isfile(cand):
            try:
                data = json.loads(open(cand, encoding="utf-8").read())
                terms = data.get("forbidden_identity_terms") or []
                if isinstance(terms, list):
                    return [str(t).strip() for t in terms if str(t).strip()]
            except Exception:
                pass
    return []


def load_rules(repo_dir):
    rules = {
        "secret_patterns": [],
        "core_file_patterns": [],
        "whitelist_patterns": []
    }
    # 1. Base rules
    if os.path.exists(DEFAULT_RULES_PATH):
        try:
            with open(DEFAULT_RULES_PATH, "r", encoding="utf-8") as f:
                rules = json.load(f)
        except Exception as e:
            print(f"[Warning] Failed loading base security rules: {e}", file=sys.stderr)

    # 2. Project overrides (.security_rules.json or .security_whitelist)
    project_rules = os.path.join(repo_dir, ".security_rules.json")
    if os.path.exists(project_rules):
        try:
            with open(project_rules, "r", encoding="utf-8") as f:
                overrides = json.load(f)
                rules["whitelist_patterns"].extend(overrides.get("whitelist_patterns", []))
                rules["secret_patterns"].extend(overrides.get("secret_patterns", []))
        except Exception:
            pass

    project_whitelist = os.path.join(repo_dir, ".security_whitelist")
    if os.path.exists(project_whitelist):
        try:
            with open(project_whitelist, "r", encoding="utf-8") as f:
                for line in f:
                    stripped = line.strip()
                    if stripped and not stripped.startswith("#"):
                        rules["whitelist_patterns"].append(re.escape(stripped))
        except Exception:
            pass

    return rules


def extract_declared_files(task_dir):
    plan_path = os.path.join(task_dir, "02_analysis_and_estimation.md")
    if not os.path.exists(plan_path):
        return []

    declared = set()
    try:
        with open(plan_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        in_files_section = False
        for line in lines:
            line_clean = line.strip()
            # Scan Sections 1, 2, 3, and 7 (Delta Plan) for declared affected files
            if re.match(r"^##\s*(?:1\.|2\.|3\.|7\.|Affected\s*Files|Expected\s*File\s*Changes|Targeted\s*Files|Architecture\s*Plan|Delta\s*Plan)", line_clean, re.IGNORECASE):
                in_files_section = True
                continue
            elif re.match(r"^##\s+", line_clean):
                in_files_section = False
                continue

            if in_files_section:
                # Find backtick enclosed file paths (avoid shell commands or plain symbols without path separator)
                matches = re.findall(r"`([^`]+?\.[a-zA-Z0-9]+)`", line)
                for m in matches:
                    if not re.search(r"\s", m) and "/" in m:
                        declared.add(m.strip("/"))
    except Exception as e:
        print(f"[Warning] Failed parsing 02 plan: {e}", file=sys.stderr)

    return sorted(list(declared))


def extract_base_branch_from_02(task_dir):
    plan_path = os.path.join(task_dir, "02_analysis_and_estimation.md")
    if not os.path.exists(plan_path):
        return None
    try:
        text = open(plan_path, "r", encoding="utf-8", errors="ignore").read()
        m = re.search(r"^\s*-\s*\*\*Base Branch\*\*\s*:\s*`?([A-Za-z0-9._/\-]+)`?", text, re.MULTILINE | re.IGNORECASE)
        if m:
            raw = m.group(1).strip()
            if raw.lower() not in ("n/a", "none", "tbd"):
                return raw.replace("origin/", "", 1)
    except Exception:
        pass
    return None


def detect_base_branch(repo_dir):
    try:
        res = subprocess.run(
            ["git", "-C", repo_dir, "symbolic-ref", "refs/remotes/origin/HEAD"],
            capture_output=True, text=True, check=False
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip().replace("refs/remotes/origin/", "")
        b_res = subprocess.run(
            ["git", "-C", repo_dir, "branch", "-r"],
            capture_output=True, text=True, check=False
        )
        for candidate in ["staging", "development", "main", "master", "dev", "production"]:
            if f"origin/{candidate}" in b_res.stdout:
                return candidate
    except Exception:
        pass
    return "main"


IGNORED_HARNESS_PATHS = (
    "tasks/",
    ".gemini/",
    ".browser",
    ".codegraph",
    ".agents/",
    ".codex/",
    "node_modules",
    "node_modules/",
    "AGENT.md",
    "AGENTS.md",
    "CLAUDE.md",
    ".gemini.md",
)


def is_ignored_harness_path(path):
    norm = path.strip("/")
    return any(norm == p.strip("/") or norm.startswith(p) for p in IGNORED_HARNESS_PATHS)


def get_current_branch(repo_dir):
    try:
        res = subprocess.run(
            ["git", "-C", repo_dir, "branch", "--show-current"],
            capture_output=True, text=True, check=False
        )
        return res.stdout.strip() if res.returncode == 0 else ""
    except Exception:
        return ""


def get_git_status(repo_dir, base_branch=None, task_id=None):
    """Returns modified files across uncommitted working tree and task branch commits (task-scoped on shared Epic branches)."""
    modified = set()
    # 1. Uncommitted working tree files
    try:
        status_res = subprocess.run(
            ["git", "-C", repo_dir, "status", "--porcelain"],
            capture_output=True, text=True, check=True
        )
        for line in status_res.stdout.splitlines():
            if line:
                path = line[3:].strip()
                if " -> " in path:
                    path = path.split(" -> ")[1].strip()
                if not is_ignored_harness_path(path):
                    modified.add(path)
    except Exception as e:
        print(f"[Warning] Git status failed: {e}", file=sys.stderr)

    # 2. Committed branch changes compared to base branch (e.g. origin/master...HEAD)
    resolved_base = base_branch or detect_base_branch(repo_dir)
    current_branch = get_current_branch(repo_dir)
    is_shared_epic_branch = bool(
        task_id and current_branch and task_id.lower() not in current_branch.lower()
    )

    if is_shared_epic_branch:
        for ref_spec in [f"origin/{resolved_base}..HEAD", f"{resolved_base}..HEAD"]:
            try:
                log_res = subprocess.run(
                    ["git", "-C", repo_dir, "log", ref_spec, f"--grep={task_id}", "--name-only", "--pretty=format:"],
                    capture_output=True, text=True, check=False
                )
                if log_res.returncode == 0 and log_res.stdout.strip():
                    for line in log_res.stdout.splitlines():
                        path = line.strip()
                        if path and not is_ignored_harness_path(path):
                            modified.add(path)
                    return sorted(list(modified))
            except Exception:
                pass
        # On a shared/long-lived Phase or Epic branch (e.g. release-phase2) with working-tree edits,
        # do NOT diff against origin/master (which would pull in hundreds of historical phase files).
        if modified or current_branch == resolved_base:
            return sorted(list(modified))

    ref_specs = [f"origin/{resolved_base}...HEAD", f"{resolved_base}...HEAD"]
    # Only fall back to HEAD~1...HEAD when BOTH working tree and branch commits are empty
    if not modified:
        ref_specs.append("HEAD~1...HEAD")
    for ref_spec in ref_specs:
        try:
            diff_res = subprocess.run(
                ["git", "-C", repo_dir, "diff", ref_spec, "--name-only"],
                capture_output=True, text=True, check=False
            )
            if diff_res.returncode == 0 and diff_res.stdout.strip():
                for line in diff_res.stdout.splitlines():
                    path = line.strip()
                    if path and not is_ignored_harness_path(path):
                        modified.add(path)
                break
        except Exception:
            pass

    return sorted(list(modified))


def get_git_diff(repo_dir, base_branch=None):
    """Returns complete diff across branch commits, uncommitted working tree, and untracked files."""
    chunks = []
    resolved_base = base_branch or detect_base_branch(repo_dir)

    # 1. Committed branch diff vs base branch
    for ref_spec in [f"origin/{resolved_base}...HEAD", f"{resolved_base}...HEAD"]:
        try:
            res = subprocess.run(
                ["git", "-C", repo_dir, "diff", ref_spec],
                capture_output=True, text=True, check=False
            )
            if res.returncode == 0 and res.stdout.strip():
                chunks.append(res.stdout)
                break
        except Exception:
            pass

    # 2. Uncommitted working-tree & staged diff (always combined, never skipped)
    try:
        wt_res = subprocess.run(
            ["git", "-C", repo_dir, "diff", "HEAD"],
            capture_output=True, text=True, check=False
        )
        if wt_res.returncode == 0 and wt_res.stdout.strip():
            chunks.append(wt_res.stdout)
        elif wt_res.returncode != 0:
            for extra_cmd in (["git", "-C", repo_dir, "diff", "--cached"], ["git", "-C", repo_dir, "diff"]):
                er = subprocess.run(extra_cmd, capture_output=True, text=True, check=False)
                if er.returncode == 0 and er.stdout.strip():
                    chunks.append(er.stdout)
    except Exception:
        pass

    # 3. Newly created untracked files (not ignored by git or harness paths)
    try:
        st_res = subprocess.run(
            ["git", "-C", repo_dir, "status", "--porcelain"],
            capture_output=True, text=True, check=False
        )
        if st_res.returncode == 0:
            for line in st_res.stdout.splitlines():
                if not line.startswith("?? "):
                    continue
                rel_path = line[3:].strip()
                if not rel_path or is_ignored_harness_path(rel_path):
                    continue
                full_path = os.path.join(repo_dir, rel_path)
                if not os.path.isfile(full_path):
                    continue
                try:
                    if os.path.getsize(full_path) > 512 * 1024:
                        continue
                    with open(full_path, "rb") as bf:
                        raw_bytes = bf.read()
                    if b"\x00" in raw_bytes:
                        continue
                    text_lines = raw_bytes.decode("utf-8", errors="ignore").splitlines()
                    if text_lines:
                        synth = [
                            f"diff --git a/{rel_path} b/{rel_path}",
                            f"+++ b/{rel_path}",
                            f"@@ -0,0 +1,{len(text_lines)} @@",
                        ] + [f"+{tl}" for tl in text_lines]
                        chunks.append("\n".join(synth))
                except Exception:
                    pass
    except Exception:
        pass

    return "\n".join(chunks)


def scan_secrets(diff_text, rules):
    violations = []
    whitelist_regexes = [re.compile(p) for p in rules.get("whitelist_patterns", [])]
    secret_patterns = rules.get("secret_patterns", [])
    identity_terms = load_forbidden_identity_terms()
    identity_regexes = [
        (term, re.compile(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?=[._+\-@0-9]|[^A-Za-z]|$)", re.IGNORECASE))
        for term in identity_terms
    ]

    current_file = "unknown"
    line_number = 0

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("diff --git"):
            m = re.search(r"b/(.+)$", raw_line)
            if m:
                current_file = m.group(1)
            line_number = 0
            continue
        elif raw_line.startswith("@@"):
            m = re.search(r"\+([0-9]+)", raw_line)
            if m:
                line_number = int(m.group(1))
            continue

        if raw_line.startswith(("+++", "---", "\\")):
            continue
        if raw_line.startswith("-"):
            continue
        if not raw_line.startswith("+"):
            if line_number > 0 and (raw_line.startswith(" ") or raw_line == ""):
                line_number += 1
            continue

        cur_line = line_number
        line_number += 1
        line_content = raw_line[1:].strip()

        # Check for inline suppression
        if "// nosec" in line_content or "# nosec" in line_content:
            continue

        # Check against whitelist
        is_whitelisted = any(w.search(line_content) for w in whitelist_regexes)
        if is_whitelisted:
            continue

        # Match against patterns
        for sp in secret_patterns:
            pattern = sp["regex"]
            if re.search(pattern, line_content):
                # Redact matched text
                redacted_snippet = re.sub(pattern, "[REDACTED_SECRET]", line_content)[:120]
                violations.append({
                    "type": "SECRET_LEAK",
                    "severity": sp.get("severity", "CRITICAL"),
                    "file": current_file,
                    "line": cur_line,
                    "description": f"Potential {sp['name']} detected",
                    "snippet": redacted_snippet
                })
                break

        for term, ipat in identity_regexes:
            if ipat.search(line_content):
                violations.append({
                    "type": "FORBIDDEN_IDENTITY_LEAK",
                    "severity": "HIGH",
                    "file": current_file,
                    "line": cur_line,
                    "description": f"Forbidden internal identity term `{term}` added in diff (configured in `forbidden_identity_terms`). Use neutral identifiers.",
                    "snippet": line_content[:120]
                })
                break

    return violations


def audit_blast_radius(declared_files, modified_files, core_patterns, repo_slug=None):
    violations = []
    core_regexes = [re.compile(p) for p in core_patterns]

    declared_set = set(os.path.normpath(f) for f in declared_files)
    if repo_slug:
        prefix = f"{repo_slug}/"
        for f in list(declared_set):
            if f.startswith(prefix):
                declared_set.add(os.path.normpath(f[len(prefix):]))

    for mod in modified_files:
        norm_mod = os.path.normpath(mod)

        # Check core file
        is_core = any(cp.search(norm_mod) for cp in core_regexes)
        if is_core and norm_mod not in declared_set:
            violations.append({
                "type": "CORE_FILE_TOUCHED",
                "severity": "CRITICAL",
                "file": norm_mod,
                "line": 0,
                "description": "Core/shared framework file touched without explicit declaration",
                "snippet": norm_mod
            })
            continue

        # Check undeclared file
        if declared_files and norm_mod not in declared_set:
            violations.append({
                "type": "UNDECLARED_FILE",
                "severity": "HIGH",
                "file": norm_mod,
                "line": 0,
                "description": "File modified but not declared in 02 architecture plan (Blast radius drift)",
                "snippet": norm_mod
            })

    return violations


def main():
    parser = argparse.ArgumentParser(description="Blast Radius & Secret Leak Auditor")
    parser.add_argument("task_dir", nargs="?", default=".", help="Path to task directory containing 02")
    parser.add_argument("repo_dir", nargs="?", default=".", help="Path to repository root")
    parser.add_argument("--base-branch", default=None, help="Base branch for git diff comparison")
    parser.add_argument("--output", help="Path to write JSON receipt")
    parser.add_argument("--strict", action=argparse.BooleanOptionalAction, default=True, help="Enforce hard-stop on undeclared files (use --no-strict to downgrade to WARNING)")

    args = parser.parse_args()

    task_dir = os.path.abspath(args.task_dir)
    repo_dir = os.path.abspath(args.repo_dir)

    rules = load_rules(repo_dir)
    task_id = os.path.basename(task_dir) if task_dir != repo_dir else None
    declared_files = extract_declared_files(task_dir)
    effective_base = args.base_branch or extract_base_branch_from_02(task_dir)
    modified_files = get_git_status(repo_dir, base_branch=effective_base, task_id=task_id)
    diff_text = get_git_diff(repo_dir, base_branch=effective_base)

    secret_violations = scan_secrets(diff_text, rules)
    repo_slug = os.path.basename(os.path.abspath(repo_dir))
    blast_violations = audit_blast_radius(declared_files, modified_files, rules.get("core_file_patterns", []), repo_slug=repo_slug)

    all_violations = secret_violations + blast_violations

    secret_count = len(secret_violations)
    undeclared_count = len([v for v in blast_violations if v["type"] == "UNDECLARED_FILE"])
    core_count = len([v for v in blast_violations if v["type"] == "CORE_FILE_TOUCHED"])

    is_fail = secret_count > 0 or core_count > 0 or (args.strict and undeclared_count > 0)
    verdict = "FAIL" if is_fail else ("WARNING" if undeclared_count > 0 else "PASS")

    receipt = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "verdict": verdict,
        "summary": {
            "total_violations": len(all_violations),
            "secret_leaks_count": secret_count,
            "undeclared_files_count": undeclared_count,
            "core_file_violations_count": core_count
        },
        "audit": {
            "modified_files": modified_files,
            "declared_files": declared_files,
            "violations": all_violations
        }
    }

    # Print summary report
    print(f"=== BLAST RADIUS & SECURITY AUDIT: [{verdict}] ===")
    print(f"Modified Files ({len(modified_files)}) | Declared in 02 ({len(declared_files)}) | Violations ({len(all_violations)})\n")

    if not all_violations:
        print("[OK] Zero secret leaks detected.")
        print("[OK] All modified files cleanly match approved 02 plan.")
    else:
        for idx, v in enumerate(all_violations, 1):
            print(f"{idx}. [{v['type']}] ({v['severity']}) {v['file']}: {v['description']}")
            if v.get("snippet"):
                print(f"   Snippet: {v['snippet']}")

    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(receipt, f, indent=2)
        print(f"\nAudit receipt saved to: {args.output}")

    # Exit code
    if is_fail:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
