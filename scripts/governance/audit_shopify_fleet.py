#!/usr/bin/env python3
# ==============================================================================
# audit_shopify_fleet.py - Shopify Multi-Project Fleet Auditor & Governance Matrix
# Part of process-task skill (Antigravity Customization)
# Usage: ./scripts/governance/audit_shopify_fleet.py [--root DIR] [--json]
# ==============================================================================

import argparse
import json
import os
import re
import subprocess
import sys

def find_shopify_repos(root_dir):
    """
    Finds all Shopify theme repositories under root_dir up to depth 4.
    A Shopify theme repository is identified by layout/theme.liquid or config/settings_schema.json.
    """
    shopify_repos = []
    for dirpath, dirnames, filenames in os.walk(root_dir):
        # Skip hidden folders, node_modules, vendor, dist, cache
        dirnames[:] = [d for d in dirnames if not d.startswith('.') and d not in ('node_modules', 'vendor', 'dist', 'cache', '.git')]
        
        rel_depth = len(os.path.relpath(dirpath, root_dir).split(os.sep))
        if rel_depth > 4:
            continue
            
        if "layout" in dirnames and os.path.exists(os.path.join(dirpath, "layout", "theme.liquid")):
            shopify_repos.append(dirpath)
        elif "config" in dirnames and os.path.exists(os.path.join(dirpath, "config", "settings_schema.json")) and dirpath not in shopify_repos:
            shopify_repos.append(dirpath)
            
    return sorted(shopify_repos)


def resolve_package_manager(repo_dir):
    if os.path.exists(os.path.join(repo_dir, "pnpm-lock.yaml")):
        return "pnpm"
    if os.path.exists(os.path.join(repo_dir, "yarn.lock")):
        return "yarn"
    if os.path.exists(os.path.join(repo_dir, "package-lock.json")):
        return "npm"
    if os.path.exists(os.path.join(repo_dir, "bun.lockb")):
        return "bun"
    if os.path.exists(os.path.join(repo_dir, "package.json")):
        return "npm"
    return "none"


def resolve_build_tool_and_command(repo_dir, pkg_mgr):
    pkg_json_path = os.path.join(repo_dir, "package.json")
    if not os.path.exists(pkg_json_path):
        return "none", None
        
    try:
        with open(pkg_json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return "unknown", None

    scripts = data.get("scripts", {})
    deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}

    bundler = "none"
    if "vite" in deps or os.path.exists(os.path.join(repo_dir, "vite.config.js")) or os.path.exists(os.path.join(repo_dir, "vite.config.ts")):
        bundler = "vite"
    elif "webpack" in deps or os.path.exists(os.path.join(repo_dir, "webpack.config.js")):
        bundler = "webpack"
    elif "gulp" in deps or os.path.exists(os.path.join(repo_dir, "gulpfile.js")):
        bundler = "gulp"
    elif "laravel-mix" in deps:
        bundler = "laravel-mix"

    build_cmd = None
    runner = pkg_mgr if pkg_mgr in ("npm", "pnpm", "yarn") else "npm"
    run_prefix = f"{runner} run" if runner == "npm" else runner

    for candidate in ["build", "prod", "production", "dist", "compile"]:
        if candidate in scripts:
            build_cmd = f"{run_prefix} {candidate}"
            break

    return bundler, build_cmd


