#!/usr/bin/env python3
# ==============================================================================
# audit_diff_quality.py - Senior Stack-Agnostic Diff Reliability/Perf/Security Scanner
# Part of process-task skill (Antigravity Customization) — SSOT scanner shared with pr-code-review
# Scans ONLY newly added (`+`) lines in git diff (zero legacy noise) across any language:
#   - Security: SQL string interpolation, shell injection, XSS / code-eval sinks
#   - Loops & Complexity: infinite loop risk, nested O(n^2) loops, N+1 I/O in loops
#   - Reliability: missing HTTP timeouts, swallowed exceptions, uncleaned intervals, sync blocking I/O
#   - Queries: unbounded SELECT * / findAll() / objects.all()
#   - Anti-Hardcoding Hygiene (WARN, Brownfield-aware): URLs/origins, fabricated default fallbacks,
#     entity IDs/thresholds, CSS hex colors outside tokens, localized UI copy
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
    ".woff", ".woff2", ".min.js", ".min.css", ".map", ".yml", ".yaml",
)
STYLE_EXTS = (".css", ".scss", ".less")
TEMPLATE_EXTS = (".liquid", ".hbs", ".html", ".jsx", ".tsx", ".vue", ".svelte", ".twig", ".blade.php")
IGNORED_DIRS = {"tasks", "tests", "__tests__", "test", "spec", "fixtures", "mocks", "node_modules", "vendor"}
HARNESS_IGNORED_PREFIXES = ("tasks/", ".gemini/", ".browser/", ".codegraph/", ".agents/", ".codex/")
SUPPRESS_TOKENS = ("pt-ignore", "cr-ignore", "nosec", "noqa")

CONFIG_OR_CONST_PATH_RE = re.compile(
    r"(?:(?:^|/)(?:config|configs|constants?|settings?|env|schemas?|migrations?|seeds?|presets?|tokens?|themes?|locales?|i18n|lang|messages)(?:/|[._-])|\.config\.[A-Za-z0-9]+$)",
    re.IGNORECASE,
)
TOKEN_STYLE_FILE_RE = re.compile(
    r"(?:^|[/._-])(?:tokens?|variables?|vars|theme|palette|colors?|presets?|tailwind)(?:[/._-]|$)",
    re.IGNORECASE,
)
I18N_DIRS = ("locales", "src/locales", "i18n", "src/i18n", "messages", "lang", "resources/lang")
EXEMPT_URL_HOSTS = {
    "w3.org", "www.w3.org", "schema.org", "ogp.me", "purl.org",
    "json-schema.org", "creativecommons.org", "opensource.org", "spdx.org",
    "example.com", "www.example.com", "example.org", "example.net",
}
FABRICATED_PLACEHOLDERS = {
    "n/a", "tbd", "todo", "untitled", "placeholder", "coming soon", "unknown", "lorem ipsum",
}

