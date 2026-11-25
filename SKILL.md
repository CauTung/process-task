---
name: process-task
description: "Use this skill whenever receiving a task (Task ID alone, with description, or action sub-commands like '/process-task fix', '/process-task verify', '/process-task handover'). Orchestrates investigation, planning, estimation, and two-gate review across canonical task files (01, 02, 03), automatically assessing severity and invoking systematic-debugging, verification-loop, and verification-before-completion."
---

# Process Task Skill

<HARD-GATE>
CRITICAL RULE: Until the user explicitly approves the plan, execution is STRICTLY RESTRICTED to investigation, analysis, and estimation.
Do NOT write, modify, or refactor any project source code until the analysis is presented and the user explicitly approves ("OK", "Proceed", "Go ahead and code", etc.).
</HARD-GATE>

> **Read, Output & Language Policy**: Read `SKILL.md` ONCE at task inception; NEVER re-read it in subsequent turns (`/process-task fix`, `verify`, `handover`). Lazy-load `references/*.md` only when entering their phase. Interact with the user in their preferred language; write `01`, `02`, `03` and QA handover comments strictly in professional English, **strip instructional `<!-- ... -->` comments**, and **format local file references inside `01`/`02`/`03` as clickable `file://` links** (`[basename](file:///abs/path)`). Lifecycle state machine reference: [`config/task_lifecycle.yaml`](config/task_lifecycle.yaml).

## Quick Script Map (Use `pt.py` Orchestrator First — Never Write Ad-Hoc Replacements)

Prefer the **4 unified commands** in [`scripts/pt.py`](scripts/pt.py) over running individual scripts one by one:
```bash
python3 scripts/pt.py init <TASK_ID> [--epic] [--et-only]          # Resolve ClickUp/Client ID + scaffold + toolchain + feedback
python3 scripts/pt.py check-local <TASK_ID> [--repo DIR]           # Tier 1 + template syntax + blast radius + diff fingerprint
python3 scripts/pt.py check-ui <TASK_ID> <URL> [--mode live|preview] [--selector SEL] [--order "..."] [--dual-context]
python3 scripts/pt.py handover <TASK_ID>                           # audit_task_health + export Option A/B + lint_handover
```
*(All `scripts/visual/*` tools auto-attach to `repo-browser-session` `.browser/bin/chrome.sh` when present — preserving login/preview cookies — or accept `--cdp <URL_OR_PORT>`, falling back to ephemeral headless Chrome.)*