def get_git_info(repo_dir):
    try:
        res = subprocess.run(
            ["git", "-C", repo_dir, "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=2
        )
        if res.returncode == 0 and res.stdout.strip():
            base = res.stdout.strip().replace("origin/", "")
            return base
    except Exception:
        pass

    for candidate in ["main", "master", "staging", "development", "live"]:
        try:
            res = subprocess.run(
                ["git", "-C", repo_dir, "rev-parse", "--verify", f"origin/{candidate}"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=2
            )
            if res.returncode == 0:
                return candidate
        except Exception:
            pass

    return "unknown"


def audit_project_memory(repo_dir):
    """
    Checks for AGENTS.md, CLAUDE.md, and CONSTRAINTS.md either in repo_dir or parent dir.
    """
    parent_dir = os.path.dirname(repo_dir)
    agents_candidates = [
        os.path.join(repo_dir, "AGENTS.md"),
        os.path.join(repo_dir, "CLAUDE.md"),
        os.path.join(parent_dir, "AGENTS.md"),
        os.path.join(parent_dir, "CLAUDE.md")
    ]
    
    agents_path = None
    agents_content = ""
    for path in agents_candidates:
        if os.path.exists(path):
            agents_path = path
            try:
                with open(path, "r", encoding="utf-8") as f:
                    agents_content = f.read()
            except Exception:
                pass
            break

    constraints_candidates = [
        os.path.join(repo_dir, "tasks", "CONSTRAINTS.md"),
        os.path.join(parent_dir, "tasks", "CONSTRAINTS.md")
    ]
    constraints_path = None
    for path in constraints_candidates:
        if os.path.exists(path):
            constraints_path = path
            break

    # Analyze AGENTS.md contents
    uat_theme_id = None
    preview_url = None
    staging_mode = "unspecified"
    has_settings_guard = False

    if agents_content:
        # Search for theme id
        theme_match = re.search(r'(?:theme(?:_id)?|preview_theme_id)\s*[:=]\s*["\']?(\d{10,16})["\']?', agents_content, re.IGNORECASE)
        if theme_match:
            uat_theme_id = theme_match.group(1)
        else:
            url_match = re.search(r'preview_theme_id=(\d{10,16})', agents_content, re.IGNORECASE)
            if url_match:
                uat_theme_id = url_match.group(1)

        # Search for preview URL
        url_find = re.search(r'https?://[^\s"\'<>]+(?:preview_theme_id|\?theme_id)=[^\s"\'<>]+', agents_content)
        if url_find:
            preview_url = url_find.group(0)

        # Search for staging mode
        if re.search(r'(?:không cần tạo branch đệm|merge trực tiếp|direct.*staging)', agents_content, re.IGNORECASE):
            staging_mode = "direct"
        elif re.search(r'(?:nhánh đệm|buffer branch|-staging|-development)', agents_content, re.IGNORECASE):
            staging_mode = "buffer"

        # Search for settings_data.json guard
        if "settings_data.json" in agents_content:
            has_settings_guard = True

    return {
        "agents_file": agents_path,
        "constraints_file": constraints_path,
        "uat_theme_id": uat_theme_id,
        "preview_url": preview_url,
        "staging_mode": staging_mode,
        "has_settings_guard": has_settings_guard
    }


def audit_single_repo(repo_dir):
    pkg_mgr = resolve_package_manager(repo_dir)
    bundler, build_cmd = resolve_build_tool_and_command(repo_dir, pkg_mgr)
    base_branch = get_git_info(repo_dir)
    memory = audit_project_memory(repo_dir)

    status = "READY"
    issues = []
    if not memory["agents_file"]:
        status = "NEEDS_CONFIG"
        issues.append("Missing AGENTS.md")
    elif not memory["uat_theme_id"]:
        status = "NEEDS_UAT_INFO"
        issues.append("UAT Theme ID not found in AGENTS.md")

    if not memory["constraints_file"]:
        issues.append("Missing tasks/CONSTRAINTS.md")

    if not build_cmd and bundler != "none":
        issues.append("Bundler detected without build command")

    return {
        "repo": repo_dir,
        "pkg_manager": pkg_mgr,
        "bundler": bundler,
        "build_command": build_cmd,
        "base_branch": base_branch,
        "status": status,
        "issues": issues,
        **memory
    }


def _default_fleet_root():
    env_r = os.environ.get("PT_WORKSPACES_ROOT", "").strip()
    if env_r:
        first = os.path.expanduser(env_r.split(os.pathsep)[0].strip())
        if os.path.isdir(first):
            return first
    cfg_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "config", "local.json"))
    if os.path.isfile(cfg_path):
        try:
            roots = json.loads(open(cfg_path, encoding="utf-8").read()).get("workspaces_roots") or []
            if roots and os.path.isdir(os.path.expanduser(str(roots[0]))):
                return os.path.expanduser(str(roots[0]))
        except Exception:
            pass
    return os.getcwd()


def main():
    default_root = _default_fleet_root()
    parser = argparse.ArgumentParser(description="Audit Shopify Projects Fleet for Agent Harness Readiness")
    parser.add_argument("--root", default=default_root, help="Root directory to scan (default: PT_WORKSPACES_ROOT, config/local.json, or cwd)")
    parser.add_argument("--json", action="store_true", help="Output audit results in JSON format")
    args = parser.parse_args()

    repos = find_shopify_repos(args.root)
    results = [audit_single_repo(r) for r in repos]

    if args.json:
        print(json.dumps(results, indent=2))
        return

    print("=" * 105)
    print(f" SHOPIFY FLEET GOVERNANCE AUDIT REPORT ({len(results)} themes detected)")
    print("=" * 105)
    header = f"{'PROJECT DIRECTORY':<42} | {'PM/BUNDLER':<14} | {'BUILD CMD':<18} | {'STAGING':<9} | {'STATUS':<12}"
    print(header)
    print("-" * 105)

    for item in results:
        rel_path = os.path.relpath(item["repo"], args.root)
        pm_bundler = f"{item['pkg_manager']}/{item['bundler']}"
        bcmd = item['build_command'] or "(none)"
        bcmd_display = (bcmd[:16] + "..") if len(bcmd) > 18 else bcmd
        staging = item['staging_mode']
        status = item['status']
        print(f"{rel_path:<42} | {pm_bundler:<14} | {bcmd_display:<18} | {staging:<9} | {status:<12}")

    print("-" * 105)
    ready_count = sum(1 for r in results if r["status"] == "READY")
    needs_uat = sum(1 for r in results if r["status"] == "NEEDS_UAT_INFO")
    needs_cfg = sum(1 for r in results if r["status"] == "NEEDS_CONFIG")
    print(f"Summary: {ready_count} READY | {needs_uat} NEEDS_UAT_INFO | {needs_cfg} NEEDS_CONFIG | Total: {len(results)}")
    print("=" * 105)


if __name__ == "__main__":
    main()
