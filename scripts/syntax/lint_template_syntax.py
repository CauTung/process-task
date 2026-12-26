#!/usr/bin/env python3
# ==============================================================================
# lint_template_syntax.py - Fast Template Syntax & Build Error Linter
# Part of process-task skill (Antigravity Customization)
# Supports: Shopify Liquid (.liquid), BigCommerce Stencil Handlebars (.html, .hbs),
#           Magento 2 / Adobe Commerce Layout XML (.xml) & PHTML (.phtml), JSON Schemas (.json)
# Usage: ./scripts/syntax/lint_template_syntax.py [FILES_OR_DIR] [--git-diff] [--repo REPO_DIR]
# Example: ./scripts/syntax/lint_template_syntax.py sections/header.liquid
#          ./scripts/syntax/lint_template_syntax.py --git-diff
# ==============================================================================

import argparse
import json
import os
import re
import shutil
import subprocess
import sys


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


def _is_ignored_template_path(rel_path):
    clean = rel_path.strip("/")
    return any(clean == p or clean.startswith(p + "/") for p in ("tasks", ".browser", ".gemini", ".agents", "node_modules"))


def get_modified_template_files(repo_dir, task_dir=None, base_branch=None):
    """
    Resolves modified template files across 3 resilient tiers:
    1. Working tree status (uncommitted / staged)
    2. Branch commits compared to base branch (origin/<base_branch>...HEAD) - catches already-pushed/committed code
    3. Declared files in tasks/<TASK_DIR>/02_analysis_and_estimation.md
    """
    files = set()
    template_exts = (".liquid", ".html", ".hbs", ".handlebars", ".phtml", ".xml", ".json")

    # Tier 1: Check working tree status
    try:
        status_res = subprocess.run(
            ["git", "-C", repo_dir, "status", "--porcelain"],
            capture_output=True, text=True, check=False
        )
        for line in status_res.stdout.splitlines():
            if line:
                path = line[3:].strip()
                if " -> " in path:
                    path = path.split(" -> ")[1].strip()
                if path.endswith(template_exts) and not _is_ignored_template_path(path):
                    full = os.path.join(repo_dir, path)
                    if os.path.exists(full):
                        files.add(full)
    except Exception:
        pass

    # Tier 2: Check committed changes on task branch compared to base branch (e.g. origin/master...HEAD)
    resolved_base = base_branch or detect_base_branch(repo_dir)
    ref_specs = [f"origin/{resolved_base}...HEAD", f"{resolved_base}...HEAD"]
    if not files:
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
                    if path.endswith(template_exts) and not _is_ignored_template_path(path):
                        full = os.path.join(repo_dir, path)
                        if os.path.exists(full):
                            files.add(full)
                if files:
                    break
        except Exception:
            pass

    # Tier 3: Check declared files in 02_analysis_and_estimation.md if task_dir provided
    if task_dir and os.path.exists(task_dir):
        plan_p = os.path.join(task_dir, "02_analysis_and_estimation.md")
        if os.path.exists(plan_p):
            try:
                with open(plan_p, "r", encoding="utf-8") as pf:
                    content = pf.read()
                matches = re.findall(r"`([^`]+?\.[a-zA-Z0-9]+)`", content)
                for m in matches:
                    if m.endswith(template_exts):
                        clean_path = m.strip("/")
                        full = os.path.join(repo_dir, clean_path)
                        if os.path.exists(full):
                            files.add(full)
            except Exception:
                pass

    return sorted(list(files))