| Phase | Script (under skill root) | Purpose |
| :--- | :--- | :--- |
| **Unified CLI** | [`scripts/pt.py`](scripts/pt.py) `<init\|check-local\|check-ui\|handover>` | Single 1-call orchestrator combining phase scripts below |
| **Init / Context** | [`scripts/governance/detect_toolchain.py`](scripts/governance/detect_toolchain.py) `[REPO_DIR]` | Detect framework, pkg manager, build/lint/test cmds, archetype (<15ms) |
| **Init / Scaffold** | [`scripts/governance/scaffold_task.sh`](scripts/governance/scaffold_task.sh) `<TASK_ID> [--epic] [--et-only]` | Create `evidence/*` dirs and copy canonical `01/02/03` templates |
| **Feedback Triage** | [`scripts/governance/triage_feedback.py`](scripts/governance/triage_feedback.py) `<TASK_DIR>` | Read `evidence/sync/feedback_ledger.json` ([schema](schemas/feedback_ledger.schema.json)) + draft Delta Plan |
| **Pre-Plan DNA** | [`scripts/visual/extract_reference_styles.js`](scripts/visual/extract_reference_styles.js) `<URL> <SELECTOR>` | Extract computed CSS DNA from canonical live UI before styling |
| **Pre-Code Git** | [`scripts/git/git_preflight.sh`](scripts/git/git_preflight.sh) `<expected_branch>` | Verify clean working tree & branch alignment across target repos |
| **Gate 2 / Tier 1** | [`scripts/runners/verify_tier1.sh`](scripts/runners/verify_tier1.sh) `<REPO_DIR>` | Run build/lint/typecheck/tests + [`scripts/syntax/lint_template_syntax.py`](scripts/syntax/lint_template_syntax.py) |
| **Gate 2 Security** | [`scripts/security/audit_blast_radius.py`](scripts/security/audit_blast_radius.py) `<TASK_DIR> <REPO_DIR>` | Check secret leaks ([rules](config/security_rules.json), [rubric](resources/rubrics/blast_radius_security_rubric.yaml)) & file drift ([schema](schemas/blast_radius_receipt.schema.json)) |
| **Tier 2 Remote** | [`scripts/network/probe_remote_receipt.py`](scripts/network/probe_remote_receipt.py) `<URL> --repo <REPO_DIR> --task-dir <TASK_DIR>` | Poll remote preview (max 30s) & confirm fresh assets before screenshots |
| **API / Cache** | [`scripts/network/audit_api_contract.py`](scripts/network/audit_api_contract.py) `--url <URL> --expect-status 200 --check-cache` | Validate status, latency, CDN headers & payload ([schema](schemas/api_receipt.schema.json)) |
| **Visual Clean** | [`scripts/visual/sanitize_browser_session.js`](scripts/visual/sanitize_browser_session.js) `<URL> --mode live\|preview` | Purge ghost preview cookies, assert live theme role, strip popups (shared via [`_cdp_helper.js`](scripts/visual/_cdp_helper.js)) |
| **Visual Viewports** | [`scripts/visual/capture_responsive_viewports.sh`](scripts/visual/capture_responsive_viewports.sh) `<URL> <OUT_DIR>` | Multi-viewport capture using [`presets/responsive_viewports.json`](presets/responsive_viewports.json) |
| **Visual DOM** | [`scripts/visual/audit_ui_page.js`](scripts/visual/audit_ui_page.js) `<URL> 375` | Audit overflow, broken images, aspect ratios, touch targets ([thresholds](config/default_thresholds.json), [schema](schemas/audit_receipt.schema.json)) |
| **Visual Geometry** | [`scripts/visual/assert_runtime_geometry.js`](scripts/visual/assert_runtime_geometry.js) | Assert `--order`, `--nowrap --count N`, `--single-line`, `--dual-context` |
| **Visual Diff** | [`scripts/visual/diff_visual_snapshots.py`](scripts/visual/diff_visual_snapshots.py) `<BASE> <CAND> --side-by-side <OUT>` | Compute visual diff % & tri-panel proof ([schema](schemas/visual_diff_receipt.schema.json)) |
| **Revision Hash** | [`scripts/git/diff_fingerprint.sh`](scripts/git/diff_fingerprint.sh) `<REPO_DIR>` | Generate deterministic base-commit + diff SHA-256 for `03` |
| **Closure Audit** | [`scripts/governance/audit_task_health.py`](scripts/governance/audit_task_health.py) `<TASK_DIR>` | Assert canonical hygiene, aligned status/verdict & evidence paths |
| **Handover Lint** | [`scripts/governance/lint_handover.py`](scripts/governance/lint_handover.py) `<TASK_DIR>` | Enforce zero-emoji, non-technical, link-specific Option B quality |
| **Fleet Audit** | [`scripts/governance/audit_shopify_fleet.py`](scripts/governance/audit_shopify_fleet.py) `[--root DIR]` | Cross-project Shopify toolchain & git base discovery |

---

## 1. Context Discovery & Input Resolution

