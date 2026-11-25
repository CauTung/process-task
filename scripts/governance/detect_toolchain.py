#!/usr/bin/env python3
# ==============================================================================
# detect_toolchain.py - Intelligent Project Profile & Build Toolchain Resolver
# Part of process-task skill (Antigravity Customization)
# Full 5-Group Coverage:
#   1. Modern Headless, Cloud SaaS & Serverless (Next.js, Fastify, SST, Drizzle)
#   2. Adobe Commerce / Magento 2 Enterprise Cloud (PHP 8.x, Composer, ece-tools)
#   3. Shopify Online Store 2.0 (Liquid, Theme App Extensions, Preact)
#   4. BigCommerce Enterprise Stencil & Middleware (Handlebars, Stencil CLI, SAP)
#   5. Developer Tooling, Automation & Agentic AI (Python 3.x, Node CLI, Task Sync)
# Usage: ./scripts/governance/detect_toolchain.py [REPO_DIR] [--json]
# ==============================================================================

import argparse
import json
import os
import re
import subprocess
import sys


def detect_package_manager(repo_dir, pkg_json, composer_json):
    # Monorepo / Node package managers
    if os.path.exists(os.path.join(repo_dir, "pnpm-lock.yaml")) or os.path.exists(os.path.join(repo_dir, "pnpm-workspace.yaml")):
        return "pnpm"
    elif os.path.exists(os.path.join(repo_dir, "yarn.lock")):
        return "yarn"
    elif os.path.exists(os.path.join(repo_dir, "bun.lockb")):
        return "bun"
    elif os.path.exists(os.path.join(repo_dir, "package-lock.json")):
        return "npm"
    
    # PHP / Composer priority when composer.json exists without frontend package lock
    if composer_json and (os.path.exists(os.path.join(repo_dir, "composer.lock")) or not pkg_json):
        return "composer"

    # Python priority
    if os.path.exists(os.path.join(repo_dir, "requirements.txt")) or os.path.exists(os.path.join(repo_dir, "pyproject.toml")):
        if os.path.exists(os.path.join(repo_dir, "poetry.lock")):
            return "poetry"
        elif os.path.exists(os.path.join(repo_dir, "Pipfile.lock")):
            return "pipenv"
        return "pip / venv"

    if pkg_json:
        return "npm"

    return "system / shell"