def lint_liquid_content(content, file_path):
    issues = []
    lines = content.splitlines()

    # 1. Check for Common Liquid AI Hallucinations
    for idx, line in enumerate(lines, 1):
        # Mismatched tag/variable braces: {{ ... %} or {% ... }}
        if re.search(r"\{\{[-]?\s*[^}]*?[-]?%\}", line):
            issues.append({
                "line": idx,
                "file": file_path,
                "type": "BRACE_MISMATCH",
                "message": "Malformed Liquid braces: opened with `{{` but closed with `%}`."
            })
        if re.search(r"\{%[-]?\s*[^%]*?[-]?\}\}", line):
            issues.append({
                "line": idx,
                "file": file_path,
                "type": "BRACE_MISMATCH",
                "message": "Malformed Liquid braces: opened with `{%` but closed with `}}`."
            })

        # Liquid elseif / else if hallucination
        if re.search(r"\{%[-]?\s*(?:elseif|else\s+if)\b", line):
            issues.append({
                "line": idx,
                "file": file_path,
                "type": "INVALID_LIQUID_TAG",
                "message": "Invalid Liquid tag: `{% elseif %}` or `{% else if %}`. In Liquid, the tag is strictly `{% elsif %}`."
            })

        # Liquid spaced end tags: {% end if %}, {% end for %}
        spaced_end = re.search(r"\{%[-]?\s*end\s+(if|for|unless|case|capture|form|paginate|schema|style|javascript)\b", line)
        if spaced_end:
            correct = "end" + spaced_end.group(1)
            issues.append({
                "line": idx,
                "file": file_path,
                "type": "SPACED_END_TAG",
                "message": "Invalid spaced end tag `{% end " + spaced_end.group(1) + " %}`. In Liquid, end tags are single words: `{% " + correct + " %}`."
            })

        # Empty filter argument: | filter: } or | filter: %
        if re.search(r"\|\s*[a-zA-Z0-9_]+\s*:\s*[-]?[\}%]", line):
            issues.append({
                "line": idx,
                "file": file_path,
                "type": "EMPTY_FILTER_ARG",
                "message": "Liquid filter has trailing colon `:` with missing argument before tag closing."
            })

        # Shopify Liquid does NOT support grouping parentheses in {% if (...) %} / {% elsif %} / {% unless %}
        for cond_m in re.finditer(r"\{%[-]?\s*(?:if|elsif|unless)\s+(.*?)[-]?%\}", line):
            cond_expr = re.sub(r"""(?:'[^']*'|"[^"]*")""", "", cond_m.group(1))
            if "(" in cond_expr or ")" in cond_expr:
                issues.append({
                    "line": idx,
                    "file": file_path,
                    "type": "LIQUID_GROUPING_PARENS",
                    "message": "Shopify Liquid does not support grouping parentheses `(...)` in `if`/`elsif`/`unless` conditions — split into nested `if` blocks or intermediate boolean `assign` variables."
                })

    # 2. Block Tag Balance (Stack validation) + Shopify OS 2.0 `{% liquid ... %}` block validation
    # Ignore raw blocks and comments while preserving newlines for accurate line numbers
    keep_newlines = lambda m: "\n" * m.group(0).count("\n")
    clean_content = re.sub(r"\{%[-]?\s*comment\s*[-]?%\}.*?\{%[-]?\s*endcomment\s*[-]?%\}", keep_newlines, content, flags=re.DOTALL)
    clean_content = re.sub(r"\{%[-]?\s*raw\s*[-]?%\}.*?\{%[-]?\s*endraw\s*[-]?%\}", keep_newlines, clean_content, flags=re.DOTALL)

    # 2a. Validate `{% liquid ... %}` blocks (Shopify OS 2.0)
    liquid_block_tags = {"if", "for", "unless", "case", "capture", "form", "paginate"}
    liquid_block_re = re.compile(r"\{%[-]?\s*liquid\b(.*?)[-]?%\}", flags=re.DOTALL)
    for lb_match in liquid_block_re.finditer(clean_content):
        block_start_line = clean_content[:lb_match.start()].count("\n") + 1
        body = lb_match.group(1)
        lb_stack = []
        in_lb_comment = False
        for offset, raw_stmt in enumerate(body.splitlines()):
            ln = block_start_line + offset
            stmt = raw_stmt.strip()
            if not stmt or stmt.startswith("#"):
                continue
            if stmt == "comment":
                in_lb_comment = True
                continue
            if stmt == "endcomment":
                in_lb_comment = False
                continue
            if in_lb_comment:
                continue

            if re.match(r"^(?:elseif|else\s+if)\b", stmt):
                issues.append({
                    "line": ln,
                    "file": file_path,
                    "type": "INVALID_LIQUID_TAG",
                    "message": "Invalid Liquid tag in `{% liquid %}` block: `elseif`/`else if`. Use `elsif`."
                })
                continue

            sp_end = re.match(r"^end\s+(if|for|unless|case|capture|form|paginate)\b", stmt)
            if sp_end:
                issues.append({
                    "line": ln,
                    "file": file_path,
                    "type": "SPACED_END_TAG",
                    "message": f"Invalid spaced end tag `end {sp_end.group(1)}` in `{{% liquid %}}` block. Use `end{sp_end.group(1)}`."
                })
                continue

            cond_lb = re.match(r"^(?:if|elsif|unless)\s+(.+)$", stmt)
            if cond_lb:
                cond_expr = re.sub(r"""(?:'[^']*'|"[^"]*")""", "", cond_lb.group(1))
                if "(" in cond_expr or ")" in cond_expr:
                    issues.append({
                        "line": ln,
                        "file": file_path,
                        "type": "LIQUID_GROUPING_PARENS",
                        "message": "Shopify Liquid does not support grouping parentheses `(...)` in `if`/`elsif`/`unless` conditions inside `{% liquid %}`."
                    })

            first_tok = stmt.split(None, 1)[0]
            if first_tok in liquid_block_tags:
                lb_stack.append((first_tok, ln))
            elif first_tok.startswith("end") and first_tok[3:] in liquid_block_tags:
                expected_start = first_tok[3:]
                if not lb_stack:
                    issues.append({
                        "line": ln,
                        "file": file_path,
                        "type": "ORPHAN_END_TAG",
                        "message": f"Unexpected closing tag `{first_tok}` inside `{{% liquid %}}` without matching `{expected_start}`."
                    })
                else:
                    last_tag, last_line = lb_stack.pop()
                    if last_tag != expected_start:
                        issues.append({
                            "line": ln,
                            "file": file_path,
                            "type": "TAG_MISMATCH",
                            "message": f"Mismatched closing tag `{first_tok}` inside `{{% liquid %}}`. Expected `end{last_tag}` from line {last_line}."
                        })
        for unclosed_tag, u_line in lb_stack:
            issues.append({
                "line": u_line,
                "file": file_path,
                "type": "UNCLOSED_TAG",
                "message": f"Unclosed Liquid tag `{unclosed_tag}` inside `{{% liquid %}}` from line {u_line}. Missing `end{unclosed_tag}`."
            })

    clean_content = liquid_block_re.sub(keep_newlines, clean_content)

    stack = []
    tag_regex = re.compile(r"\{%[-]?\s*(if|for|unless|case|capture|form|paginate|style|javascript|schema|endif|endfor|endunless|endcase|endcapture|endform|endpaginate|endstyle|endjavascript|endschema)\b")

    for match in tag_regex.finditer(clean_content):
        tag = match.group(1)
        line_num = clean_content[:match.start()].count("\n") + 1

        if tag.startswith("end"):
            expected_start = tag[3:]
            if not stack:
                issues.append({
                    "line": line_num,
                    "file": file_path,
                    "type": "ORPHAN_END_TAG",
                    "message": "Unexpected closing tag `{% " + tag + " %}` without matching opening `{% " + expected_start + " %}`."
                })
            else:
                last_tag, last_line = stack.pop()
                if last_tag != expected_start:
                    issues.append({
                        "line": line_num,
                        "file": file_path,
                        "type": "TAG_MISMATCH",
                        "message": "Mismatched closing tag `{% " + tag + " %}`. Expected closing for `{% " + last_tag + " %}` from line " + str(last_line) + "."
                    })
        else:
            stack.append((tag, line_num))

    for unclosed_tag, u_line in stack:
        issues.append({
            "line": u_line,
            "file": file_path,
            "type": "UNCLOSED_TAG",
            "message": "Unclosed Liquid tag `{% " + unclosed_tag + " %}` from line " + str(u_line) + ". Missing `{% end" + unclosed_tag + " %}`."
        })

    # 3. Section Schema JSON Validation
    schema_matches = re.findall(r"\{%[-]?\s*schema\s*[-]?%\}(.*?)\{%[-]?\s*endschema\s*[-]?%\}", content, flags=re.DOTALL)
    for schema_text in schema_matches:
        schema_clean = schema_text.strip()
        if schema_clean:
            try:
                json.loads(schema_clean)
            except json.JSONDecodeError as err:
                # Find line number of schema start
                schema_pos = content.find(schema_text)
                schema_start_line = content[:schema_pos].count("\n") + 1 + err.lineno - 1
                issues.append({
                    "line": schema_start_line,
                    "file": file_path,
                    "type": "INVALID_SCHEMA_JSON",
                    "message": f"Invalid JSON in section `{{% schema %}}`: {err.msg} (col {err.colno}). Shopify CLI will fail build."
                })

    return issues