URL_IN_LITERAL_RE = re.compile(r"""["'`][^"'`]*?https?://([A-Za-z0-9._-]+(?::\d+)?)[^"'`]*["'`]""")
JS_FALLBACK_RE = re.compile(
    r"""(?:[A-Za-z_$][\w$]*(?:\??\.[A-Za-z_$][\w$]*|\[[^\]]+\])+|\b(?:props|settings|config|data|meta|metafields|product|item|user|section|block|options?|response|res|row|record)\b)\s*(?:\|\||\?\?)\s*(["'`])([^"'`]{2,80})\1"""
)
LIQUID_FALLBACK_RE = re.compile(r"""\|\s*default\s*:\s*(["'])([^"']{2,80})\1""")
PY_PHP_FALLBACK_RE = re.compile(r"""(?:\.get\s*\(\s*["'][^"']+["']\s*,\s*|[\w\])]\s+or\s+|\?\?\s*)(["'])([^"']{2,80})\1""")
GID_LITERAL_RE = re.compile(r"gid://[a-z0-9_-]+/[A-Za-z0-9_-]+/\d+", re.IGNORECASE)
ENTITY_ID_ASSIGN_RE = re.compile(r"""\b[A-Za-z_]*id\b\s*(?:===?|!==?|[:=])\s*["']?\d{7,}["']?""", re.IGNORECASE)
BUSINESS_THRESHOLD_RE = re.compile(
    r"""\b(?:free_?shipping(?:_?threshold)?|shipping_?threshold|min_?order|max_?order|discount_?threshold|order_?threshold|tax_?rate|commission_?rate|store_?id|shop_?id|account_?id|merchant_?id|location_?id|collection_?id|product_?id|variant_?id|customer_?id|vendor_?id|catalog_?id|price_?list_?id)\b\s*(?:===?|!==?|[<>]=?|[:=])\s*["']?(?:\d{2,}|\d+\.\d+)["']?""",
    re.IGNORECASE,
)
HEX_COLOR_RE = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
BW_HEX_COLORS = {"#000", "#000000", "#fff", "#ffffff"}
VAR_CALL_RE = re.compile(r"var\([^)]*\)")
CSS_TOKEN_DECL_RE = re.compile(r"^\s*(?:--|\$)[A-Za-z0-9_-]+\s*:")
CSS_TOKEN_DECL_INLINE_RE = re.compile(r"(?:^|(?<=[;{]))\s*(?:--|\$)[A-Za-z0-9_-]+\s*:[^;}]+")
TEMPLATE_STYLE_CTX_RE = re.compile(r"(?:\bstyle\b|(?:color|background(?:-color)?|border(?:-color)?|fill|stroke)\s*:)", re.IGNORECASE)
I18N_CALL_RE = re.compile(r"(?:\|\s*t\b|\bt\s*\(|\$t\s*\(|\bi18n\.t\s*\(|\buseTranslations\s*\(|\b__\s*\(|\btrans\s*\()")
TEMPLATE_INTERP_RE = re.compile(r"(?:\{\{|\$\{|<\%|<\?)")
UI_ATTR_COPY_RE = re.compile(r"""(?:placeholder|aria-label|title)\s*=\s*["']([^"'{<%]{4,80})["']""", re.IGNORECASE)
UI_TAG_COPY_RE = re.compile(r"<(?:button|a|label|h[1-6])\b[^>]*>\s*([A-Z][A-Za-z0-9,'’&!?./ -]{2,60})\s*</(?:button|a|label|h[1-6])>")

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
    norm = file_path.replace("\\", "/").lstrip("./")
    if norm.lower().endswith(IGNORED_EXTS):
        return True
    if any(norm.startswith(pref) or f"/{pref}" in f"/{norm}" for pref in HARNESS_IGNORED_PREFIXES):
        return True
    base = os.path.basename(norm)
    if base.startswith("test_") or ".spec." in base or ".test." in base:
        return True
    parts = [p for p in norm.split("/") if p]
    # Check relative/project path segments (skip leading /tmp/... prefix if explicit absolute path)
    if os.path.isabs(file_path):
        parts = parts[-3:]
    return any(seg in IGNORED_DIRS for seg in parts[:-1])


def _repo_has_i18n(repo_dir):
    if not repo_dir or not os.path.isdir(repo_dir):
        return False
    return any(os.path.isdir(os.path.join(repo_dir, rel)) for rel in I18N_DIRS)


def _is_fabricated_copy_literal(val):
    s = (val or "").strip()
    if not s:
        return False
    if s.startswith(("/", ".", "#")) or re.match(r"^https?://", s, re.IGNORECASE):
        return False
    if re.fullmatch(r"[\d.,%$€£¥\s+-]+", s):
        return False
    if re.fullmatch(r"[A-Z0-9_/-]+", s):
        return False
    if not any(ch.isspace() for ch in s):
        return s.lower() in FABRICATED_PLACEHOLDERS
    low = s.lower()
    if low in FABRICATED_PLACEHOLDERS or low.startswith("default "):
        return True
    words = re.findall(r"[A-Za-z]+", s)
    if len(words) >= 2 and (re.search(r"\b[A-Z][a-z]+", s) or re.search(r"[!?.:,]", s)):
        return True
    return False


def _has_non_bw_hex(text):
    cleaned = VAR_CALL_RE.sub("", CSS_TOKEN_DECL_INLINE_RE.sub("", text))
    for m in HEX_COLOR_RE.finditer(cleaned):
        if m.group(0).lower() not in BW_HEX_COLORS:
            return True
    return False


def _is_brownfield_hardcoded_style_file(full_path, file_path, added_line_nums, is_new_file):
    if is_new_file or not full_path or not os.path.isfile(full_path):
        return False
    try:
        with open(full_path, encoding="utf-8", errors="ignore") as fh:
            unchanged = [line.rstrip("\n") for idx, line in enumerate(fh, 1) if idx not in added_line_nums]
    except OSError:
        return False
    is_scss = file_path.lower().endswith(".scss")
    hex_count = 0
    for line in unchanged:
        st = line.strip()
        if not st or st.startswith(("/*", "*", "//")):
            continue
        if "var(--" in st:
            return False
        if is_scss and not CSS_TOKEN_DECL_RE.match(line) and re.search(r":[^;]*\$[A-Za-z_]", st):
            return False
        for m in HEX_COLOR_RE.finditer(VAR_CALL_RE.sub("", st)):
            if m.group(0).lower() not in BW_HEX_COLORS:
                hex_count += 1
    return hex_count >= 5


