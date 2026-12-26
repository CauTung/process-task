#!/usr/bin/env bash
# ==============================================================================
# git_preflight.sh - Git Working Tree & Branch Pre-flight Guard
# Part of process-task skill (Antigravity Customization)
# Usage: ./scripts/git/git_preflight.sh [--repo REPO_DIR] <EXPECTED_BRANCH> [BASE_BRANCH]
# ==============================================================================

set -euo pipefail

REPO_DIR=""
POSITIONAL=()
while [ $# -gt 0 ]; do
    case "$1" in
        --repo) REPO_DIR="${2:-}"; shift 2 ;;
        -h|--help)
            echo "Usage: $0 [--repo REPO_DIR] <EXPECTED_BRANCH> [BASE_BRANCH]"
            echo "Example: $0 --repo /path/to/repo TASK-1024 main"
            exit 0
            ;;
        *) POSITIONAL+=("$1"); shift ;;
    esac
done

if [ "${#POSITIONAL[@]}" -lt 1 ]; then
    echo "Usage: $0 [--repo REPO_DIR] <EXPECTED_BRANCH> [BASE_BRANCH]"
    echo "Example: $0 TASK-1024 main"
    exit 1
fi

if [ -n "$REPO_DIR" ]; then
    cd "$REPO_DIR"
fi

EXPECTED_BRANCH="${POSITIONAL[0]}"
BASE_BRANCH="${POSITIONAL[1]:-main}"

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "Error: Current directory is not a git repository." >&2
    exit 1
fi

CURRENT_BRANCH=$(git branch --show-current || echo "")
echo "Current branch: $CURRENT_BRANCH"
echo "Expected branch: $EXPECTED_BRANCH"

# Check working tree cleanliness outside tasks/ and .browser/
CHANGED_FILES=$(git status --porcelain | grep -vE " (tasks/|\.browser/)" || true)
if [ -n "$CHANGED_FILES" ]; then
    echo "WARNING: Uncommitted changes detected outside tasks/:" >&2
    echo "$CHANGED_FILES" >&2
    if [ "$CURRENT_BRANCH" != "$EXPECTED_BRANCH" ]; then
        echo "ERROR: Working tree is dirty and not on expected branch ($EXPECTED_BRANCH). Aborting to prevent cross-task contamination." >&2
        echo "TIP (Parallel Tabs): Isolate this task in its own git worktree instead of sharing this working tree:" >&2
        echo "  git worktree add \"../wt-${EXPECTED_BRANCH}\" -b \"${EXPECTED_BRANCH}\" \"origin/${BASE_BRANCH}\"" >&2
        exit 2
    else
        echo "TIP: If another parallel tab is editing this repo, isolate with: git worktree add \"../wt-${EXPECTED_BRANCH}\" -b \"${EXPECTED_BRANCH}\" \"origin/${BASE_BRANCH}\"" >&2
    fi
fi

if [ "$CURRENT_BRANCH" = "$EXPECTED_BRANCH" ]; then
    echo "OK: Already on expected branch '$EXPECTED_BRANCH'."
    exit 0
fi

echo "STATUS: Branch switch needed: current='$CURRENT_BRANCH', target='$EXPECTED_BRANCH'"
