#!/usr/bin/env bash
# ==============================================================================
# verify_tier1.sh - Automated Tier 1 Local Quality Gate Runner
# Part of process-task skill (Antigravity Customization)
# Usage: ./scripts/runners/verify_tier1.sh [PROJECT_DIR]
# Example: ./scripts/runners/verify_tier1.sh /path/to/project-repo
# ==============================================================================

set -euo pipefail

TARGET_DIR="."
DOCKER_SVC=""
BASE_REF=""
while [ $# -gt 0 ]; do
    case "$1" in
        --docker-service) DOCKER_SVC="${2:-}"; shift 2 ;;
        --base) BASE_REF="${2:-}"; shift 2 ;;
        *) [ "$TARGET_DIR" = "." ] && TARGET_DIR="$1"; shift ;;
    esac
done
cd "$TARGET_DIR"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
TEMPLATE_LINTER="$SKILL_ROOT/scripts/syntax/lint_template_syntax.py"
DIFF_QUALITY="$SKILL_ROOT/scripts/security/audit_diff_quality.py"
DOCKER_HEALTH="$SKILL_ROOT/scripts/governance/audit_docker_health.py"
PYTHON_BIN="${PYTHON_BIN:-$(command -v python3 2>/dev/null || command -v python 2>/dev/null || echo python3)}"

run_in_env() {
    if [ -n "$DOCKER_SVC" ]; then
        docker compose exec -T "$DOCKER_SVC" sh -lc "$1"
    else
        bash -lc "$1"
    fi
}

run_logged_in_env() {
    local label="$1"
    local cmd="$2"
    local tmp_log
    tmp_log="$(mktemp)"
    if run_in_env "$cmd" >"$tmp_log" 2>&1; then
        rm -f "$tmp_log"
        return 0
    else
        local rc=$?
        echo "FAILED"
        echo "  --- $label failure output (last 35 lines) ---"
        tail -n 35 "$tmp_log" | sed 's/^/  | /'
        rm -f "$tmp_log"
        return $rc
    fi
}

echo "=== TIER 1 LOCAL HEALTH AUDIT ==="
echo "Target: $(pwd)$( [ -n "$DOCKER_SVC" ] && echo " (Docker Service: $DOCKER_SVC)" )"

PKG_MANAGER="npm"
if [ -f "pnpm-lock.yaml" ]; then
    PKG_MANAGER="pnpm"
elif [ -f "yarn.lock" ]; then
    PKG_MANAGER="yarn"
fi

BUILD_STATUS="SKIPPED"
LINT_STATUS="SKIPPED"
TEST_STATUS="SKIPPED"
TYPECHECK_STATUS="SKIPPED"
TEMPLATE_STATUS="SKIPPED"

BUILD_TIME="0s"
LINT_TIME="0s"
TEST_TIME="0s"
TYPECHECK_TIME="0s"
TEMPLATE_TIME="0s"

BUILD_CMD="build"
LINT_CMD="lint"
TEST_CMD="test"

ALL_PASS=true

# Resolve base ref once upfront so both template syntax lint and diff quality audit share the same base
if [ -e ".git" ] && [ -z "$BASE_REF" ]; then
    SYM_REF=$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null || true)
    if [ -n "$SYM_REF" ]; then
        BASE_REF="$SYM_REF"
    else
        for cand in origin/staging origin/development origin/main origin/master origin/dev origin/production main master; do
            if git rev-parse --verify --quiet "$cand^{commit}" >/dev/null 2>&1; then
                BASE_REF="$cand"
                break
            fi
        done
    fi
fi

# 1. Template Syntax Audit (Shopify Liquid & BigCommerce Handlebars)
if [ -f "$TEMPLATE_LINTER" ]; then
    T_START=$(date +%s)
    echo -n "Running Template Syntax Audit (Liquid / Stencil)... "
    TL_ARGS=(--git-diff --repo "$TARGET_DIR")
    if [ -n "$BASE_REF" ]; then
        TL_ARGS+=(--base-branch "${BASE_REF#origin/}")
    fi
    if "$PYTHON_BIN" "$TEMPLATE_LINTER" "${TL_ARGS[@]}" >/dev/null 2>&1; then
        TEMPLATE_STATUS="PASS"
        echo "PASS"
    else
        TEMPLATE_STATUS="FAILED"
        ALL_PASS=false
        echo "FAILED"
        "$PYTHON_BIN" "$TEMPLATE_LINTER" "${TL_ARGS[@]}" || true
    fi
    TEMPLATE_TIME="$(( $(date +%s) - T_START ))s"
fi