def _file_has_i18n(full_path, numbered_lines):
    if any(I18N_CALL_RE.search(txt) for _, txt in numbered_lines):
        return True
    if not full_path or not os.path.isfile(full_path):
        return False
    try:
        with open(full_path, encoding="utf-8", errors="ignore") as fh:
            return bool(I18N_CALL_RE.search(fh.read()))
    except OSError:
        return False


def run_cmd(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True)


def get_untracked_worktree_files(repo_dir):
    """Collect non-binary, non-ignored untracked files (<=512KB) in the working tree."""
    res = run_cmd(["git", "-C", repo_dir, "ls-files", "--others", "--exclude-standard"])
    if res.returncode != 0:
        return {}
    untracked = {}
    for raw in res.stdout.splitlines():
        rel_path = raw.strip()
        if not rel_path or is_ignored_path(rel_path):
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
            lines = raw_bytes.decode("utf-8", errors="ignore").splitlines()
            if lines:
                untracked[rel_path] = [(idx, line) for idx, line in enumerate(lines, 1)]
        except OSError:
            continue
    return untracked


def get_diff_hunks(repo_dir, base_ref=None, head_ref=None, include_worktree=False):
    """Returns (dict[file_path] -> list[(line_num, line_text)], set[new_file_paths])."""
    if not os.path.exists(os.path.join(repo_dir, ".git")):
        return {}, set()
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

    file_lines = {}
    new_files = set()
    if res.returncode == 0:
        cur_file = None
        cur_line = 0
        prev_was_devnull = False
        for raw in res.stdout.splitlines():
            if raw.startswith("--- /dev/null"):
                prev_was_devnull = True
            elif raw.startswith("--- "):
                prev_was_devnull = False
            elif raw.startswith("+++ b/"):
                cur_file = raw[6:].strip()
                cur_line = 0
                if prev_was_devnull:
                    new_files.add(cur_file)
                prev_was_devnull = False
            elif raw.startswith("+++ /dev/null"):
                cur_file = None
                prev_was_devnull = False
            elif raw.startswith("@@"):
                m = re.search(r"\+(\d+)", raw)
                cur_line = int(m.group(1)) if m else 0
            elif raw.startswith("+") and not raw.startswith("+++") and cur_file:
                file_lines.setdefault(cur_file, []).append((cur_line, raw[1:]))
                cur_line += 1

    # Only include untracked working-tree files for local/worktree scans;
    # keep strict `base...head` semantics when include_worktree=False (e.g. pr-code-review).
    if include_worktree or base_ref is None:
        for rel_path, lines in get_untracked_worktree_files(repo_dir).items():
            if rel_path not in file_lines:
                file_lines[rel_path] = lines
                new_files.add(rel_path)

    return file_lines, new_files


def get_added_hunks(repo_dir, base_ref=None, head_ref=None, include_worktree=False):
    """Returns dict[file_path] -> list of (line_num, line_text) for added lines only."""
    file_lines, _ = get_diff_hunks(
        repo_dir, base_ref=base_ref, head_ref=head_ref, include_worktree=include_worktree
    )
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


