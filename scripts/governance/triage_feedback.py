#!/usr/bin/env python3
# ==============================================================================
# triage_feedback.py - Automated Feedback Ledger Triage, Ack & Delta Plan CLI
# Part of process-task skill (Antigravity Customization)
# Usage:
#   ./scripts/governance/triage_feedback.py <TASK_DIR_OR_JSON_FILE> [OUTPUT_DELTA_MD]
#   ./scripts/governance/triage_feedback.py <TASK_DIR> --resolve <ID1,ID2|all> --bucket "Defect in Scope" [--round 2]
# ==============================================================================

import argparse
import json
import os
import re
import sys
import tempfile

try:
    import jsonschema
    HAS_JSONSCHEMA = True
except ImportError:
    HAS_JSONSCHEMA = False

CANONICAL_BUCKETS = [
    "Defect in Scope",
    "Scope Change",
    "Precondition Mismatch",
    "Question",
    "Duplicate",
]

BUCKET_ALIASES = {
    "defect": "Defect in Scope",
    "defect_in_scope": "Defect in Scope",
    "defect in scope": "Defect in Scope",
    "bug": "Defect in Scope",
    "code fix": "Defect in Scope",
    "scope": "Scope Change",
    "scope_change": "Scope Change",
    "scope change": "Scope Change",
    "precondition": "Precondition Mismatch",
    "precondition_mismatch": "Precondition Mismatch",
    "precondition mismatch": "Precondition Mismatch",
    "environment_data_precondition": "Precondition Mismatch",
    "question": "Question",
    "question_or_clarification": "Question",
    "clarification": "Question",
    "info_only": "Question",
    "duplicate": "Duplicate",
}


def normalize_bucket(raw_bucket):
    if not raw_bucket:
        return None
    key = str(raw_bucket).strip().lower()
    if key in BUCKET_ALIASES:
        return BUCKET_ALIASES[key]
    for b in CANONICAL_BUCKETS:
        if b.lower() == key:
            return b
    raise ValueError(
        f"Invalid bucket {raw_bucket!r}. Expected one of: {', '.join(CANONICAL_BUCKETS)} "
        "(or shorthand: defect, scope, precondition, question, duplicate)."
    )


def resolve_ledger_path(target):
    clean = target.rstrip("/\\")
    if os.path.isfile(clean) and clean.endswith(".json"):
        return clean, os.path.dirname(clean)
    candidate = os.path.join(clean, "evidence", "sync", "feedback_ledger.json")
    if os.path.exists(candidate):
        return candidate, clean
    return None, clean


