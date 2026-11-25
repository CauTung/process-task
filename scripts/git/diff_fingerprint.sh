#!/usr/bin/env bash
# ==============================================================================
# diff_fingerprint.sh - Deterministic Git Revision & Working Diff Fingerprint
# Part of process-task skill (Antigravity Customization)
# Usage: ./scripts/git/diff_fingerprint.sh [REPO_DIR]
# Example: ./scripts/git/diff_fingerprint.sh .
# ==============================================================================

set -euo pipefail

REPO_DIR="${1:-.}"
cd "$REPO_DIR"

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "Error: Not a git repository." >&2
    exit 1
fi

HEAD_COMMIT=$(git rev-parse --short HEAD)
# Hash working diff + branch commits vs base branch + status of untracked files
BASE_BRANCH=$(git symbolic-ref refs/remotes/origin/HEAD 2>/dev/null | sed 's@^refs/remotes/origin/@@' || echo "main")
BRANCH_DIFF=$(git diff "origin/$BASE_BRANCH...HEAD" 2>/dev/null || git diff HEAD~1 2>/dev/null || true)
DIFF_HASH=$( (git diff HEAD; git status --porcelain; echo "$BRANCH_DIFF") | sha256sum | awk '{print substr($1, 1, 12)}')

echo "${HEAD_COMMIT}+diff:${DIFF_HASH}"