def scan_file_lines(file_path, numbered_lines, repo_dir=None, is_new_file=False, repo_has_i18n=False):
    findings = []
    if is_ignored_path(file_path):
        return findings

    norm_low = file_path.replace("\\", "/").lower()
    is_style = norm_low.endswith(STYLE_EXTS)
    is_template = norm_low.endswith(TEMPLATE_EXTS)
    is_config_or_const = bool(CONFIG_OR_CONST_PATH_RE.search(norm_low))
    is_token_style = bool(TOKEN_STYLE_FILE_RE.search(norm_low))
    full_path = None
    if os.path.isabs(file_path):
        full_path = file_path
    elif repo_dir:
        full_path = os.path.join(repo_dir, file_path)

    added_line_nums = {ln for ln, _ in numbered_lines}
    check_token_colors = (is_style or is_template) and not is_config_or_const and not is_token_style
    if check_token_colors and _is_brownfield_hardcoded_style_file(full_path, file_path, added_line_nums, is_new_file):
        check_token_colors = False

    check_ui_copy = False
    if is_template and not is_config_or_const:
        if (is_new_file and repo_has_i18n) or _file_has_i18n(full_path, numbered_lines):
            check_ui_copy = True

    def _add(rule_id, severity, line_num, snippet, message):
        findings.append({
            "rule": rule_id,
            "severity": severity,
            "file": file_path,
            "line": line_num,
            "snippet": snippet[:130],
            "message": message,
        })

    if is_style:
        if not check_token_colors:
            return findings
        for ln, txt in numbered_lines:
            stripped = txt.strip()
            if not stripped or stripped.startswith(("/*", "*", "//")):
                continue
            if any(tok in txt for tok in SUPPRESS_TOKENS):
                continue
            if CSS_TOKEN_DECL_RE.match(txt) or ":" not in stripped:
                continue
            if _has_non_bw_hex(stripped):
                _add(
                    "HARDCODED_DESIGN_TOKEN_COLOR",
                    "WARN",
                    ln,
                    stripped,
                    "Hardcoded hex color outside design tokens; reuse existing CSS custom property / theme token (or `pt-ignore: legacy` if intentional).",
                )
        return findings

    has_clear_interval = any("clearInterval" in txt for _, txt in numbered_lines)
    loop_window = 0
    outer_loop_indent = -1
    outer_loop_ttl = 0

    for idx, (ln, txt) in enumerate(numbered_lines):
        stripped = txt.strip()
        if not stripped or stripped.startswith(("//", "#", "/*", "*", "<!--", "{% comment", "{%- comment")):
            continue
        if any(tok in txt for tok in SUPPRESS_TOKENS):
            continue

        indent = len(txt) - len(txt.lstrip(" \t"))

        # 1. Infinite loop without exit guard in the next 12 added lines
        if UNBOUNDED_LOOP_START_RE.search(stripped):
            lookahead = numbered_lines[idx + 1 : idx + 13]
            has_exit = any(LOOP_EXIT_GUARD_RE.search(l_txt) for _, l_txt in lookahead)
            if not has_exit:
                _add(
                    "INFINITE_LOOP_RISK",
                    "WARN",
                    ln,
                    stripped,
                    "Unbounded `while (true)` / `for (;;)` loop without visible `break`/`return`/`throw` exit guard.",
                )

        # 2. Nested O(n^2) loops & N+1 I/O in loop
        if LOOP_HEADER_RE.search(stripped):
            if outer_loop_ttl > 0 and indent > outer_loop_indent:
                _add(
                    "NESTED_LOOP_QUADRATIC",
                    "WARN",
                    ln,
                    stripped,
                    "Nested loop detected (potential O(n^2) complexity on unbounded inputs; consider Map/Set lookup).",
                )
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
                    _add(
                        "N_PLUS_ONE_IO_IN_LOOP",
                        "WARN",
                        ln,
                        stripped,
                        "Network or DB I/O inside a loop (potential N+1 / latency cliff). Consider batching, JOIN, or bounded concurrency.",
                    )

        # 3. Uncleaned setInterval
        if "setInterval(" in stripped and not has_clear_interval:
            _add(
                "UNCLEANED_INTERVAL",
                "WARN",
                ln,
                stripped,
                "`setInterval()` added without matching `clearInterval` cleanup in scanned lines.",
            )

        # 4. Line-level security & reliability rules
        for rule_id, sev, pat, msg in LINE_RULES:
            if rule_id == "SYNC_IO_IN_HANDLER" and not HANDLER_PATH_RE.search(file_path):
                continue
            if pat.search(stripped):
                if rule_id == "SQL_INTERPOLATION" and ORM_TAGGED_SQL_RE.search(stripped) and not RAW_SQL_ESCAPE_RE.search(stripped):
                    continue
                _add(rule_id, sev, ln, stripped, msg)

        # 5. Anti-Hardcoding Hygiene rules (WARN only, Brownfield-aware)
        if not is_config_or_const:
            # 5a. Hardcoded URL / origin
            if "xmlns" not in stripped.lower():
                for m_url in URL_IN_LITERAL_RE.finditer(stripped):
                    host = m_url.group(1).split(":", 1)[0].lower().rstrip(".")
                    if host not in EXEMPT_URL_HOSTS:
                        _add(
                            "HARDCODED_URL_OR_ORIGIN",
                            "WARN",
                            ln,
                            stripped,
                            "Hardcoded URL/origin in source code; move to env/config/route helper (or add `pt-ignore: <reason>` if mandatory/legacy).",
                        )
                        break

            # 5b. Fabricated default fallback copy
            fb_hit = False
            for fb_pat in (JS_FALLBACK_RE, LIQUID_FALLBACK_RE, PY_PHP_FALLBACK_RE):
                for m_fb in fb_pat.finditer(stripped):
                    if _is_fabricated_copy_literal(m_fb.group(2)):
                        _add(
                            "FABRICATED_DEFAULT_FALLBACK",
                            "WARN",
                            ln,
                            stripped,
                            "Possible fabricated default copy fallback; source from i18n/schema or omit/empty-state when upstream data is absent (or `pt-ignore: <reason>` if required by AC).",
                        )
                        fb_hit = True
                        break
                if fb_hit:
                    break

            # 5c. Hardcoded entity ID / business threshold
            if (
                GID_LITERAL_RE.search(stripped)
                or ENTITY_ID_ASSIGN_RE.search(stripped)
                or BUSINESS_THRESHOLD_RE.search(stripped)
            ):
                _add(
                    "HARDCODED_ENTITY_ID_OR_THRESHOLD",
                    "WARN",
                    ln,
                    stripped,
                    "Hardcoded business threshold or entity ID in logic; move to config/settings/env (or `pt-ignore: <reason>` if mandatory/legacy).",
                )

        # 5d. Hardcoded hex color in template inline styles
        if check_token_colors and is_template and TEMPLATE_STYLE_CTX_RE.search(stripped) and not CSS_TOKEN_DECL_RE.match(txt):
            if _has_non_bw_hex(stripped):
                _add(
                    "HARDCODED_DESIGN_TOKEN_COLOR",
                    "WARN",
                    ln,
                    stripped,
                    "Hardcoded hex color outside design tokens; reuse existing CSS custom property / theme token (or `pt-ignore: legacy` if intentional).",
                )

        # 5e. Hardcoded UI copy inside localized file or new file in i18n repo
        if check_ui_copy and not I18N_CALL_RE.search(stripped) and not TEMPLATE_INTERP_RE.search(stripped):
            copy_hit = False
            for copy_pat in (UI_ATTR_COPY_RE, UI_TAG_COPY_RE):
                for m_cp in copy_pat.finditer(stripped):
                    val = m_cp.group(1).strip()
                    if len(re.findall(r"[A-Za-z]+", val)) >= 2:
                        _add(
                            "HARDCODED_UI_COPY_WITH_I18N",
                            "WARN",
                            ln,
                            stripped,
                            "Hardcoded UI copy in localized file/repo; move to locale/i18n dictionary or schema setting (or `pt-ignore: <reason>` if mandatory/legacy).",
                        )
                        copy_hit = True
                        break
                if copy_hit:
                    break

    return findings