### Step 0: Project Context, Constraints & Boundaries
- **Project `AGENTS.md`**: Always read `AGENTS.md` (or `CLAUDE.md`, `.gemini.md`) at workspace root first for branch naming, build scripts, deploy rules, and quality gates.
- **Toolchain & Constraints**: Run `detect_toolchain.py` `[REPO_DIR]`. Read `tasks/CONSTRAINTS.md` (< 50 lines) if present; only append genuine recurring traps upon completion.
- **Credentials**: Use configured env vars, authorized CLI connectors, or `/var/www/html/credentials/` conventions. Never hardcode or commit credentials.
- **Skill Boundaries**:
  - `task-sync` owns fetching tickets (`00_*`), worklogs, remote status updates, remote comments, and creating `evidence/sync/feedback_ledger.json`. `process-task` ONLY reads and updates ledger item statuses (`addressed`, `clarified`, `rejected`, `duplicate`) after verified fixes.
  - `project-et` owns Task Sale, Presales BIDs, RFP/SOW, and project-level WBS (>40h proposals). Hand over immediately if triggered.

### Step 1: Resolve Task Input Source (`00` → `01` → `02`)
1. **Locate & Scaffold**: Find `tasks/<TASK_ID>*/` or `tasks/*/subtasks/<TASK_ID>*/` and run `scaffold_task.sh <TASK_ID>` (or `mkdir -p tasks/<TASK_DIR>/evidence/{screenshots,probes,attempts,changelog,sync}`).
   - **ClickUp ID Resolution**: If `<TASK_ID>` is a ClickUp ID (e.g. `z93r0b6e8q`) with no direct folder, grep `tasks/*/00_clickup_ticket.md` or `raw_data*.json` for that ID and adopt the resolved client task folder (`TASK-1024`).
   - **Dual-Tracker Priority**:
     - *Client Task* (`00_jira_ticket.md` or `00_teamwork_ticket.md` exists alongside `00_clickup_ticket.md`): Scope strictly by client task ID (`TASK-1024`, `41889614`); `00_clickup_ticket.md` supplies internal PM/budget notes.
     - *Internal Task* (only `00_clickup_ticket.md`): Scope by ClickUp ID / canonical key.
   - **Task Root & Evidence Hygiene (Iron Law)**: Root may contain ONLY `00_*.md`, `01_requirement.md`, `02_analysis_and_estimation.md`, `03_verification_and_handover.md`, `raw_data*.json`, `evidence/`, `images/`, `attachments/`, and `subtasks/` (EPIC only). **ALL** comment drafts, ET drafts (`et.md`, `comment_et.md`), Lead notes, and changelogs MUST live inside `evidence/changelog/<name>.md` — NEVER at task root or root `evidence/`.
2. **Case A — ONLY `<TASK_ID>` provided**:
   - `00_*.md` exists, `01` missing: Inspect `00_*.md`, `images/`, `attachments/` (run `markitdown` on PDF/DOCX), generate `01_requirement.md`, and **immediately proceed in the same turn** to investigate code and draft `02_analysis_and_estimation.md` before stopping at `<HARD-GATE>`.
   - `01` exists: Cross-check `00_*.md` + new attachments, re-triage profile, and proceed directly to `02`.
   - Neither exists: **STOP** and ask the user for details.