def lint_handlebars_content(content, file_path):
    issues = []
    lines = content.splitlines()

    for idx, line in enumerate(lines, 1):
        # BigCommerce Stencil Subexpression Bug: (or ...) or (and ...) inside if
        # e.g., {{#if (or a b)}} or {{else if (or a b)}}
        if re.search(r"\{\{(?:#if|else\s+if)\s+\((?:or|and)\b", line):
            issues.append({
                "line": idx,
                "file": file_path,
                "type": "STENCIL_SUBEXPR_ERROR",
                "message": (
                    "BigCommerce Stencil does not support `(or ...)` or `(and ...)` as subexpressions in `{{#if}}` / `{{else if}}`. "
                    "Use Stencil block helper `{{#or a b}}...{{/or}}` instead (per Project CONSTRAINTS.md)."
                )
            })

        # Handlebars {{#elseif}} or {{elseif}}
        if re.search(r"\{\{#?elseif\b", line):
            issues.append({
                "line": idx,
                "file": file_path,
                "type": "INVALID_HBS_HELPER",
                "message": "Invalid Handlebars syntax `{{elseif}}`. In Handlebars/Stencil, use `{{else if ...}}`."
            })

    # Block Tag Balance: {{#block}} ... {{/block}}
    stack = []
    # Match {{#helper ...}} or {{/helper}} (allowing optional whitespace after # or /, e.g. {{# if cond}})
    tag_regex = re.compile(r"\{\{([#/])\s*([a-zA-Z0-9_\-]+)")
    clean_content = re.sub(r"\{\{!--.*?--\}\}", lambda m: "\n" * m.group(0).count("\n"), content, flags=re.DOTALL)

    for match in tag_regex.finditer(clean_content):
        prefix = match.group(1)
        helper = match.group(2)
        line_num = clean_content[:match.start()].count("\n") + 1

        # Skip block comments or partials
        if helper in ["else"]:
            continue

        if prefix == "#":
            stack.append((helper, line_num))
        elif prefix == "/":
            if not stack:
                issues.append({
                    "line": line_num,
                    "file": file_path,
                    "type": "ORPHAN_HBS_END",
                    "message": "Unexpected closing Handlebars block `{{/" + helper + "}}` without matching opening block."
                })
            else:
                last_helper, last_line = stack.pop()
                if last_helper != helper:
                    issues.append({
                        "line": line_num,
                        "file": file_path,
                        "type": "HBS_BLOCK_MISMATCH",
                        "message": "Mismatched Handlebars closing `{{/" + helper + "}}`. Expected closing for `{{#" + last_helper + "}}` from line " + str(last_line) + "."
                    })

    for unclosed_helper, u_line in stack:
        issues.append({
            "line": u_line,
            "file": file_path,
            "type": "UNCLOSED_HBS_BLOCK",
            "message": "Unclosed Handlebars block `{{#" + unclosed_helper + "}}` from line " + str(u_line) + ". Missing `{{/" + unclosed_helper + "}}`."
        })

    return issues


