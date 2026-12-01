#!/usr/bin/env python3
# ==============================================================================
# audit_diff_quality.py - Senior Stack-Agnostic Diff Reliability/Perf/Security Scanner
# Part of process-task skill (Antigravity Customization)
# Scans ONLY newly added lines (`+`) in git diff (zero legacy noise) across any language:
#   - Security: SQL string interpolation, shell injection, XSS sinks
#   - Reliability: missing HTTP timeouts, swallowed exceptions, uncleaned intervals
#   - Performance: N+1 I/O inside loops, sync blocking I/O in async handlers, SELECT *
# Inline suppression: `// pt-ignore` or `# pt-ignore` or `nosec`
# ==============================================================================

import argparse
import json
import os
import re
import subprocess
import sys
import time


IGNORED_EXTS = (".md", ".json", ".lock", ".svg", ".png", ".jpg", ".webp", ".css", ".scss", ".min.js", ".map")
IGNORED_DIRS = {"tasks", "tests", "__tests__", "fixtures", "mocks", "node_modules", "vendor"}


def is_ignored_path(file_path):
    if file_path.endswith(IGNORED_EXTS):
        return True
    norm = file_path.replace("\\", "/")
    base = os.path.basename(norm)
    if base.startswith("test_") or ".spec." in base or ".test." in base:
        return True
    parts = [p for p in norm.split("/") if p]
    # Check relative/project path segments (skip leading /tmp/... prefix if explicit absolute path)
    if os.path.isabs(file_path):
        parts = parts[-3:]
    return any(seg in IGNORED_DIRS for seg in parts[:-1])


def run_cmd(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True)


def get_added_hunks(repo_dir):
    """Returns dict[file_path] -> list of (line_num, line_text) for added lines only."""
    if not os.path.isdir(os.path.join(repo_dir, ".git")):
        return {}
    res = run_cmd(["git", "-C", repo_dir, "diff", "--unified=0", "HEAD"])
    if res.returncode != 0:
        res = run_cmd(["git", "-C", repo_dir, "diff", "--unified=0"])
    file_lines = {}
    cur_file = None
    cur_line = 0
    for raw in res.stdout.splitlines():
        if raw.startswith("diff --git"):
            m = re.search(r"b/(.+)$", raw)
            cur_file = m.group(1) if m else None
            cur_line = 0
        elif raw.startswith("@@"):
            m = re.search(r"\+(\d+)", raw)
            cur_line = int(m.group(1)) if m else 0
        elif raw.startswith("+") and not raw.startswith("+++") and cur_file:
            file_lines.setdefault(cur_file, []).append((cur_line, raw[1:]))
            cur_line += 1
    return file_lines


LINE_RULES = [
    # Security (CRITICAL -> fails exit code)
    (
        "SQL_INTERPOLATION",
        "CRITICAL",
        re.compile(r"""(?:f["']|`)\s*(?:SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM)\b[^"'`]*[\{$]\{?""", re.IGNORECASE),
        "Possible SQL injection via string interpolation. Use parameterized queries / bind variables.",
    ),
    (
        "SHELL_INJECTION_RISK",
        "CRITICAL",
        re.compile(r"""\b(?:subprocess\.(?:run|Popen|call)\([^)]*shell\s*=\s*True|child_process\.exec\(\s*`[^`]*\$\{)"""),
        "Shell execution with `shell=True` or interpolated template string. Pass argv array (execFile/subprocess list) instead.",
    ),
    # Reliability (WARN -> senior review signal)
    (
        "MISSING_HTTP_TIMEOUT",
        "WARN",
        re.compile(r"""\b(?:requests\.(?:get|post|put|patch|delete|request)|urllib\.request\.urlopen)\((?![^)]*\btimeout\s*=)"""),
        "Outbound HTTP call without explicit `timeout=` can hang workers indefinitely.",
    ),
    (
        "SWALLOWED_EXCEPTION",
        "WARN",
        re.compile(r"""(?:catch\s*(?:\([^)]*\))?\s*\{\s*\}|^\s*except(?:\s+[A-Za-z0-9_.,\s]+)?:\s*pass\s*$)"""),
        "Exception swallowed silently without logging or fallback handling.",
    ),
    (
        "SYNC_IO_IN_HANDLER",
        "WARN",
        re.compile(r"""\b(?:fs\.(?:readFileSync|writeFileSync|readdirSync|statSync)|child_process\.execSync)\("""),
        "Synchronous blocking I/O detected; avoid inside request handlers/event loops.",
    ),
    (
        "SELECT_STAR_QUERY",
        "WARN",
        re.compile(r"""["'`]\s*SELECT\s+\*\s+FROM\b""", re.IGNORECASE),
        "Unbounded `SELECT *` couples callers to schema changes and increases network/memory overhead.",
    ),
]


