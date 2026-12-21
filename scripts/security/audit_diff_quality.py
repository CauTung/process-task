#!/usr/bin/env python3
# ==============================================================================
# audit_diff_quality.py - Senior Stack-Agnostic Diff Reliability/Perf/Security Scanner
# Part of process-task skill (Antigravity Customization) — SSOT scanner shared with pr-code-review
# Scans ONLY newly added (`+`) lines in git diff (zero legacy noise) across any language:
#   - Security: SQL string interpolation, shell injection, XSS / code-eval sinks
#   - Loops & Complexity: infinite loop risk, nested O(n^2) loops, N+1 I/O in loops
#   - Reliability: missing HTTP timeouts, swallowed exceptions, uncleaned intervals, sync blocking I/O
#   - Queries: unbounded SELECT * / findAll() / objects.all()
# Inline suppression: `// pt-ignore`, `// cr-ignore`, `# pt-ignore`, `# cr-ignore`, `nosec`, `noqa`
# ==============================================================================

import argparse
import json
import os
import re
import subprocess
import sys
import time


IGNORED_EXTS = (
    ".md", ".json", ".lock", ".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp",
    ".woff", ".woff2", ".css", ".scss", ".min.js", ".min.css", ".map", ".yml", ".yaml",
)
IGNORED_DIRS = {"tasks", "tests", "__tests__", "test", "spec", "fixtures", "mocks", "node_modules", "vendor"}
SUPPRESS_TOKENS = ("pt-ignore", "cr-ignore", "nosec", "noqa")

LOOP_HEADER_RE = re.compile(
    r"\b(?:for\s*\(|for\s+[a-zA-Z0-9_,\s]+\s+in\b|while\s*\(|while\s+True\b|\.forEach\s*\(|foreach\s*\()"
)
UNBOUNDED_LOOP_START_RE = re.compile(r"(?:\bwhile\s*\(\s*true\s*\)|\bwhile\s+True\s*:|\bfor\s*\(\s*;\s*;\s*\))")
LOOP_EXIT_GUARD_RE = re.compile(r"\b(?:break|return|throw|raise|sys\.exit)\b")
LOOP_IO_CALL_RE = re.compile(
    r"\b(?:await\s+(?:fetch|axios|prisma\.|db\.|pool\.query|client\.query)|requests\.(?:get|post|put|patch|delete)|\.execute\(|->query\()"
)
HANDLER_PATH_RE = re.compile(r"(?:route|controller|handler|api|server|pages/api|app/api)", re.IGNORECASE)


def is_ignored_path(file_path):
    norm = file_path.replace("\\", "/")
    if norm.lower().endswith(IGNORED_EXTS):
        return True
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