3. **Case B — `<TASK_ID>` + Content provided**: Cross-check `00_*.md` if present, triage risk, and generate both `01` and `02` in the same turn before stopping for approval.
4. **Feedback Delta Mode (`task-sync --update` / `--resync` / QA Re-open)**:
   - Run `triage_feedback.py <TASK_DIR>` (reads all `status: "pending"` items in `evidence/sync/feedback_ledger.json`; fallback: compare `Feedback Watermark` in `03` vs `00_*.md`). Always read full comment text & screenshots in `00_*.md` / `images/`.
   - **5-Bucket Triage**: (1) *Defect in Scope* → retain in `01`, surgical fix in `02`, retest in `03`; (2) *Scope/Behavior Change* → tag `[Proposed]` in `01`, delta ET in `02`, **STOP for approval**; (3) *Precondition/Env Mismatch* → verify remote deploy & flags first; (4) *Question/Clarification* → draft reply, no code fix; (5) *Duplicate/Handled* → cite `03` Sec 3 proof.
   - **Selective Reopen**: Reset `01` to `REOPENED`/`IN PROGRESS` ONLY IF tracker status transitioned (`Reopened`, `Failed QA`) OR ≥1 pending item is a `Defect in Scope` / approved `Scope Change`.
   - **Non-Destructive Update**: Append `## 7. Delta Plan — Feedback Round X` in `02` using [`resources/templates/delta/template_delta_plan.md`](resources/templates/delta/template_delta_plan.md); mark impacted criteria/gates `[ ] RE-CHECK NEEDED` in `03` Sec 2 & 3 (keep untouched passing ACs intact); update ledger statuses after verification passes.
   - **Epic Feedback**: Map to owning `subtasks/<slug>/`, fix sub-task, reset parent `03` Sec 3 row to `RE-CHECK NEEDED`, re-run parent E2E (`references/epic_decomposition.md` §5.2–5.3).
5. **External Specs (Google Workspace)**: If tickets link Google Docs/Sheets (FSD, redirects, test SKUs), read them via `gdocs`/`gsheets` before finalizing `01`/`02`.

### Step 2: Risk Profile Triage & Action Sub-Commands
- **Profiles** (details in [`references/two_gate_review.md`](references/two_gate_review.md) §1):
  - `INVESTIGATE / ET-ONLY`: Technical root-cause analysis or ET quote with zero code edits authorized (`check ET`, `điều tra`). Run `pt.py init <ID> --et-only`: create compact `01` + `02` + `evidence/changelog/et.md` (with Rule 4 `Dev Self-Test` & `[Blocking]`/`[Non-blocking]` questions) and **skip `03`** until coding is approved.
  - `FAST`: Bounded copy/CSS tweak, zero contract change → **Compact Mode** (`01` & `02` ≤ 1 screen each, `03` ≤ 60 lines, 3–5 criteria, omit empty logs).
  - `BUILD`: Standard component or bug fix with known interfaces → Standard depth; dev self-review (`N/A` subagent gate).
  - `DEEP`: Multi-module logic, cross-task collisions, unexplained bug → Full depth + Machine Self-Audit at Gate 1 & 2.
  - `CRITICAL`: Payment, Checkout, Cart, Auth, DB Migration, Core/Shared files → Full depth + **Mandatory Subagent Review (`Model: inherit`)** at Gate 1 & 2.
  - *Proactive `/boost` Advisory*: For `DEEP`/`CRITICAL`, suggest upfront running `/boost` for deeper edge-case auditing.
  - `EPIC`: Satisfies **≥ 2 of 5 triggers** (≥2 repos/contexts, new DB tables/complex migration, new 3rd-party integration, ≥3 new screens, ET > 40h) → Lazy-load [`references/epic_decomposition.md`](references/epic_decomposition.md), generate Epic Overview (`01`) + Mini Architecture Probe & Sub-Task Inventory (`02` Sec 2: 3–7 single-repo sub-tasks ≤ 24h each), **STOP for approval** before scaffolding `subtasks/<slug>/`.
- **Action Sub-Commands**:
  - `/process-task fix [desc]`: Apply `systematic-debugging` (Preconditions First + Red Probe + single Root Cause) → audit 4-Quadrant Matrix (viewports 360–430px / tablet / desktop, 0/1/N items, short/multiline, states) → append Delta Plan in `02` → await approval (save `evidence/attempts/cp_<N>/` immediately before editing).
  - `/process-task verify [scope_or_IDs]`: Run `pt.py check-local` → `pt.py check-ui` (or individual probes/API checks) → update `03` Sec 2–4 with raw machine proof. **Batch-Verify Mode** (multiple IDs on same store/env, e.g. `verify SFS-749 750 751 752`): read `AGENTS.md` + `CONSTRAINTS.md` + open `.browser/` session **once**, verify across target URLs in one sweep, and update each ticket's `03` + `evidence/screenshots/`.
  - `/process-task handover`: Run `pt.py handover <TASK_DIR>` (runs `audit_task_health.py`, exports Option A/B to `evidence/changelog/handover.md`, and runs `lint_handover.py`) → follow `qa-handover`.
  - `/process-task human-check`: List `[Needs Human Check]` items from `03` Sec 3; promote to `PASS` ONLY on explicit user confirmation (`Confirmed by User, <date>`).