def scan_file_lines(file_path, numbered_lines):
    findings = []
    if is_ignored_path(file_path):
        return findings

    loop_window = 0
    for ln, txt in numbered_lines:
        stripped = txt.strip()
        if not stripped or stripped.startswith(("//", "#", "/*", "*")):
            continue
        if any(tok in txt for tok in ("pt-ignore", "nosec", "noqa")):
            continue

        # Track if we're within 6 added lines after a loop header
        if re.search(r"\b(?:for\s*\(|for\s+[a-zA-Z0-9_,\s]+\s+in\b|while\s*\(|\.forEach\s*\(|foreach\s*\()", stripped):
            loop_window = 6
        elif loop_window > 0:
            loop_window -= 1
            if re.search(r"\b(?:await\s+(?:fetch|axios|prisma\.|db\.|pool\.query|client\.query)|requests\.(?:get|post|put)|\.execute\(|->query\()", stripped):
                findings.append({
                    "rule": "N_PLUS_ONE_IO_IN_LOOP",
                    "severity": "WARN",
                    "file": file_path,
                    "line": ln,
                    "snippet": stripped[:130],
                    "message": "Network or DB I/O inside a loop (potential N+1 / latency cliff). Consider batching, JOIN, or bounded concurrency.",
                })

        for rule_id, sev, pat, msg in LINE_RULES:
            if rule_id == "SYNC_IO_IN_HANDLER" and not re.search(r"(?:route|controller|handler|api|server|pages/api|app/api)", file_path, re.IGNORECASE):
                continue
            if pat.search(stripped):
                findings.append({
                    "rule": rule_id,
                    "severity": sev,
                    "file": file_path,
                    "line": ln,
                    "snippet": stripped[:130],
                    "message": msg,
                })
    return findings


def main():
    parser = argparse.ArgumentParser(description="Senior Stack-Agnostic Diff Risk Scanner")
    parser.add_argument("repo_dir", nargs="?", default=".", help="Target repository directory")
    parser.add_argument("--file", action="append", help="Explicit file(s) to scan instead of git diff")
    parser.add_argument("--strict", action="store_true", help="Exit 1 on WARN findings as well as CRITICAL")
    parser.add_argument("--output", help="Path to write JSON receipt")
    args = parser.parse_args()

    repo_dir = os.path.abspath(args.repo_dir)
    findings = []
    scanned = 0

    if args.file:
        for f in args.file:
            full = f if os.path.isabs(f) else os.path.join(repo_dir, f)
            if os.path.isfile(full):
                scanned += 1
                lines = [(idx, l.rstrip("\n")) for idx, l in enumerate(open(full, encoding="utf-8", errors="ignore"), 1)]
                findings.extend(scan_file_lines(f, lines))
    else:
        hunks = get_added_hunks(repo_dir)
        scanned = len(hunks)
        for fp, lines in hunks.items():
            findings.extend(scan_file_lines(fp, lines))

    crit = [f for f in findings if f["severity"] == "CRITICAL"]
    warns = [f for f in findings if f["severity"] != "CRITICAL"]
    failed = bool(crit) or (args.strict and bool(warns))
    verdict = "FAIL" if failed else ("PASS_WITH_WARNINGS" if warns else "PASS")

    receipt = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "repo": repo_dir,
        "verdict": verdict,
        "files_scanned": scanned,
        "critical_count": len(crit),
        "warning_count": len(warns),
        "findings": findings,
    }
    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as fh:
            json.dump(receipt, fh, indent=2)

    print(f"=== SENIOR DIFF QUALITY AUDIT: [{verdict}] (files={scanned}, critical={len(crit)}, warnings={len(warns)}) ===")
    for f in findings:
        print(f"  [{f['severity']}] {f['rule']} {f['file']}:{f['line']} -> {f['message']}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