# 2. Node.js project
if [ -f "package.json" ]; then
    echo "Detected Node.js project ($PKG_MANAGER)"
    if [ -z "$DOCKER_SVC" ] && [ ! -d "node_modules" ]; then
        echo "[SKIP] node_modules/ not installed locally — skipping npm/npx scripts (never run bare npx without --no-install)."
    else
    # Check scripts in package.json (inside --docker-service when specified)
    HAS_LINT=$(run_in_env "node -e \"const p = require('./package.json'); console.log(Boolean(p.scripts && (p.scripts['lint'] || p.scripts['lint:js'] || p.scripts['lint:es'])))\"" 2>/dev/null | tail -n 1 || echo "false")
    HAS_BUILD=$(run_in_env "node -e \"const p = require('./package.json'); console.log(Boolean(p.scripts && (p.scripts['build'] || p.scripts['build:production'] || p.scripts['build:prod'] || p.scripts['build:dev'] || p.scripts['compile'])))\"" 2>/dev/null | tail -n 1 || echo "false")
    HAS_TEST=$(run_in_env "node -e \"const p = require('./package.json'); console.log(Boolean(p.scripts && (p.scripts['test'] && p.scripts['test'] !== 'echo \\\"Error: no test specified\\\" && exit 1')))\"" 2>/dev/null | tail -n 1 || echo "false")
    HAS_TYPECHECK=$(run_in_env "node -e \"const p = require('./package.json'); console.log(Boolean(p.scripts && (p.scripts['type-check'] || p.scripts['typecheck'] || p.scripts['tsc'])))\"" 2>/dev/null | tail -n 1 || echo "false")

    # Run Type-Check
    if [ "$HAS_TYPECHECK" = "true" ]; then
        echo -n "Running Type-Check... "
        T_START=$(date +%s)
        TC_SCRIPT=$(run_in_env "node -e \"const s = (require('./package.json').scripts || {}); console.log(s['type-check'] ? 'type-check' : (s['typecheck'] ? 'typecheck' : 'tsc'))\"" 2>/dev/null | tail -n 1 || echo "typecheck")
        if run_logged_in_env "Type-Check ($PKG_MANAGER run $TC_SCRIPT)" "$PKG_MANAGER run $TC_SCRIPT"; then
            TYPECHECK_STATUS="PASS"
            echo "PASS"
        else
            TYPECHECK_STATUS="FAILED"
            ALL_PASS=false
        fi
        TYPECHECK_TIME="$(( $(date +%s) - T_START ))s"
    fi

    # Run Lint
    if [ "$HAS_LINT" = "true" ]; then
        echo -n "Running Linter... "
        T_START=$(date +%s)
        LINT_SCRIPT=$(run_in_env "node -e \"const s = (require('./package.json').scripts || {}); console.log(s['lint'] ? 'lint' : (s['lint:js'] ? 'lint:js' : 'lint:es'))\"" 2>/dev/null | tail -n 1 || echo "lint")
        if run_logged_in_env "Linter ($PKG_MANAGER run $LINT_SCRIPT)" "$PKG_MANAGER run $LINT_SCRIPT"; then
            LINT_STATUS="PASS"
            echo "PASS"
        else
            LINT_STATUS="FAILED"
            ALL_PASS=false
        fi
        LINT_TIME="$(( $(date +%s) - T_START ))s"
        LINT_CMD="$PKG_MANAGER run $LINT_SCRIPT"
    fi

    # Run Build
    if [ "$HAS_BUILD" = "true" ]; then
        echo -n "Running Build... "
        T_START=$(date +%s)
        BUILD_SCRIPT=$(run_in_env "node -e \"const s = (require('./package.json').scripts || {}); console.log(s['build'] ? 'build' : (s['build:production'] ? 'build:production' : (s['build:prod'] ? 'build:prod' : (s['build:dev'] ? 'build:dev' : 'compile'))))\"" 2>/dev/null | tail -n 1 || echo "build")
        if run_logged_in_env "Build ($PKG_MANAGER run $BUILD_SCRIPT)" "$PKG_MANAGER run $BUILD_SCRIPT"; then
            BUILD_STATUS="PASS"
            echo "PASS"
        else
            BUILD_STATUS="FAILED"
            ALL_PASS=false
        fi
        BUILD_TIME="$(( $(date +%s) - T_START ))s"
        BUILD_CMD="$PKG_MANAGER run $BUILD_SCRIPT"
    fi

    # Run Test
    if [ "$HAS_TEST" = "true" ]; then
        echo -n "Running Scoped Tests... "
        T_START=$(date +%s)
        TEST_CMD="$PKG_MANAGER run test"
        if run_logged_in_env "Tests ($PKG_MANAGER run test)" "$PKG_MANAGER run test"; then
            TEST_STATUS="PASS"
            echo "PASS"
        else
            TEST_STATUS="FAILED"
            ALL_PASS=false
        fi
        TEST_TIME="$(( $(date +%s) - T_START ))s"
    fi
    fi