def atomic_write_json(path, data):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".fb_ledger_", suffix=".json", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def build_delta_markdown(pending_comments, pending_desc_changes):
    lines = [
        "## 7. Delta Plan — Feedback Round [X]",
        "- **Pending Items Addressed**:",
    ]
    shown = (pending_comments[-5:] + pending_desc_changes[-2:])[:6]
    for item in shown:
        author = item.get("author") or item.get("type", "Tracker")
        item_id = item.get("id", "N/A")
        bucket = item.get("triage_bucket") or item.get("classification")
        b_str = bucket if bucket else "[Classify: Defect in Scope | Scope Change | Precondition Mismatch | Question | Duplicate]"
        lines.append(f"  - `{item_id}` ({author}): {b_str}")
    lines.extend([
        "- **Root Cause & Scope Analysis**:",
        "  - <Explain single verified root cause or precondition cause>",
        "- **Targeted Files to Modify**:",
        "  - `path/to/file.ext`",
        "- **4-Quadrant Matrix Sweep (Anti-Whack-A-Mole)**:",
        "  - Viewports: Mobile (360px–430px), Tablet (768px), Desktop (1440px)",
        "  - Permutations: Single-item vs Multi-item vs Empty",
        "  - Content Bounds: Short vs Multiline labels",
        "  - Dynamic: Interactions & zero layout shift",
        "- **Delta ET**: Dev: X.Xh | Dev Self-Test: X.Xh | Total: X.Xh",
    ])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Triage, classify, and resolve feedback_ledger.json items.")
    parser.add_argument("target", help="Task directory (e.g. tasks/PROJ-123) or path to feedback_ledger.json")
    parser.add_argument("output_md", nargs="?", help="Optional path to write generated Delta Plan markdown")
    parser.add_argument("--resolve", help="Comma-separated item IDs to resolve, or 'all' for all pending items")
    parser.add_argument("--bucket", help="Canonical triage bucket (Defect in Scope | Scope Change | Precondition Mismatch | Question | Duplicate)")
    parser.add_argument("--round", dest="round_num", default=None, help="Feedback round label/number (e.g. 2)")
    parser.add_argument("--criteria", default=None, help="Comma-separated linked criteria IDs (e.g. AC 1,QA 2)")
    parser.add_argument("--evidence", default=None, help="Comma-separated linked evidence paths")
    parser.add_argument("--json", action="store_true", help="Output JSON summary")

    args = parser.parse_args()
    ledger_path, task_dir = resolve_ledger_path(args.target)

    if not ledger_path or not os.path.exists(ledger_path):
        ticket_files = (
            [f for f in os.listdir(task_dir) if f.startswith("00_") and f.endswith(".md")]
            if os.path.isdir(task_dir)
            else []
        )
        if args.json:
            print(json.dumps({"status": "no_ledger", "task_dir": task_dir, "tickets": ticket_files}))
            return 0 if ticket_files else 1
        print(f"Notice: feedback_ledger.json not found in {task_dir}. Checking raw ticket data...", file=sys.stderr)
        if not ticket_files:
            print(f"Error: No ticket files or feedback ledger found in {task_dir}", file=sys.stderr)
            return 1
        print(f"Ticket file found: {ticket_files[0]}")
        return 0

    with open(ledger_path, "r", encoding="utf-8") as f:
        ledger = json.load(f)

    items = ledger.get("items", []) if isinstance(ledger, dict) else ledger

    # Optional mutation: classify and mark items resolved/duplicate/clarified
    updated_ids = []
    if args.resolve:
        try:
            canon_bucket = normalize_bucket(args.bucket) if args.bucket else "Defect in Scope"
        except ValueError as err:
            print(f"Error: {err}", file=sys.stderr)
            return 1
        target_status = (
            "duplicate" if canon_bucket == "Duplicate"
            else ("clarified" if canon_bucket == "Question" else "addressed")
        )
        raw_targets = [t.strip() for t in args.resolve.split(",") if t.strip()]
        resolve_all = len(raw_targets) == 1 and raw_targets[0].lower() == "all"
        target_set = set(raw_targets)
        crit_list = [c.strip() for c in (args.criteria or "").split(",") if c.strip()]
        ev_list = [e.strip() for e in (args.evidence or "").split(",") if e.strip()]

        for it in items:
            if not isinstance(it, dict):
                continue
            item_id = str(it.get("id", ""))
            should_hit = (it.get("status") == "pending") if resolve_all else (item_id in target_set)
            if not should_hit:
                continue
            it["status"] = target_status
            it["triage_bucket"] = canon_bucket
            if args.round_num is not None:
                it["addressed_in_round"] = str(args.round_num)
            elif not it.get("addressed_in_round"):
                it["addressed_in_round"] = "1"
            if crit_list:
                existing_c = list(it.get("linked_criteria") or [])
                it["linked_criteria"] = list(dict.fromkeys(existing_c + crit_list))
            if ev_list:
                existing_e = list(it.get("linked_evidence") or [])
                it["linked_evidence"] = list(dict.fromkeys(existing_e + ev_list))
            updated_ids.append(item_id)

        if isinstance(ledger, dict):
            ledger["items"] = items
        atomic_write_json(ledger_path, ledger)

    # Validate against unified schema when jsonschema is installed
    script_dir = os.path.dirname(os.path.abspath(__file__))
    schema_path = os.path.join(script_dir, "../../schemas/feedback_ledger.schema.json")
    if HAS_JSONSCHEMA and os.path.exists(schema_path) and isinstance(ledger, dict):
        try:
            with open(schema_path, "r", encoding="utf-8") as sf:
                schema = json.load(sf)
            if items and ("classification" in items[0] or "triage_bucket" in items[0]):
                jsonschema.validate(instance=ledger, schema=schema)
        except Exception as e:
            print(f"[Schema Warning] Ledger schema validation notice: {e}", file=sys.stderr)

    pending_items = [i for i in items if isinstance(i, dict) and i.get("status") == "pending"]
    pending_comments = [i for i in pending_items if i.get("type") == "comment"]
    pending_attachments = [i for i in pending_items if i.get("type") in ("attachment_added", "attachment")]
    pending_desc_changes = [i for i in pending_items if i.get("type") == "description_change"]

    task_key = (ledger.get("task_key") or ledger.get("task_id") or os.path.basename(task_dir) or "TASK") if isinstance(ledger, dict) else "TASK"

    if args.json:
        print(json.dumps({
            "task_key": task_key,
            "ledger_path": ledger_path,
            "total_items": len(items),
            "pending_total": len(pending_items),
            "pending_comments": len(pending_comments),
            "pending_attachments": len(pending_attachments),
            "pending_description_changes": len(pending_desc_changes),
            "updated_ids": updated_ids,
        }, indent=2))
        return 0

    print(f"=== FEEDBACK LEDGER REPORT: {task_key} ===")
    print(
        f"Total Items: {len(items)} | Pending Comments: {len(pending_comments)} | "
        f"Pending Attachments: {len(pending_attachments)} | Pending Desc Changes: {len(pending_desc_changes)}"
    )
    if updated_ids:
        print(f"[Updated] Resolved {len(updated_ids)} item(s) ({', '.join(updated_ids[:6])}) -> bucket='{normalize_bucket(args.bucket) if args.bucket else 'Defect in Scope'}'")
    print()

    if not pending_items and not (items and isinstance(items[0], dict) and "classification" in items[0]):
        print("Status: Clean. No pending feedback items in ledger.")
        return 0

    if items and isinstance(items[0], dict) and "classification" in items[0] and not pending_items:
        print("### Classified Feedback Items:")
        for idx, item in enumerate(items, 1):
            print(f"{idx}. [{item.get('id', 'FB')}] [{item.get('classification')}] ({item.get('severity')}): {item.get('title')}")
            print(f"   Root Cause: {item.get('root_cause')}")
            print(f"   Plan: {item.get('verification_plan')}")
        return 0

    if pending_comments:
        print("### Recent Pending Comments:")
        for idx, item in enumerate(pending_comments[-8:], 1):
            author = item.get("author", "Unknown")
            item_id = item.get("id", "N/A")
            created = str(item.get("created", ""))[:10]
            preview = item.get("body_preview") or item.get("body") or ""
            clean_preview = re.sub(r"<[^>]+>", " ", preview).strip()[:140]
            print(f"{idx}. [{item_id}] {author} ({created}): {clean_preview}...")

    if pending_desc_changes:
        print("\n### Pending Ticket Description Changes:")
        for idx, item in enumerate(pending_desc_changes[-3:], 1):
            item_id = item.get("id", "N/A")
            updated = str(item.get("updated") or item.get("created") or "")[:10]
            print(f"{idx}. [{item_id}] ({updated}): Ticket description updated on tracker — diff against 01_requirement.md.")

    delta_md = build_delta_markdown(pending_comments, pending_desc_changes)
    if args.output_md:
        with open(args.output_md, "w", encoding="utf-8") as out_f:
            out_f.write(delta_md + "\n")
        print(f"\n[Saved] Delta Plan template written to {args.output_md}")
    else:
        print("\n=== GENERATED DELTA PLAN TEMPLATE FOR 02 ===")
        print("```markdown")
        print(delta_md)
        print("```")
    return 0


if __name__ == "__main__":
    sys.exit(main())