- **Sub-Skill Routing**: `brainstorming` (new/altered design → hydrate into `01`/`02`), `subagent-driven-development` (DEEP multi-module; **Single-Writer Rule**: only Main Agent writes `03`), `smart-test` (TDD & boundary vectors), `receiving-code-review`, and Chrome DevTools skills (`cookie-debugging`, `a11y-debugging`, `debug-optimize-lcp`, `memory-leak-debugging`).

---

## 2. Canonical Directory Structure (3-File Hard Cap)

Confine every task strictly to **three live documents**: `01_requirement.md`, `02_analysis_and_estimation.md`, `03_verification_and_handover.md` (plus synced `00_*.md`). **FORBIDDEN**: `04_*.md`, `05_*.md`, `00_baseline_*.md`, or renaming `03` — store baselines, CSVs, and probes in `evidence/probes/`.

```text
<workspace_root>/tasks/
├── CONSTRAINTS.md                      <-- Shared append-only gotchas (<50 lines)
└── <TASK_DIR_NAME>/
    ├── images/                         <-- [INPUT ONLY] Tracker screenshots
    ├── attachments/                    <-- [INPUT ONLY] Tracker docs/PDFs
    ├── evidence/{screenshots,probes,attempts,changelog,sync}/
    ├── 00_*_ticket.md                  <-- Synced tracker data
    ├── 01_requirement.md               <-- Scope & 3-lens criteria (or Epic Overview)
    ├── 02_analysis_and_estimation.md   <-- Investigation, plan & ET (or Decomposition)
    ├── 03_verification_and_handover.md <-- Verification matrix, retests & handover
    └── subtasks/<slug>/                <-- [EPIC only] Standard 01/02/03 + evidence/
```

---

## 3. Creating `01_requirement.md`

Template: [`resources/templates/canonical/template_01_requirement.md`](resources/templates/canonical/template_01_requirement.md) (Epic: [`template_01_epic_requirement.md`](resources/templates/canonical/template_01_epic_requirement.md)). Full heuristics & rubric: [`references/three_lens_heuristics.md`](references/three_lens_heuristics.md) & [`resources/rubrics/evaluation_criteria.yaml`](resources/rubrics/evaluation_criteria.yaml).

- **3-Lens Synthesis** (`Condition → Action → Observable Outcome`): Generate **only task-relevant** criteria (`AC 1..N`, `BA 1..N`, `QA 1..N`, `UX 1..N`); never pad fixed `N/A` boilerplate.
  - **Anti-Cargo-Cult Law**: Never write mechanical developer syntax (`element.exists = true`, `count === 4`) under BA/QA/UX.
  - **BA Lens (`AC`/`BA`)**: Commercial value, data combinatorics (0/1/N/pagination/nulls), state lifecycles, RBAC, error recovery. **QA Checklist Immutability Law**: Inherit QA/Client `AC 1..N` **verbatim** — never soften or delete; mark `FAILED`/`BLOCKED` in `03` if unfeasible.
  - **Adversarial QA Lens (`QA`)**: Tag technical safety invariants `[Derived]`; tag dev-suggested additions `[Proposed]` (requires approval). Hunt irregular viewports (360–430px), multiline overflow, rage-clicks, multi-store isolation, intermediate states, sibling DOM corruption, and clean-slate fallbacks. Stress vectors: [`resources/data/edge_cases/`](resources/data/edge_cases/).
  - **End-User Lens (`UX`)**: Loading/disabled/success feedback, input ergonomics, F5 reload retention, ≥44x44px tap targets, zero horizontal scroll, media aspect ratio & proportional polish. Headless/CLI tasks mark `N/A` with 1-line reason.