def detect_framework(repo_dir, pkg_json, composer_json):
    indicators = []

    # 1. Group 1: Modern Headless, Cloud SaaS & Serverless
    is_monorepo = os.path.exists(os.path.join(repo_dir, "pnpm-workspace.yaml")) or os.path.exists(os.path.join(repo_dir, "turbo.json"))
    has_sst = os.path.exists(os.path.join(repo_dir, "sst.config.ts")) or os.path.exists(os.path.join(repo_dir, "sst.config.js"))
    has_drizzle = os.path.exists(os.path.join(repo_dir, "drizzle.config.ts")) or os.path.exists(os.path.join(repo_dir, "drizzle.config.js"))
    has_serverless_yml = os.path.exists(os.path.join(repo_dir, "serverless.yml")) or os.path.exists(os.path.join(repo_dir, "serverless.ts"))

    # Inspect apps/ and packages/ in monorepos
    sub_deps = set()
    if is_monorepo:
        indicators.append("Turborepo / Monorepo")
        for sub_dir in ["apps", "packages"]:
            target_parent = os.path.join(repo_dir, sub_dir)
            if os.path.exists(target_parent) and os.path.isdir(target_parent):
                try:
                    for entry in os.listdir(target_parent):
                        sub_pkg_path = os.path.join(target_parent, entry, "package.json")
                        if os.path.exists(sub_pkg_path):
                            with open(sub_pkg_path, "r", encoding="utf-8") as sf:
                                sub_data = json.load(sf)
                                sub_deps.update(sub_data.get("dependencies", {}).keys())
                                sub_deps.update(sub_data.get("devDependencies", {}).keys())
                except Exception:
                    pass

    # Root dependencies
    root_deps = set()
    if pkg_json:
        root_deps.update(pkg_json.get("dependencies", {}).keys())
        root_deps.update(pkg_json.get("devDependencies", {}).keys())

    all_deps = root_deps.union(sub_deps)

    if "next" in all_deps or os.path.exists(os.path.join(repo_dir, "next.config.js")) or os.path.exists(os.path.join(repo_dir, "next.config.mjs")):
        indicators.append("Next.js")
    if "fastify" in all_deps:
        indicators.append("Fastify")
    if has_sst:
        indicators.append("SST (AWS Serverless)")
    elif has_serverless_yml:
        indicators.append("Serverless Framework")
    if has_drizzle or "drizzle-orm" in all_deps:
        indicators.append("Drizzle ORM")
    if "contentful" in all_deps or os.path.exists(os.path.join(repo_dir, "getContentfulEnvironment.js")):
        indicators.append("Contentful Headless CMS")
    if "algoliasearch" in all_deps:
        indicators.append("Algolia InstantSearch")
    if "tailwindcss" in all_deps or os.path.exists(os.path.join(repo_dir, "tailwind.config.ts")) or os.path.exists(os.path.join(repo_dir, "tailwind.config.js")):
        indicators.append("Tailwind CSS")

    # 2. Group 2: Adobe Commerce / Magento 2 Enterprise Cloud
    is_magento = (
        os.path.exists(os.path.join(repo_dir, "bin/magento")) or
        os.path.exists(os.path.join(repo_dir, ".magento.app.yaml")) or
        os.path.exists(os.path.join(repo_dir, "app/etc/di.xml")) or
        os.path.exists(os.path.join(repo_dir, "app/code")) or
        (composer_json and any("magento" in req for req in {**composer_json.get("require", {}), **composer_json.get("require-dev", {})}))
    )
    if is_magento:
        if os.path.exists(os.path.join(repo_dir, ".magento.app.yaml")):
            indicators.append("Adobe Commerce Cloud (Enterprise)")
        else:
            indicators.append("Magento 2 Enterprise / Open Source")
        if os.path.exists(os.path.join(repo_dir, "magepack.config.js")):
            indicators.append("Magepack Bundle")

    # 3. Group 3: Shopify Online Store 2.0
    is_shopify = (
        os.path.exists(os.path.join(repo_dir, "layout/theme.liquid")) or
        os.path.exists(os.path.join(repo_dir, "config/settings_schema.json")) or
        os.path.exists(os.path.join(repo_dir, "shopify.theme.toml"))
    )
    if is_shopify:
        indicators.append("Shopify Online Store 2.0 (Liquid)")
        if "preact" in all_deps:
            indicators.append("Preact Islands")

    # 4. Group 4: BigCommerce Enterprise Stencil
    is_stencil = (
        os.path.exists(os.path.join(repo_dir, "stencil.conf.js")) or
        os.path.exists(os.path.join(repo_dir, "stencil.conf.cjs")) or
        os.path.exists(os.path.join(repo_dir, ".stencil")) or
        os.path.exists(os.path.join(repo_dir, ".stencil-stage")) or
        os.path.exists(os.path.join(repo_dir, "secrets.stencil.json")) or
        (os.path.exists(os.path.join(repo_dir, "config.json")) and os.path.exists(os.path.join(repo_dir, "templates/pages")))
    )
    if is_stencil:
        indicators.append("BigCommerce Stencil (Handlebars)")

    # 5. Group 5: Developer Tooling, Automation & Agentic AI
    is_dev_tooling = (
        os.path.exists(os.path.join(repo_dir, "orchestrator_daemon.py")) or
        os.path.exists(os.path.join(repo_dir, "task_sync.py")) or
        os.path.exists(os.path.join(repo_dir, "requirements.txt")) or
        os.path.exists(os.path.join(repo_dir, "pyproject.toml"))
    )
    if is_dev_tooling and not is_shopify and not is_stencil and not is_magento and not is_monorepo:
        indicators.append("Developer Tooling & Automation Engine (Python 3.x)")

    # Fallback to general frontend libraries if still empty
    if not indicators and pkg_json:
        if "react" in all_deps:
            indicators.append("React")
        elif "preact" in all_deps:
            indicators.append("Preact")
        elif "vue" in all_deps:
            indicators.append("Vue.js")
        elif "svelte" in all_deps:
            indicators.append("Svelte")

    # Composite / Multi-Repo Workspace detection (when root is a multi-repo wrapper)
    if not indicators:
        sub_indicators = []
        try:
            for entry in sorted(os.listdir(repo_dir)):
                if entry.startswith(".") or entry in ["tasks", "node_modules", "vendor", "evidence"]:
                    continue
                sub_path = os.path.join(repo_dir, entry)
                if os.path.isdir(sub_path):
                    if (
                        os.path.exists(os.path.join(sub_path, "layout/theme.liquid")) or
                        os.path.exists(os.path.join(sub_path, "shopify.theme.toml"))
                    ):
                        sub_indicators.append(f"Shopify Theme [{entry}]")
                    elif (
                        os.path.exists(os.path.join(sub_path, "stencil.conf.js")) or
                        (os.path.exists(os.path.join(sub_path, "config.json")) and os.path.exists(os.path.join(sub_path, "templates/pages")))
                    ):
                        sub_indicators.append(f"BigCommerce Stencil [{entry}]")
                    elif (
                        os.path.exists(os.path.join(sub_path, "bin/magento")) or
                        os.path.exists(os.path.join(sub_path, ".magento.app.yaml"))
                    ):
                        sub_indicators.append(f"Magento 2 Enterprise [{entry}]")
                    elif os.path.exists(os.path.join(sub_path, "package.json")):
                        try:
                            with open(os.path.join(sub_path, "package.json"), "r", encoding="utf-8") as sf:
                                sub_data = json.load(sf)
                                s_deps = set(sub_data.get("dependencies", {}).keys()).union(sub_data.get("devDependencies", {}).keys())
                                if "next" in s_deps:
                                    sub_indicators.append(f"Next.js App [{entry}]")
                                elif "preact" in s_deps:
                                    sub_indicators.append(f"Preact App [{entry}]")
                                elif "react" in s_deps:
                                    sub_indicators.append(f"React App [{entry}]")
                                elif "vue" in s_deps:
                                    sub_indicators.append(f"Vue App [{entry}]")
                        except Exception:
                            pass
        except Exception:
            pass

        if sub_indicators:
            indicators.append("Multi-Repo Workspace (" + ", ".join(sub_indicators) + ")")

    if not indicators:
        return "Generic Web / Scripting"
    return " + ".join(indicators)