import xml.etree.ElementTree as ET


def lint_xml_content(content, file_path):
    issues = []
    try:
        ET.fromstring(content)
    except ET.ParseError as pe:
        # Extract line and column
        msg = str(pe)
        line_num = 1
        m = re.search(r"line (\d+)", msg)
        if m:
            line_num = int(m.group(1))
        issues.append({
            "line": line_num,
            "file": file_path,
            "type": "MALFORMED_XML",
            "message": f"XML Parse Error: {msg}"
        })
    return issues


def lint_phtml_content(content, file_path):
    issues = []
    # If php CLI is available, run php -l
    if shutil.which("php"):
        res = subprocess.run(["php", "-l", file_path], capture_output=True, text=True)
        if res.returncode != 0:
            m = re.search(r"on line (\d+)", res.stdout or res.stderr)
            line_num = int(m.group(1)) if m else 1
            issues.append({
                "line": line_num,
                "file": file_path,
                "type": "PHP_SYNTAX_ERROR",
                "message": (res.stdout or res.stderr).strip().splitlines()[0]
            })
    else:
        # Fallback heuristic: check unclosed <?php blocks
        open_php = len(re.findall(r"<\?php", content))
        close_php = len(re.findall(r"\?>", content))
        if open_php > close_php and not content.rstrip().endswith(";"):
            # Note: trailing pure php without closing ?> is allowed in PSR-12, so only flag if odd unclosed syntax
            pass
    return issues