---

## 4. Creating `02_analysis_and_estimation.md` (Investigation & Plan)

Template: [`resources/templates/canonical/template_02_analysis.md`](resources/templates/canonical/template_02_analysis.md) (Epic: [`template_02_epic_analysis.md`](resources/templates/canonical/template_02_epic_analysis.md)). Gate checklist: [`references/two_gate_review.md`](references/two_gate_review.md).

1. **Preconditions First & Red Probe**: Verify (1) remote build/deploy receipt and (2) data/state preconditions before blaming code. Default to `repo-browser-session` (or `chrome-devtools-mcp`) for UI inspection. For integrated UI styling, run `extract_reference_styles.js` on a canonical live element for **DNA Anchoring** (zero-vacuum styling). Capture a **Red Probe** baseline for bug fixes before proposing the fix.
2. **Mid-Flight Profile Escalation**: If investigation or coding touches Core/Shared files, public contracts, or checkout/payment/auth → **IMMEDIATELY PAUSE CODING** (preserve working diff), escalate to `CRITICAL`/`DEEP`, run Gate 1, and obtain **explicit user re-approval**. If ≥2 EPIC triggers appear → pause and propose `EPIC` decomposition.
3. **Gate 1: Plan Review**: `CRITICAL` requires independent Subagent (`Model: inherit`, Strict No-Priming); `DEEP` runs Structured Machine Self-Audit (caller `grep` + schema checks).
4. **Probes, ET & Zero Fake Assumptions**:
   - Map `01` criteria IDs concisely to Planned Probes in `02` Sec 5 (do NOT copy-paste full AC prose).
   - **Dev ET Testing Rule**: Label dev verification strictly as **`Dev Self-Test`** (dev unit/local/sanity only — never bundle QA testing hours into Dev ET; list `QA ET` separately if needed).
   - **Zero Fake Assumptions**: Thoroughly check configs (`tailwind.config.*`, `package.json`), schemas, and ticket ACs first. Adopt repo-verified specs directly in Sec 1; include `Clarifying Questions & Assumptions` ONLY for genuine external business ambiguity (tag `[Blocking]` or `[Non-blocking] — Assumed: ...`).
5. **STOP for User Approval**: Present summary, modified files, `<Expected Branch>`, ET, Clarifying Questions (if any), and `[Needs Human Check]` ACs. Wait for explicit unambiguous approval (`FAST` supports one-shot approval of compact `01` + `02`).

---

## 5. Execution & Living Verification (Post-Approval)

Template: [`resources/templates/canonical/template_03_verification.md`](resources/templates/canonical/template_03_verification.md) (Epic: [`template_03_epic_verification.md`](resources/templates/canonical/template_03_epic_verification.md)). Standards: [`references/verification_matrix.md`](references/verification_matrix.md) & [`references/code_hygiene_conventions.md`](references/code_hygiene_conventions.md).

1. **Git Pre-Flight & Worktree**: Run `git_preflight.sh <expected_branch>` in each target repo. Always `git fetch origin` and fast-forward/branch from fresh `origin/<base_branch>` before creating `<expected_branch>`. If uncommitted tracked changes exist outside `tasks/` on the wrong branch → **STOP**. Use `.worktrees/<TASK_ID>` ONLY when user explicitly requests `--worktree`.
2. **Surgical Implementation & Circuit Breaker**:
   - **Checkpoints (`cp_<N>`)**: Copy target files to `evidence/attempts/cp_<N>/` before Attempt `N`; rollback ONLY modified attempt files on failed hypotheses (**FORBIDDEN**: `git restore .`, `git checkout .`, `git clean` on approved work).
   - **Context Containment**: Scope fixes strictly to target viewport/role/branch; never leak fixes into global/root selectors.
   - **Circuit Breaker**: 1 hypothesis per attempt. Max attempts without progress: **Build/TS: 1, Logic/State: 2, CSS/Visual: 3**. On trip → STOP editing → Runtime Evidence Mode (redact secrets, remove logs after) → Fresh-Context Debugger (Strict No-Priming) → max 1 attempt → else report Attempt Ledger to user.
   - Update `02` `## 6. Changelog` ONLY at major milestones (max 1 line).