def resolve_tier1_commands(repo_dir, pkg_mgr, pkg_json, composer_json, framework):
    commands = {
        "build": None,
        "lint": None,
        "typecheck": None,
        "test": None
    }

    # 1. Monorepo / Node package commands
    if pkg_json and "scripts" in pkg_json:
        scripts = pkg_json["scripts"]
        # Build priority
        for b in ["build", "bundle", "prod", "production", "compile", "dev:build"]:
            if b in scripts:
                commands["build"] = f"{pkg_mgr} run {b}" if pkg_mgr not in ["yarn", "pnpm"] else f"{pkg_mgr} {b}"
                break

        # Lint priority
        for l in ["lint", "lint:js", "theme-check", "check", "format:check"]:
            if l in scripts:
                commands["lint"] = f"{pkg_mgr} run {l}" if pkg_mgr not in ["yarn", "pnpm"] else f"{pkg_mgr} {l}"
                break

        # Typecheck priority
        for tc in ["typecheck", "type-check", "tsc"]:
            if tc in scripts:
                commands["typecheck"] = f"{pkg_mgr} run {tc}" if pkg_mgr not in ["yarn", "pnpm"] else f"{pkg_mgr} {tc}"
                break

        # Test priority
        for t in ["test", "test:unit", "test:ci"]:
            if t in scripts and scripts[t] != 'echo "Error: no test specified" && exit 1':
                commands["test"] = f"{pkg_mgr} test" if pkg_mgr in ["npm", "pnpm", "yarn"] else f"{pkg_mgr} run {t}"
                break

    # 2. BigCommerce Stencil special commands
    if "BigCommerce Stencil" in framework and not commands["build"]:
        commands["build"] = "stencil bundle"

    # 3. Magento 2 / Composer commands
    if "Magento 2" in framework or "Adobe Commerce" in framework:
        if not commands["build"] and os.path.exists(os.path.join(repo_dir, "bin/magento")):
            commands["build"] = "php bin/magento setup:di:compile"
        if not commands["lint"]:
            if os.path.exists(os.path.join(repo_dir, "vendor/bin/phpcs")):
                commands["lint"] = "vendor/bin/phpcs"
            else:
                commands["lint"] = "find app/code -name '*.php' -exec php -l {} \\;"
        if not commands["test"]:
            if os.path.exists(os.path.join(repo_dir, "vendor/bin/phpunit")):
                commands["test"] = "vendor/bin/phpunit -c dev/tests/unit/phpunit.xml"

    # 4. Python Developer Tooling commands
    if "Python 3.x" in framework:
        if os.path.exists(os.path.join(repo_dir, "tests")):
            commands["test"] = "pytest tests/ -v" if subprocess.run(["which", "pytest"], capture_output=True).returncode == 0 else "python3 -m unittest discover tests/"
        if not commands["lint"]:
            commands["lint"] = "python3 -m py_compile *.py"

    return commands


