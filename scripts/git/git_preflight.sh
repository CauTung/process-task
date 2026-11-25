#!/usr/bin/env bash
# ==============================================================================
# git_preflight.sh - Git Working Tree & Branch Pre-flight Guard
# Part of process-task skill (Antigravity Customization)
# Usage: ./scripts/git/git_preflight.sh <EXPECTED_BRANCH> [BASE_BRANCH]
# ==============================================================================

set -euo pipefail

if [ $# -lt 1 ]; then
    echo "Usage: $0 <EXPECTED_BRANCH> [BASE_BRANCH]"
    echo "Example: $0 TASK-1024 main"
    exit 1
fi

EXPECTED_BRANCH="$1"
BASE_BRANCH="${2:-main}"

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "Error: Current directory is not a git repository." >&2
    exit 1
fi

CURRENT_BRANCH=$(git branch --show-current || echo "")
echo "Current branch: $CURRENT_BRANCH"
echo "Expected branch: $EXPECTED_BRANCH"

# Check working tree cleanliness outside tasks/
CHANGED_FILES=$(git status --porcelain | grep -v " tasks/" || true)
if [ -n "$CHANGED_FILES" ]; then
    echo "WARNING: Uncommitted changes detected outside tasks/:" >&2
    echo "$CHANGED_FILES" >&2
    if [ "$CURRENT_BRANCH" != "$EXPECTED_BRANCH" ]; then
        echo "ERROR: Working tree is dirty and not on expected branch ($EXPECTED_BRANCH). Aborting to prevent contamination." >&2
        exit 2
    fi
fi

if [ "$CURRENT_BRANCH" = "$EXPECTED_BRANCH" ]; then
    echo "OK: Already on expected branch '$EXPECTED_BRANCH'."
    exit 0
fi

echo "STATUS: Branch switch needed: current='$CURRENT_BRANCH', target='$EXPECTED_BRANCH'"