def get_added_hunks(repo_dir, base_ref=None, head_ref=None, include_worktree=False):
    """Returns dict[file_path] -> list of (line_num, line_text) for added lines only."""
    if not os.path.exists(os.path.join(repo_dir, ".git")):
        return {}
    if base_ref and include_worktree:
        mb = run_cmd(["git", "-C", repo_dir, "merge-base", base_ref, head_ref or "HEAD"])
        if mb.returncode == 0 and mb.stdout.strip():
            res = run_cmd(["git", "-C", repo_dir, "diff", "--unified=0", mb.stdout.strip()])
        else:
            res = run_cmd(["git", "-C", repo_dir, "diff", "--unified=0", "HEAD"])
            if res.returncode != 0:
                res = run_cmd(["git", "-C", repo_dir, "diff", "--unified=0"])
    elif base_ref:
        target_spec = f"{base_ref}...{head_ref or 'HEAD'}"
        res = run_cmd(["git", "-C", repo_dir, "diff", "--unified=0", target_spec])
    else:
        res = run_cmd(["git", "-C", repo_dir, "diff", "--unified=0", "HEAD"])
        if res.returncode != 0:
            res = run_cmd(["git", "-C", repo_dir, "diff", "--unified=0"])
    if res.returncode != 0:
        return {}

    file_lines = {}
    cur_file = None
    cur_line = 0
    for raw in res.stdout.splitlines():
        if raw.startswith("+++ b/"):
            cur_file = raw[6:].strip()
            cur_line = 0
        elif raw.startswith("+++ /dev/null"):
            cur_file = None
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
        "SQL_RAW_INTERPOLATION",
        "CRITICAL",
        re.compile(r"""\bsql\.raw\s*\(\s*`[^`]*\$\{"""),
        "Interpolated `sql.raw(\\`...${...}\\`)` bypasses parameterization; use tagged `sql\\`...\\`` bindings.",
    ),
    (
        "SHELL_INJECTION_RISK",
        "CRITICAL",
        re.compile(r"""\b(?:subprocess\.(?:run|Popen|call)\([^)]*shell\s*=\s*True|child_process\.exec\(\s*`[^`]*\$\{)"""),
        "Shell execution with `shell=True` or interpolated template string. Pass argv array (execFile/subprocess list) instead.",
    ),
    (
        "XSS_OR_CODE_EVAL_SINK",
        "CRITICAL",
        re.compile(
            r"""(?:\.\s*(?:innerHTML|outerHTML)\s*(?:\+?=)|\bdangerouslySetInnerHTML\b|\bv-html\s*=|\{!!\s*.+?\s*!!\}|\bdocument\.write\s*\(|\beval\s*\(|\bnew\s+Function\s*\()"""
        ),
        "Unsafe DOM XSS or dynamic code-evaluation sink; sanitize/escape or use safe text/template APIs.",
    ),
    # Reliability & Complexity (WARN -> senior review signal)
    (
        "MISSING_HTTP_TIMEOUT",
        "WARN",
        re.compile(r"""\b(?:requests\.(?:get|post|put|patch|delete|request)|urllib\.request\.urlopen)\((?![^)]*\btimeout\s*=)"""),
        "Outbound HTTP call without explicit `timeout=` can hang workers indefinitely.",
    ),
    (
        "SWALLOWED_EXCEPTION",
        "WARN",
        re.compile(r"""(?:catch\s*(?:\([^)]*\))?\s*\{\s*\}|\.catch\(\s*\(\s*\)\s*=>\s*\{\s*\}\s*\)|^\s*except(?:\s+[A-Za-z0-9_.,\s]+)?:\s*pass\s*$)"""),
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
        re.compile(r"""(?:["'`]\s*SELECT\s+\*\s+FROM\b|\.(?:findAll|objects\.all)\(\s*\))""", re.IGNORECASE),
        "Unbounded `SELECT *` or `.findAll()`/`.all()` couples callers to schema changes and risks unbounded memory loads.",
    ),
]

ORM_TAGGED_SQL_RE = re.compile(r"\b(?:sql|Prisma\.sql|SQL)\s*`")
RAW_SQL_ESCAPE_RE = re.compile(r"\bsql\.raw\s*\(")