3. **Gate 2: Code Review**:
   - Run `audit_blast_radius.py <TASK_DIR> <REPO_DIR>` first (0 secret leaks, 0 undeclared files).
   - `CRITICAL`: Invoke read-only Subagent (`Model: inherit`, Strict No-Priming) inspecting `git status --porcelain` + untracked files + revision diff + full surrounding `read_file` context + `verification-loop` outputs (never `git diff` alone). `DEEP`: Structured Machine Self-Audit with at least 1 negative probe.
4. **Living Verification (`03` Sec 1–4)**:
   - **Sec 1**: Environment URL, account alias/role (**zero plaintext secrets**), `[Executed]` vs `[Recipe]`.
   - **Sec 2 Gates**: Run `verify_tier1.sh` (Tier 1) → `probe_remote_receipt.py` (Tier 2 Remote Gatekeeper — if `REMOTE_DEPLOY_TIMEOUT_30S`, STOP at `PRE-CHECK PASS`; unpushed web code is `BLOCKED (Awaiting Deploy)`, NEVER `N/A`). Waivers must follow `WAIVED (Approver: <name>, Rationale: <reason>, Limits: <scope>)`.
   - **Sec 3 Living Matrix & Runtime Geometry**:
     - Every UI `PASS` requires: clean-session visual check (`sanitize_browser_session.js`), zero obstructing popups/Next.js dev overlays, responsive sweep (`360–430px` with `375px` anchor, `768px`, `1440px`), `audit_ui_page.js`, and **Runtime Geometry (`assert_runtime_geometry.js`)** (`--order`, `--nowrap --count N`, `--single-line`, `--dual-context` on mobile fixes). Save screenshots in `evidence/screenshots/r<round>_<ac_id>_<viewport>.png`.
     - If backend/Admin data is missing on remote: keep remote gates/ACs `BLOCKED`, test deterministic edge logic locally using [`resources/data/edge_cases/`](resources/data/edge_cases/), and stay at `IN PROGRESS — PRE-CHECK PASS`.
   - **Sec 4 Retests & Dual-Context Sweep**: In Round 2+, reset impacted ACs/gates to `[ ] RE-CHECK NEEDED`, run dual sweep (target context + non-target baseline + sibling DOM), record `diff_fingerprint.sh` hash, and compact older rounds to 1 line each.
   - **5 Standardized Verdicts**:
     1. `VERDICT: READY / PASS` (100% applicable Sec 3 `PASS`, all applicable Sec 2 gates `PASS`, live data verified)
     2. `VERDICT: READY — WITH APPROVED EXCEPTIONS` (non-waived gates `PASS`, remaining explicitly `WAIVED`)
     3. `VERDICT: PRE-CHECK PASS — LOCAL VERIFIED; AWAITING PR MERGE & CI/CD DEPLOY` (Archetype B Deploy Stop-Gate)
     4. `VERDICT: IN PROGRESS — PRE-CHECK PASS (Pending Remote Data/Sign-off)`
     5. `VERDICT: READY — PENDING HUMAN CHECK` (only `[Needs Human Check]` items remain)
