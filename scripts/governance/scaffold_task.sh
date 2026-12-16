#!/usr/bin/env bash
# ==============================================================================
# scaffold_task.sh - Process Task Scaffolding Helper
# Part of process-task skill (Antigravity Customization)
# Usage: ./scripts/governance/scaffold_task.sh <TASK_DIR_OR_ID> [--epic] [--et-only] [--with-03]
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
RESOURCES_DIR="$SKILL_ROOT/resources/templates/canonical"

if [ $# -lt 1 ]; then
    echo "Usage: $0 <TASK_ID_OR_PATH> [--epic] [--et-only] [--with-03]"
    echo "Example: $0 TASK-1024"
    echo "Example: $0 tasks/TASK-1024 --epic"
    echo "Example: $0 tasks/TASK-1024 --et-only"
    echo "Example: $0 tasks/TASK-1024 --with-03"
    exit 1
fi

TARGET_INPUT=""
IS_EPIC=false
IS_ET_ONLY=false
WITH_03=false
for arg in "$@"; do
    case "$arg" in
        --epic) IS_EPIC=true ;;
        --et-only) IS_ET_ONLY=true ;;
        --with-03) WITH_03=true ;;
        *) [ -z "$TARGET_INPUT" ] && TARGET_INPUT="$arg" ;;
    esac
done

if [ -z "$TARGET_INPUT" ]; then
    echo "Error: Missing <TASK_ID_OR_PATH>" >&2
    exit 1
fi

# Resolve task path
if [[ "$TARGET_INPUT" == /* ]] || [[ "$TARGET_INPUT" == ./* ]] || [[ "$TARGET_INPUT" == tasks/* ]]; then
    TASK_DIR="$TARGET_INPUT"
else
    TASK_DIR="tasks/$TARGET_INPUT"
fi

echo "Scaffolding task workspace at: $TASK_DIR (Epic: $IS_EPIC)"

# 1. Evidence and Input Directories
mkdir -p "$TASK_DIR/evidence/screenshots"
mkdir -p "$TASK_DIR/evidence/.probes"
mkdir -p "$TASK_DIR/evidence/changelog"
mkdir -p "$TASK_DIR/evidence/sync"
mkdir -p "$TASK_DIR/evidence/user_inputs"
mkdir -p "$TASK_DIR/images"
mkdir -p "$TASK_DIR/attachments"

if [ "$IS_EPIC" = true ]; then
    mkdir -p "$TASK_DIR/subtasks"
fi

# 2. Canonical Task Files
copy_template_if_missing() {
    local src="$1"
    local dst="$2"
    if [ ! -f "$dst" ]; then
        if [ -f "$src" ]; then
            cp "$src" "$dst"
            echo "Created: $dst"
        else
            echo "Warning: Template not found at $src" >&2
        fi
    else
        echo "Preserved (already exists): $dst"
    fi
}

if [ "$IS_EPIC" = true ]; then
    copy_template_if_missing "$RESOURCES_DIR/template_01_epic_requirement.md" "$TASK_DIR/01_requirement.md"
    copy_template_if_missing "$RESOURCES_DIR/template_02_epic_analysis.md" "$TASK_DIR/02_analysis_and_estimation.md"
    if [ "$WITH_03" = true ] && [ "$IS_ET_ONLY" = false ]; then
        copy_template_if_missing "$RESOURCES_DIR/template_03_epic_verification.md" "$TASK_DIR/03_verification_and_handover.md"
    fi
else
    copy_template_if_missing "$RESOURCES_DIR/template_01_requirement.md" "$TASK_DIR/01_requirement.md"
    copy_template_if_missing "$RESOURCES_DIR/template_02_analysis.md" "$TASK_DIR/02_analysis_and_estimation.md"
    if [ "$WITH_03" = true ] && [ "$IS_ET_ONLY" = false ]; then
        copy_template_if_missing "$RESOURCES_DIR/template_03_verification.md" "$TASK_DIR/03_verification_and_handover.md"
    fi
fi

echo "Scaffolding completed successfully."
