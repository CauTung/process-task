#!/usr/bin/env python3
# ==============================================================================
# triage_feedback.py - Automated Feedback Ledger Triage & Delta Plan Generator
# Part of process-task skill (Antigravity Customization)
# Usage: ./scripts/governance/triage_feedback.py <TASK_DIR_OR_JSON_FILE>
# Example: ./scripts/governance/triage_feedback.py tasks/PROJ-1234
# ==============================================================================

import json
import os
import re
import sys

# Optional jsonschema validation
try:
    import jsonschema
    HAS_JSONSCHEMA = True
except ImportError:
    HAS_JSONSCHEMA = False

if len(sys.argv) < 2:
    print("Usage: triage_feedback.py <TASK_DIR_OR_JSON_FILE>", file=sys.stderr)
    print("Example: ./scripts/triage_feedback.py tasks/PROJ-1234", file=sys.stderr)
    sys.exit(1)

target = sys.argv[1].rstrip("/")
ledger_path = None

if os.path.isfile(target) and target.endswith(".json"):
    ledger_path = target
    task_dir = os.path.dirname(target)
else:
    task_dir = target
    candidate = os.path.join(task_dir, "evidence/sync/feedback_ledger.json")
    if os.path.exists(candidate):
        ledger_path = candidate

if not ledger_path or not os.path.exists(ledger_path):
    print(f"Notice: feedback_ledger.json not found in {task_dir}. Checking raw ticket data...", file=sys.stderr)
    ticket_files = [f for f in os.listdir(task_dir) if f.startswith("00_") and f.endswith(".md")] if os.path.exists(task_dir) else []
    if not ticket_files:
        print(f"Error: No ticket files or feedback ledger found in {task_dir}", file=sys.stderr)
        sys.exit(1)
    print(f"Ticket file found: {ticket_files[0]}")
    sys.exit(0)

with open(ledger_path, "r", encoding="utf-8") as f:
    ledger = json.load(f)

# Validate schema if schema file exists and jsonschema is available
script_dir = os.path.dirname(os.path.abspath(__file__))
schema_path = os.path.join(script_dir, "../../schemas/feedback_ledger.schema.json")
if HAS_JSONSCHEMA and os.path.exists(schema_path):
    try:
        with open(schema_path, "r", encoding="utf-8") as sf:
            schema = json.load(sf)
        # Validate only if items follow formal schema format
        if "items" in ledger and len(ledger["items"]) > 0 and "classification" in ledger["items"][0]:
            jsonschema.validate(instance=ledger, schema=schema)
            print("[Schema Validation] Feedback ledger conforms to feedback_ledger.schema.json")
    except Exception as e:
        print(f"[Schema Warning] Ledger schema validation notice: {e}", file=sys.stderr)

items = ledger.get("items", [])
pending_items = [i for i in items if i.get("status") == "pending"]
pending_comments = [i for i in pending_items if i.get("type") == "comment"]
pending_attachments = [i for i in pending_items if i.get("type") == "attachment"]

task_key = ledger.get("task_key") or ledger.get("task_id") or "TASK"
print(f"=== FEEDBACK LEDGER REPORT: {task_key} ===")
print(f"Total Items: {len(items)} | Pending Comments: {len(pending_comments)} | Pending Attachments: {len(pending_attachments)}\n")

if not pending_items and not ("classification" in items[0] if items else False):
    print("Status: Clean. No pending feedback items in ledger.")
    sys.exit(0)

# If items already follow classified format
if items and "classification" in items[0]:
    print("### Classified Feedback Items:")
    for idx, item in enumerate(items, 1):
        print(f"{idx}. [{item.get('id', 'FB')}] [{item.get('classification')}] ({item.get('severity')}): {item.get('title')}")
        print(f"   Root Cause: {item.get('root_cause')}")
        print(f"   Plan: {item.get('verification_plan')}")
    sys.exit(0)

print("### Recent Pending Comments:")
for idx, item in enumerate(pending_comments[-8:], 1):
    author = item.get("author", "Unknown")
    item_id = item.get("id", "N/A")
    created = str(item.get("created", ""))[:10]
    preview = item.get("body_preview", "")
    clean_preview = re.sub(r"<[^>]+>", " ", preview).strip()[:140]
    print(f"{idx}. [{item_id}] {author} ({created}): {clean_preview}...")

print("\n=== GENERATED DELTA PLAN TEMPLATE FOR 02 ===")
print("```markdown")
print("## 7. Delta Plan — Feedback Round [X]")
print("- **Pending Items Addressed**:")
for item in pending_comments[-5:]:
    author = item.get("author", "Unknown")
    item_id = item.get("id", "N/A")
    print(f"  - `{item_id}` ({author}): [Classify: Defect in Scope | Scope Change | Precondition Mismatch | Question | Duplicate]")

print("- **Root Cause & Scope Analysis**:")
print("  - <Explain single verified root cause or precondition cause>")
print("- **Targeted Files to Modify**:")
print("  - `path/to/file.ext`")
print("- **4-Quadrant Matrix Sweep (Anti-Whack-A-Mole)**:")
print("  - Viewports: Mobile (360px–430px), Tablet (768px), Desktop (1440px)")
print("  - Permutations: Single-item vs Multi-item vs Empty")
print("  - Content Bounds: Short vs Multiline labels")
print("  - Dynamic: Interactions & zero layout shift")
print("- **Delta ET**: Dev: X.Xh | Dev Self-Test: X.Xh | Total: X.Xh")
print("```")