def scan_file_lines(file_path, numbered_lines):
    findings = []
    if is_ignored_path(file_path):
        return findings

    has_clear_interval = any("clearInterval" in txt for _, txt in numbered_lines)
    loop_window = 0
    outer_loop_indent = -1
    outer_loop_ttl = 0

    for idx, (ln, txt) in enumerate(numbered_lines):
        stripped = txt.strip()
        if not stripped or stripped.startswith(("//", "#", "/*", "*")):
            continue
        if any(tok in txt for tok in SUPPRESS_TOKENS):
            continue

        indent = len(txt) - len(txt.lstrip(" \t"))

        # 1. Infinite loop without exit guard in the next 12 added lines
        if UNBOUNDED_LOOP_START_RE.search(stripped):
            lookahead = numbered_lines[idx + 1 : idx + 13]
            has_exit = any(LOOP_EXIT_GUARD_RE.search(l_txt) for _, l_txt in lookahead)
            if not has_exit:
                findings.append({
                    "rule": "INFINITE_LOOP_RISK",
                    "severity": "WARN",
                    "file": file_path,
                    "line": ln,
                    "snippet": stripped[:130],
                    "message": "Unbounded `while (true)` / `for (;;)` loop without visible `break`/`return`/`throw` exit guard.",
                })

        # 2. Nested O(n^2) loops & N+1 I/O in loop
        if LOOP_HEADER_RE.search(stripped):
            if outer_loop_ttl > 0 and indent > outer_loop_indent:
                findings.append({
                    "rule": "NESTED_LOOP_QUADRATIC",
                    "severity": "WARN",
                    "file": file_path,
                    "line": ln,
                    "snippet": stripped[:130],
                    "message": "Nested loop detected (potential O(n^2) complexity on unbounded inputs; consider Map/Set lookup).",
                })
            outer_loop_indent = indent
            outer_loop_ttl = 8
            loop_window = 6
        else:
            if outer_loop_ttl > 0:
                outer_loop_ttl -= 1
                if indent <= outer_loop_indent:
                    outer_loop_ttl = 0
            if loop_window > 0:
                loop_window -= 1
                if LOOP_IO_CALL_RE.search(stripped):
                    findings.append({
                        "rule": "N_PLUS_ONE_IO_IN_LOOP",
                        "severity": "WARN",
                        "file": file_path,
                        "line": ln,
                        "snippet": stripped[:130],
                        "message": "Network or DB I/O inside a loop (potential N+1 / latency cliff). Consider batching, JOIN, or bounded concurrency.",
                    })

        # 3. Uncleaned setInterval
        if "setInterval(" in stripped and not has_clear_interval:
            findings.append({
                "rule": "UNCLEANED_INTERVAL",
                "severity": "WARN",
                "file": file_path,
                "line": ln,
                "snippet": stripped[:130],
                "message": "`setInterval()` added without matching `clearInterval` cleanup in scanned lines.",
            })

        # 4. Line-level security & reliability rules
        for rule_id, sev, pat, msg in LINE_RULES:
            if rule_id == "SYNC_IO_IN_HANDLER" and not HANDLER_PATH_RE.search(file_path):
                continue
            if pat.search(stripped):
                if rule_id == "SQL_INTERPOLATION" and ORM_TAGGED_SQL_RE.search(stripped) and not RAW_SQL_ESCAPE_RE.search(stripped):
                    continue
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
    parser.add_argument("--base", help="Base git ref for branch/MR diff (`base...head`)")
    parser.add_argument("--head", default="HEAD", help="Head git ref/SHA when `--base` is provided (default: HEAD)")
    parser.add_argument("--include-worktree", action="store_true", help="With --base, diff merge-base to working tree (committed + staged + unstaged)")
    parser.add_argument("--strict", action="store_true", help="Exit 1 on WARN findings as well as CRITICAL")
    parser.add_argument("--output", help="Path to write JSON receipt")
    parser.add_argument("--json", action="store_true", help="Print pure JSON receipt to stdout")
    args = parser.parse_args()

    repo_dir = os.path.abspath(args.repo_dir)
    findings = []
    scanned = 0

    if args.file:
        for f in args.file:
            full = f if os.path.isabs(f) else os.path.join(repo_dir, f)
            if os.path.isfile(full):
                scanned += 1
                with open(full, encoding="utf-8", errors="ignore") as fh:
                    lines = [(idx, l.rstrip("\n")) for idx, l in enumerate(fh, 1)]
                findings.extend(scan_file_lines(f, lines))
    else:
        hunks = get_added_hunks(repo_dir, base_ref=args.base, head_ref=args.head, include_worktree=args.include_worktree)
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

    if args.json:
        print(json.dumps(receipt, indent=2))
    else:
        print(f"=== SENIOR DIFF QUALITY AUDIT: [{verdict}] (files={scanned}, critical={len(crit)}, warnings={len(warns)}) ===")
        for f in findings:
            print(f"  [{f['severity']}] {f['rule']} {f['file']}:{f['line']} -> {f['message']}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