def detect_git_base_branch(repo_dir):
    try:
        # Check default remote branch
        res = subprocess.run(
            ["git", "-C", repo_dir, "symbolic-ref", "refs/remotes/origin/HEAD"],
            capture_output=True, text=True
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip().split("/")[-1]

        # Check existing branches
        b_res = subprocess.run(
            ["git", "-C", repo_dir, "branch", "-r"],
            capture_output=True, text=True
        )
        remotes = b_res.stdout
        for candidate in ["production", "development", "staging", "main", "master", "dev"]:
            if f"origin/{candidate}" in remotes:
                return candidate
    except Exception:
        pass
    return "main"


def detect_deployment_archetype(framework):
    if "Shopify" in framework:
        return "Archetype A (Direct Preview Push / Shopify Theme ID)"
    elif "BigCommerce Stencil" in framework:
        return "Archetype A / B (Direct Stencil Push / Channel Preview or PR Staging)"
    elif "Adobe Commerce" in framework or "Magento 2" in framework:
        return "Archetype D (Adobe Commerce Cloud / Enterprise CI/CD)"
    elif "SST" in framework or "Serverless Framework" in framework:
        return "Archetype C (AWS Serverless Cloud IaC / SST Stage Deploy)"
    elif any(f in framework for f in ["Next.js", "React", "Preact", "Nuxt"]):
        return "Archetype B (PR-Gated CI/CD Staging)"
    elif "Developer Tooling" in framework:
        return "Archetype E (Developer CLI & Automation Engine / Local Test Suite)"
    return "Standard / Direct"


def main():
    parser = argparse.ArgumentParser(description="Intelligent Toolchain & Project Profile Resolver")
    parser.add_argument("repo_dir", nargs="?", default=".", help="Path to project repository")
    parser.add_argument("--json", action="store_true", help="Output pure JSON")

    args = parser.parse_args()
    repo_dir = os.path.abspath(args.repo_dir)

    pkg_json = None
    pkg_json_path = os.path.join(repo_dir, "package.json")
    if os.path.exists(pkg_json_path):
        try:
            with open(pkg_json_path, "r", encoding="utf-8") as f:
                pkg_json = json.load(f)
        except Exception:
            pass

    composer_json = None
    composer_json_path = os.path.join(repo_dir, "composer.json")
    if os.path.exists(composer_json_path):
        try:
            with open(composer_json_path, "r", encoding="utf-8") as f:
                composer_json = json.load(f)
        except Exception:
            pass

    framework = detect_framework(repo_dir, pkg_json, composer_json)
    pkg_mgr = detect_package_manager(repo_dir, pkg_json, composer_json)
    tier1_cmds = resolve_tier1_commands(repo_dir, pkg_mgr, pkg_json, composer_json, framework)
    base_branch = detect_git_base_branch(repo_dir)
    archetype = detect_deployment_archetype(framework)

    subprojects_detail = {}
    if "Multi-Repo Workspace" in framework:
        try:
            for entry in sorted(os.listdir(repo_dir)):
                if entry.startswith(".") or entry in ["tasks", "node_modules", "vendor", "evidence"]:
                    continue
                sub_path = os.path.join(repo_dir, entry)
                if os.path.isdir(sub_path):
                    s_pkg = None
                    s_pkg_p = os.path.join(sub_path, "package.json")
                    if os.path.exists(s_pkg_p):
                        try:
                            with open(s_pkg_p, "r", encoding="utf-8") as sf:
                                s_pkg = json.load(sf)
                        except Exception:
                            pass
                    s_comp = None
                    s_comp_p = os.path.join(sub_path, "composer.json")
                    if os.path.exists(s_comp_p):
                        try:
                            with open(s_comp_p, "r", encoding="utf-8") as sf:
                                s_comp = json.load(sf)
                        except Exception:
                            pass
                    s_fw = detect_framework(sub_path, s_pkg, s_comp)
                    s_pm = detect_package_manager(sub_path, s_pkg, s_comp)
                    s_cmds = resolve_tier1_commands(sub_path, s_pm, s_pkg, s_comp, s_fw)
                    if any(s_cmds.values()) or s_fw != "Generic Web / Scripting":
                        subprojects_detail[entry] = {
                            "framework": s_fw,
                            "package_manager": s_pm,
                            "tier1_commands": s_cmds
                        }
        except Exception:
            pass

    profile = {
        "repo_dir": repo_dir,
        "framework": framework,
        "package_manager": pkg_mgr,
        "base_branch": base_branch,
        "deployment_archetype": archetype,
        "tier1_commands": tier1_cmds
    }
    if subprojects_detail:
        profile["subprojects"] = subprojects_detail

    if args.json:
        print(json.dumps(profile, indent=2))
        return

    print("=== PROJECT ENVIRONMENT & TOOLCHAIN PROFILE ===")
    print(f"Directory   : {repo_dir}")
    print(f"Framework   : {framework}")
    print(f"Pkg Manager : {pkg_mgr}")
    print(f"Base Branch : {base_branch}")
    print(f"Deploy Mode : {archetype}\n")

    if subprojects_detail:
        print("Discovered Subprojects in Workspace:")
        for s_name, s_info in subprojects_detail.items():
            print(f"  • {s_name} [{s_info['framework']}] (PM: {s_info['package_manager']}):")
            for k, v in s_info["tier1_commands"].items():
                if v:
                    print(f"      - {k.capitalize():10}: {v}")
        print()

    print("Recommended Tier 1 Health Commands (Root):")
    for k, v in tier1_cmds.items():
        cmd_str = v if v else "[N/A - Not configured]"
        print(f"  - {k.capitalize():10}: {cmd_str}")


if __name__ == "__main__":
    main()