def main():
    parser = argparse.ArgumentParser(description="Senior Stack-Agnostic Diff Risk Scanner")
    parser.add_argument("repo_dir", nargs="?", default=".", help="Target repository directory")
    parser.add_argument("--file", action="append", help="Explicit file(s) to scan instead of git diff")
    parser.add_argument("--base", help="Base git ref for branch/MR diff (`base...head`)")
    parser.add_argument("--head", default="HEAD", help="Head git ref/SHA when `--base` is provided (default: HEAD)")
    parser.add_argument("--include-worktree", action="store_true", help="With --base, diff merge-base to working tree (committed + staged + unstaged + untracked)")
    parser.add_argument("--strict", action="store_true", help="Exit 1 on WARN findings as well as CRITICAL")
    parser.add_argument("--output", help="Path to write JSON receipt")
    parser.add_argument("--json", action="store_true", help="Print pure JSON receipt to stdout")
    args = parser.parse_args()

    repo_dir = os.path.abspath(args.repo_dir)
    repo_has_i18n = _repo_has_i18n(repo_dir)
    findings = []
    scanned = 0

    if args.file:
        for f in args.file:
            full = f if os.path.isabs(f) else os.path.join(repo_dir, f)
            if os.path.isfile(full):
                scanned += 1
                with open(full, encoding="utf-8", errors="ignore") as fh:
                    lines = [(idx, l.rstrip("\n")) for idx, l in enumerate(fh, 1)]
                findings.extend(
                    scan_file_lines(f, lines, repo_dir=repo_dir, is_new_file=False, repo_has_i18n=repo_has_i18n)
                )
    else:
        hunks, new_files = get_diff_hunks(
            repo_dir, base_ref=args.base, head_ref=args.head, include_worktree=args.include_worktree
        )
        scanned = len(hunks)
        for fp, lines in hunks.items():
            findings.extend(
                scan_file_lines(
                    fp,
                    lines,
                    repo_dir=repo_dir,
                    is_new_file=(fp in new_files),
                    repo_has_i18n=repo_has_i18n,
                )
            )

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