def lint_json_content(content, file_path):
    issues = []
    # Shopify auto-generated JSON files (locales/*.json, templates/*.json) may have a leading /* ... */ comment block
    clean_content = content
    if clean_content.lstrip().startswith("/*"):
        clean_content = re.sub(
            r"^\s*/\*[\s\S]*?\*/\s*",
            lambda m: "\n" * m.group(0).count("\n"),
            clean_content,
            count=1,
        )
    try:
        json.loads(clean_content)
    except json.JSONDecodeError as je:
        issues.append({
            "line": je.lineno,
            "file": file_path,
            "type": "INVALID_JSON",
            "message": f"JSON Syntax Error: {je.msg}"
        })
    return issues


def lint_file(file_path):
    if not os.path.exists(file_path):
        return []

    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
    except Exception as e:
        return [{"line": 0, "file": file_path, "type": "READ_ERROR", "message": str(e)}]

    if file_path.endswith(".liquid"):
        return lint_liquid_content(content, file_path)
    elif file_path.endswith((".html", ".hbs", ".handlebars")):
        if "{{" in content or "{%" in content:
            if "{%" in content and file_path.endswith(".liquid"):
                return lint_liquid_content(content, file_path)
            return lint_handlebars_content(content, file_path)
    elif file_path.endswith(".xml"):
        # Check Magento / Adobe Commerce layout XML
        return lint_xml_content(content, file_path)
    elif file_path.endswith(".phtml"):
        # Check Magento 2 PHP templates
        return lint_phtml_content(content, file_path)
    elif file_path.endswith(".json"):
        # Lint config / schema JSON files
        return lint_json_content(content, file_path)
    return []


def main():
    parser = argparse.ArgumentParser(description="Template Syntax & Build Error Linter (Liquid & Stencil)")
    parser.add_argument("paths", nargs="*", help="File or directory paths to lint")
    parser.add_argument("--git-diff", action="store_true", help="Auto-detect modified template files via git")
    parser.add_argument("--repo", default=".", help="Repository root directory")
    parser.add_argument("--task-dir", default=None, help="Path to tasks/<TASK_DIR> for plan-declared file resolution")
    parser.add_argument("--base-branch", default=None, help="Base branch for git diff comparison")
    parser.add_argument("--json", action="store_true", help="Output pure JSON")

    args = parser.parse_args()
    repo_dir = os.path.abspath(args.repo)

    target_files = []
    if args.git_diff or not args.paths:
        target_files = get_modified_template_files(repo_dir, task_dir=args.task_dir, base_branch=args.base_branch)
        if not target_files and not args.paths:
            # Check current dir
            target_files = [f for f in os.listdir(".") if f.endswith((".liquid", ".html", ".hbs", ".phtml", ".xml", ".json"))]
    else:
        for p in args.paths:
            if os.path.isfile(p):
                target_files.append(p)
            elif os.path.isdir(p):
                for dirpath, _, filenames in os.walk(p):
                    for fn in filenames:
                        if fn.endswith((".liquid", ".html", ".hbs", ".phtml", ".xml", ".json")):
                            target_files.append(os.path.join(dirpath, fn))

    all_issues = []
    for tf in target_files:
        issues = lint_file(tf)
        all_issues.extend(issues)

    verdict = "PASS" if not all_issues else "FAIL"

    if args.json:
        print(json.dumps({
            "verdict": verdict,
            "scanned_files": target_files,
            "total_issues": len(all_issues),
            "issues": all_issues
        }, indent=2))
        sys.exit(1 if all_issues else 0)

    print(f"=== TEMPLATE SYNTAX LINTER: [{verdict}] ===")
    print(f"Scanned {len(target_files)} template file(s) | Detected {len(all_issues)} issue(s)\n")

    if not all_issues:
        print("[OK] Zero Liquid / Handlebars syntax errors detected.")
        print("[OK] Block tags cleanly balanced and schemas valid.")
        sys.exit(0)
    else:
        for idx, iss in enumerate(all_issues, 1):
            rel_file = os.path.relpath(iss["file"], repo_dir) if os.path.isabs(iss["file"]) else iss["file"]
            print(f"{idx}. [FAIL] {iss['type']} at {rel_file}:{iss['line']}")
            print(f"   {iss['message']}")

        print("\n=> Action Required: Fix template syntax errors before pushing or building theme.")
        sys.exit(1)


if __name__ == "__main__":
    main()