5. **5 Deployment Archetypes**:
   - **A (Direct Preview — Shopify/Stencil)**: Push to preview → verify remote receipt & runtime ACs → `READY / PASS`.
   - **B (PR-Gated CI/CD — Next.js/React/Monorepos)**: Tier 1 Local → halt at Deploy Stop-Gate (`PRE-CHECK PASS`) + output **Option A** ([`template_pr_handoff_option_a.md`](resources/templates/handovers/template_pr_handoff_option_a.md)) → verify remote post-merge in Round 2.
   - **C (Serverless IaC — SST/Lambda/Fastify)**: Local tests + edge vectors → `npx sst deploy --stage` → verify routes/IPN webhooks → `READY / PASS`.
   - **D (Adobe Commerce / Magento)**: `setup:di:compile` → CI/CD → verify Varnish purge & B2B tiers → `READY / PASS`.
   - **E (CLI / Automation / Daemons)**: `pytest`/`unittest` + edge vectors → verify cron/daemon → `READY / PASS` (Tier 2 web `N/A`).
6. **6 Field Reality Protocols** (details in [`references/verification_matrix.md`](references/verification_matrix.md) §5 & [`references/code_hygiene_conventions.md`](references/code_hygiene_conventions.md)):
   - **A (Blocker Escalation)**: Never fake-pass; log `BLOCKED` using [`template_blocker_escalation.md`](resources/templates/escalations/template_blocker_escalation.md).
   - **B (Test Data Hygiene)**: Clean up synthetic dev orders/accounts post-test; document admin setup under `Action Required from Client`.
   - **C (Pre-existing Defects)**: Prove on `HEAD~1`/prod, log out-of-scope, never touch unrelated legacy bugs.
   - **D (Code Hygiene)**: Mirror local dialect; Greenfield = 100% data-driven + `modern-web-guidance`; Brownfield = surgical delta; zero hardcoded copy/thresholds or fabricated defaults.
   - **E (Holistic Delta Fix)**: Check 4-Quadrant Matrix before declaring fix done.
   - **F (Consumer Sanity Gate)**: Audit rendered UI against [`resources/rubrics/aesthetic_inspection_rubric.yaml`](resources/rubrics/aesthetic_inspection_rubric.yaml) before sign-off.

---

## 6. Git, Deployment & Handover Standards

1. **Git Policy**: Code on `<TASK_ID>` (or `AGENTS.md` branch); merge into `<TASK_ID>-staging` when pushing to shared staging. **NEVER** auto-run `git add`/`commit`/`push` — propose commands only, excluding `tasks/`, `.gemini/`, credentials.
2. **Handover Comment (`03` Sec 5 & `qa-handover`)**:
   - **Mutually Exclusive**: Render ONLY **Option A** (PR Handoff) OR **Option B** ([`template_qa_client_handover_option_b.md`](resources/templates/handovers/template_qa_client_handover_option_b.md)). Option B is **FORBIDDEN** until remote preview/staging reaches `READY / PASS` (or `WITH APPROVED EXCEPTIONS`).
   - **Option B Quality Gate**: Run `audit_task_health.py <TASK_DIR>` and `lint_handover.py <TASK_DIR>`. Keep strictly polite `-` bullets, zero emojis, zero technical jargon/CLI logs/file paths, specific test URLs/SKUs with preconditions, single root cause (bugs only), and `Action Required from Client` if needed.
   - **Non-Technical QA Steps**: NEVER tell QA to run console JS snippets (`window.dataLayer`), inspect raw headers, or decode JWTs — guide via UI actions and visual extensions (Dataslayer, Datalayer Checker, Omnibug).
3. **Closure & Memory Audit**: Set `01` `Status: COMPLETED` ONLY at `READY / PASS` (or `WITH APPROVED EXCEPTIONS`); use `PRE-CHECK PASS (AWAITING DEPLOY)` when awaiting PR merge. Append max 1 concise recurring-trap bullet to `tasks/CONSTRAINTS.md` (<50 lines) or state `Memory audit: No new constraint`.