fi

# 3. PHP project (host or inside --docker-service)
if [ -f "composer.json" ]; then
    echo "Detected PHP / Composer project"
    CHANGED_PHP=$(git diff --name-only HEAD 2>/dev/null | grep -E '\.php$' || true)
    if [ -n "$CHANGED_PHP" ]; then
        echo -n "Running PHP Syntax Check (php -l on diff)... "
        T_START=$(date +%s)
        PHP_OK=true
        for pf in $CHANGED_PHP; do
            [ -f "$pf" ] || continue
            if ! run_in_env "php -l '$pf'" >/dev/null 2>&1; then
                PHP_OK=false
            fi
        done
        if [ "$PHP_OK" = true ]; then
            LINT_STATUS="PASS"; LINT_CMD="php -l"; echo "PASS"
        else
            LINT_STATUS="FAILED"; LINT_CMD="php -l"; ALL_PASS=false; echo "FAILED"
        fi
        LINT_TIME="$(( $(date +%s) - T_START ))s"
    fi
    if [ -f "vendor/bin/phpcs" ]; then
        echo -n "Running PHPCS... "
        if run_in_env "vendor/bin/phpcs" >/dev/null 2>&1; then
            LINT_STATUS="PASS"; echo "PASS"
        else
            LINT_STATUS="FAILED"; ALL_PASS=false; echo "FAILED"
        fi
    fi
fi

# 4. Python project (supports full-stack repos that also have package.json)
if [ -f "requirements.txt" ] || [ -f "pyproject.toml" ]; then
    echo "Detected Python project"
    if [ -d "tests" ] && [ "$TEST_STATUS" = "SKIPPED" ]; then
        echo -n "Running Python Tests... "
        T_START=$(date +%s)
        TEST_CMD="pytest / unittest"
        if run_in_env "command -v pytest >/dev/null 2>&1 && pytest tests/ -q" >/dev/null 2>&1; then
            TEST_STATUS="PASS"; echo "PASS"
        elif run_in_env "(command -v python3 >/dev/null 2>&1 && python3 -m unittest discover tests/ || python -m unittest discover tests/)" >/dev/null 2>&1; then
            TEST_STATUS="PASS"; echo "PASS"
        else
            TEST_STATUS="FAILED"; ALL_PASS=false; echo "FAILED"
        fi
        TEST_TIME="$(( $(date +%s) - T_START ))s"
    fi
    if [ "$LINT_STATUS" = "SKIPPED" ]; then
        echo -n "Running Python Syntax Compilation... "
        T_START=$(date +%s)
        LINT_CMD="python -m py_compile"
        if run_in_env "(command -v python3 >/dev/null 2>&1 && PY=python3 || PY=python; \$PY -c \"import os, py_compile; [py_compile.compile(os.path.join(r, f), doraise=True) for r, _, fs in os.walk('.') if not any(p in r for p in ['venv', '.venv', '__pycache__', '.git', 'node_modules']) for f in fs if f.endswith('.py')]\")" >/dev/null 2>&1; then
            LINT_STATUS="PASS"; echo "PASS"
        else
            LINT_STATUS="FAILED"; ALL_PASS=false; echo "FAILED"
        fi
        LINT_TIME="$(( $(date +%s) - T_START ))s"
    fi
fi

# 5. Go / Rust / Dart-Flutter / Java-Kotlin (Stack-Agnostic)
if [ -f "go.mod" ]; then
    echo "Detected Go project"
    T_START=$(date +%s)
    echo -n "Running go vet... "
    if run_in_env "go vet ./..." >/dev/null 2>&1; then
        LINT_STATUS="PASS"; LINT_CMD="go vet ./..."; echo "PASS"
    else
        LINT_STATUS="FAILED"; LINT_CMD="go vet ./..."; ALL_PASS=false; echo "FAILED"
    fi
    LINT_TIME="$(( $(date +%s) - T_START ))s"
    if [ "$TEST_STATUS" = "SKIPPED" ]; then
        T_START=$(date +%s)
        echo -n "Running go test... "
        if run_in_env "go test ./..." >/dev/null 2>&1; then
            TEST_STATUS="PASS"; TEST_CMD="go test ./..."; echo "PASS"
        else
            TEST_STATUS="FAILED"; TEST_CMD="go test ./..."; ALL_PASS=false; echo "FAILED"
        fi
        TEST_TIME="$(( $(date +%s) - T_START ))s"
    fi
fi

if [ -f "Cargo.toml" ]; then
    echo "Detected Rust project"
    T_START=$(date +%s)
    echo -n "Running cargo check... "
    if run_in_env "cargo check --quiet" >/dev/null 2>&1; then
        BUILD_STATUS="PASS"; BUILD_CMD="cargo check"; echo "PASS"
    else
        BUILD_STATUS="FAILED"; BUILD_CMD="cargo check"; ALL_PASS=false; echo "FAILED"
    fi
    BUILD_TIME="$(( $(date +%s) - T_START ))s"
fi

if [ -f "pubspec.yaml" ]; then
    echo "Detected Dart / Flutter project"
    T_START=$(date +%s)
    echo -n "Running dart analyze... "
    if run_in_env "dart analyze" >/dev/null 2>&1; then
        LINT_STATUS="PASS"; LINT_CMD="dart analyze"; echo "PASS"
    else
        LINT_STATUS="FAILED"; LINT_CMD="dart analyze"; ALL_PASS=false; echo "FAILED"
    fi
    LINT_TIME="$(( $(date +%s) - T_START ))s"
fi

# 6. Senior Diff Risk Scanner (SQL/Shell injection, N+1, missing timeouts, swallowed errors, anti-hardcoding)
DIFF_STATUS="SKIPPED"
if [ -f "$DIFF_QUALITY" ]; then
    DQ_ARGS=("$TARGET_DIR")
    if [ -e ".git" ] && [ -n "$BASE_REF" ] && git rev-parse --verify --quiet "$BASE_REF^{commit}" >/dev/null 2>&1; then
        DQ_ARGS+=(--base "$BASE_REF" --include-worktree)
    fi
    DQ_LOG="$(mktemp)"
    if "$PYTHON_BIN" "$DIFF_QUALITY" "${DQ_ARGS[@]}" >"$DQ_LOG" 2>&1; then
        cat "$DQ_LOG"
        if grep -q "PASS_WITH_WARNINGS" "$DQ_LOG"; then
            DIFF_STATUS="PASS_WITH_WARNINGS (review WARNs above)"
        else
            DIFF_STATUS="PASS"
        fi
    else
        cat "$DQ_LOG"
        DIFF_STATUS="FAILED"
        ALL_PASS=false
    fi
    rm -f "$DQ_LOG"
fi

# 7. Read-only Docker Stack Health (when compose file exists)
DOCKER_STATUS="SKIPPED"
if [ -f "$DOCKER_HEALTH" ] && ([ -f "docker-compose.yml" ] || [ -f "docker-compose.yaml" ] || [ -f "compose.yml" ] || [ -f "compose.yaml" ]); then
    if "$PYTHON_BIN" "$DOCKER_HEALTH" "$TARGET_DIR"; then
        DOCKER_STATUS="PASS"
    else
        DOCKER_STATUS="FAILED"
        ALL_PASS=false
    fi
fi

echo ""
echo "=== SECTION 2 READY-TO-PASTE RECEIPT ==="
echo "- [$([ "$ALL_PASS" = true ] && echo "x" || echo " ")] Tier 1: Done Local Quality Gates: $([ "$ALL_PASS" = true ] && echo "PASS" || echo "FAILED")"
if [ "$TEMPLATE_STATUS" != "SKIPPED" ]; then
    echo "  - Template Syntax (Liquid / Stencil): $TEMPLATE_STATUS (in $TEMPLATE_TIME)"
fi
if [ "$BUILD_STATUS" != "SKIPPED" ]; then
    echo "  - Compilation / Build: $BUILD_STATUS ($BUILD_CMD in $BUILD_TIME)"
fi
if [ "$TYPECHECK_STATUS" != "SKIPPED" ]; then
    echo "  - Type-Check: $TYPECHECK_STATUS (in $TYPECHECK_TIME)"
fi
if [ "$LINT_STATUS" != "SKIPPED" ]; then
    echo "  - Linter: $LINT_STATUS ($LINT_CMD in $LINT_TIME)"
fi
if [ "$TEST_STATUS" != "SKIPPED" ]; then
    echo "  - Scoped Tests: $TEST_STATUS ($TEST_CMD in $TEST_TIME)"
fi
if [ "$DIFF_STATUS" != "SKIPPED" ]; then
    echo "  - Senior Diff Risk Audit: $DIFF_STATUS"
fi
if [ "$DOCKER_STATUS" != "SKIPPED" ]; then
    echo "  - Docker Stack Health: $DOCKER_STATUS"
fi
if [ "$ALL_PASS" != true ]; then
    exit 1
fi
