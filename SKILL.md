---
name: process-task
description: "Use this skill when receiving a development sprint task (Task ID alone, with description, or sub-commands like '/process-task fix', '/process-task verify', '/process-task handover'). Orchestrates investigation, planning, estimation, and two-gate review across canonical task files (01, 02, 03), invoking systematic-debugging, requesting-code-review, verification-loop, and verification-before-completion. Do NOT use for presales RFP/SOW/new-project bids (>40h -> project-et) or greenfield system architecture (-> techlead-blueprint)."
---

# Process Task Skill

<HARD-GATE>
CRITICAL RULE: Until the user explicitly approves the plan, execution is STRICTLY RESTRICTED to investigation, analysis, and estimation.
Do NOT write, modify, or refactor any project source code until the analysis is presented and the user explicitly approves ("OK", "Proceed", "Go ahead and code", etc.).
</HARD-GATE>

> **Read, Edit & Boundary Policy**:
> - Read `SKILL.md` ONCE at inception (skip re-reading in `fix`/`verify`/`handover`). Lazy-load [`two_gate_review.md`](references/two_gate_review.md) (`DEEP`/`CRITICAL`/Debugging/Gate 2) and [`three_lens_heuristics.md`](references/three_lens_heuristics.md) (`BUILD`/`DEEP`/`CRITICAL` Phase A).
> - Scan `tasks/*/02_*.md` collisions via `batch_search`, read targeted `<=150`-line ranges, and edit `01`/`02`/`03` atomically (never parallel `edit_file` on one doc).
> - Reply in user's language; write `01`/`02`/`03` and handovers in English (no `<!-- ... -->`), link local files as `[basename](file:///abs/path)`. Lifecycle: [`task_lifecycle.yaml`](config/task_lifecycle.yaml).
> - **2-Tier Split**: `tasks/<TASK_DIR>/` = Source of Truth (`01`/`02`/`03` + `evidence/`). Put one-off scripts in `brain/<id>/scratch/` (never in `tasks/`), copy chat uploads to `evidence/user_inputs/`, keep receipts/flows in `evidence/.probes/`, and never store `01`/`02`/`03`/shots in `brain/` (`audit_task_health.py` enforces). Checkpoints (`cp_<N>/`) live in `~/.gemini/task-archive/<repo>/<TASK_DIR>/attempts/` (recover via `pt.py restore <ID>`).

## 1. Quick Script Map (Mandatory `pt.py` Orchestrator)

Run [`scripts/pt.py`](scripts/pt.py) at each phase (`PT="python <SKILL_DIR>/scripts/pt.py"`, where `<SKILL_DIR>` is the directory of this `SKILL.md`; use `python3` on Linux/macOS, `python` on Windows). **FORBIDDEN** to write ad-hoc Playwright/Puppeteer/Node scripts (`scratch/`, `node -e`) for screenshots, session sanitization, overflow/media/CLS/touch audits, `dataLayer` checks, or deploy polling. `pt.py` auto-resolves multi-repo subprojects from `01`/`02` or active `<TASK_ID>` branch/diff when `--repo` is omitted. Full helper & flag matrix: [`scripts/README.md`](scripts/README.md#ptpy-task-signal-flag-matrix).

```bash
$PT init <TASK_ID> [--epic] [--et-only]          # Resolve ticket ID + scaffold + search hygiene + toolchain + feedback
$PT check-local <TASK_ID> [--docker-service SVC] # Tier 1 + diff risk + Docker health + blast radius + diff hash
$PT check-ui <TASK_ID> <URL> [OPTIONS]           # Dual-Fresh (~10s) + remote receipt + UX + Auto Live Diff + Batch
$PT check-perf <TASK_ID> [--url|--cmd|--bundle|--docker-stats]  # CWV/leak, p50/p95/p99, bundle/image delta, Docker RAM
$PT check-api <TASK_ID> --url <URL> [OPTIONS]    # REST/GraphQL, breaking-change diff, --probe-auth-guard, burst p95
$PT check-db <TASK_ID> [--explain SQL] [--db-health] # Zero-downtime migration lock audit + read-only EXPLAIN
$PT handover <TASK_ID>                           # Prune legacy attempts + audit_task_health + export Option A/B + lint
$PT restore <TASK_ID> [--repo DIR] [--force]     # Recover tasks/<TASK_ID>/ from archive
```

| Domain | Key `pt.py` Flags *(full matrix in [`scripts/README.md`](scripts/README.md#ptpy-task-signal-flag-matrix))* |
| :--- | :--- |
| UI / UX / Oracle | `check-ui` (Dual-Fresh `375px`+`1440px`), `--single-load`, `--action`/`--expect-*`, `--flow`, `--oracle-url`, `--breakpoints` |
| Perf / Leak / RAM | `check-perf --url <U> --compare-live [--leak-cycles 5]`, `--cmd ... --baseline-cmd ...`, `--bundle`, `--docker-stats` |
| API / AuthZ / GTM | `check-api <U> [--auth-matrix m.json] [--race-once 5] [--probe-auth-guard] [--runs 20]`, `--gtm-live <L> --gtm-staging <S>` |
| DB / Migration | `check-db [--explain "SELECT ..."] [--db-health] [--docker-service SVC]` |

---

## 2. Context Discovery, Risk Triage & Sub-Commands

1. **Workspace Context**: Read `AGENTS.md`/`CLAUDE.md`/`.gemini.md` and `tasks/CONSTRAINTS.md` (<50 lines); run `pt.py init <TASK_ID>`. Never hardcode/commit credentials.
2. **Skill Boundaries**: `task-sync` owns syncing `00_*`, worklogs, tracker comments/statuses, and `feedback_ledger.json`; hand off RFP/SOW/new bids (>40h) to `project-et`.
3. **Input Resolution (`00` -> `01` -> `02`)**:
   - **Secondary ID (ClickUp)**: Resolve client key via `tasks/*/00_clickup_ticket.md` or `raw_data*.json`; if both client (`00_jira_*`/`00_teamwork_*`) and `00_clickup_*` exist, scope by client ID.
   - **Case A (ID only)**: Inspect `00_*`, `images/`, `attachments/` (`markitdown` on PDF/DOCX); draft `01` + `02` together before `<HARD-GATE>` (ask user if neither `00_*` nor `01` exists).
   - **Case B (ID + details)**: Cross-check `00_*`, draft `01` + `02` before `<HARD-GATE>`; read linked Google Docs/Sheets via `gdocs`/`gsheets`.
   - **Feedback Delta Mode**: Run [`triage_feedback.py`](scripts/governance/triage_feedback.py) `<TASK_DIR>`, classify into 5 buckets (*Defect in Scope*, *Scope Change* `[Proposed]` + STOP, *Precondition Mismatch*, *Question*, *Duplicate*), reopen `01` only on reopen/defect/approved change, append `## 7. Delta Plan` ([`template_delta_plan.md`](resources/templates/delta/template_delta_plan.md)), mark `[ ] RE-CHECK NEEDED` in `03`.
4. **Risk Profiles** *(by **mechanism & failure risk**, NEVER folder/page name — full table in [`two_gate_review.md`](references/two_gate_review.md))*:
   - `INVESTIGATE / ET-ONLY`: `pt.py init <ID> --et-only` -> compact `01` + `02` + `evidence/changelog/et.md`, skip `03`.
   - `FAST`: Copy/CSS/static tweak (zero logic/state change) -> `01`/`02` <=1 screen, `03` <=60 lines.
   - `BUILD`: Bounded feature/UI/CRM/tracking (money, payment, AuthN/AuthZ, order/inventory, DB untouched) -> Gate 1 `N/A`, **Gate 2 Self-Audit via `requesting-code-review`** (+ >=2 negative probes).
   - `DEEP`: Multi-module state/XHR refactor, async race, perf/leak, shared layout side-effect, unclear bug -> Machine Self-Audit (Gate 1 & 2); suggest `/boost`.
   - `CRITICAL`: Logic for **Money/Payment**, **AuthN/AuthZ/RBAC/Secrets**, **Transactional Order/Inventory/DB Migrations**, or **Breaking Public Contracts** -> **Mandatory No-Priming Subagent (`Model: inherit`)** at Gate 1 & 2.
   - `EPIC` (>=2 triggers: >=2 repos, DB migration, 3rd-party integration, >=3 screens, >40h): [`epic_decomposition.md`](references/epic_decomposition.md) before `subtasks/<slug>/`.
5. **Sub-Commands & Routing**:
   - `/process-task fix [desc]`: `systematic-debugging` (Preconditions -> Red Probe -> Root Cause) + 4-Quadrant Matrix -> `02` Delta Plan -> `<HARD-GATE>`.
   - `/process-task verify [IDs]`: `pt.py check-local` -> `pt.py check-ui` -> update `03`. Multi-ID on same store uses 1 browser sweep.
   - `/process-task handover`: `pt.py handover <TASK_DIR>` -> `qa-handover`. `/process-task human-check`: promote `[Needs Human Check]` only on explicit user confirmation.
   - Route cleanly via `brainstorming`, `subagent-driven-development` (**Single-Writer Rule**: Main Agent only writes `03`), `smart-test`, `requesting-code-review`, `receiving-code-review`, `repo-browser-session`, `chrome-devtools-plugin`.

---

## 3. Canonical 3-Document Lifecycle (`01` -> `02` -> `03`)

Strict 3-doc cap (`01_requirement.md`, `02_analysis_and_estimation.md`, `03_verification_and_handover.md`); never create `04_*`, `05_*`, or comment/ET drafts at task root (`evidence/changelog/` only).

```text
<workspace_root>/tasks/
├── CONSTRAINTS.md            # Shared traps (<50 lines)
└── <TASK_DIR_NAME>/
    ├── images/ & attachments/
    ├── evidence/{screenshots, .probes, changelog, sync, user_inputs}/
    └── 00_*_ticket.md + 01 + 02 + 03 (+ subtasks/<slug>/ for EPIC)
```

### Phase A — `01_requirement.md` ([std](resources/templates/canonical/template_01_requirement.md) | [epic](resources/templates/canonical/template_01_epic_requirement.md) | [`three_lens_heuristics.md`](references/three_lens_heuristics.md) | [`evaluation_criteria.yaml`](resources/rubrics/evaluation_criteria.yaml))
- Include verbatim client `AC 1..N` + scoped **QA `QA 1..N`** (`Condition -> Action -> Observable Outcome`; log neighboring pre-existing bugs as `Out of Scope`/`Protocol C`).
- **Opt-in lenses**: add `BA` only for business rules/calculations/state/RBAC; add `End-User (UX)` only for meaningful user-flow changes.

### Phase B — `02_analysis_and_estimation.md` ([std](resources/templates/canonical/template_02_analysis.md) | [epic](resources/templates/canonical/template_02_epic_analysis.md) | [`two_gate_review.md`](references/two_gate_review.md))
1. **Preconditions & DNA**: Check remote deploy + data preconditions first; capture live CSS DNA ([`extract_reference_styles.js`](scripts/visual/extract_reference_styles.js)) or Red Probe baseline. Pause for re-approval if mid-flight edits hit `CRITICAL`/`DEEP`/`EPIC` triggers.
2. **Gate 1 & Probe Map**: Run Gate 1 per Risk Profile; map `01` IDs in `02` Sec 5.
3. **Dev ET & Clarifying Questions**:
   - Strictly 3 headings (`Technical Investigation & Solution Analysis: X.Xh`, `Implementation: X.Xh`, `Dev Self-Test: X.Xh`) with `-` functional bullets, **hours ONLY on headings**, zero emojis/QA hours/unsolicited code symbols.
   - Check configs/live site first; ask user about inaccessible Admin/CMS settings before adding `[Blocking]`/`[Non-blocking] — Assumed:` questions.
4. **STOP at `<HARD-GATE>`**: Present summary, modified files, `<Expected Branch>`, ET, Clarifying Questions, and `[Needs Human Check]` ACs.

### Phase C — Execution, `03_verification_and_handover.md` & Handover ([std](resources/templates/canonical/template_03_verification.md) | [epic](resources/templates/canonical/template_03_epic_verification.md) | [`verification_matrix.md`](references/verification_matrix.md) | [`code_hygiene_conventions.md`](references/code_hygiene_conventions.md))
1. **Git Pre-Flight & Checkpoints**: Run [`git_preflight.sh`](scripts/git/git_preflight.sh) (fresh `origin/<base>`; if dirty from parallel tabs, isolate via `git worktree add`). Save `cp_<N>/` outside workspace (`~/.gemini/task-archive/<repo>/<TASK_DIR>/attempts/`); roll back only attempt files on failure. Circuit Breaker (**Build/TS: 1, Logic: 2, CSS/Visual: 3** -> stop & fresh-context debug). Update `02` `## 6. Changelog` at milestones only (1 line).
2. **Verification & Gates**: Run `pt.py check-local` -> Gate 2 via `requesting-code-review` per Risk Profile (Code Quality, Security, Loops/N+1 & Hygiene) -> `pt.py check-ui` (clean session, zero ghost preview cookies, visual check + [`aesthetic_inspection_rubric.yaml`](resources/rubrics/aesthetic_inspection_rubric.yaml)). Never use `WAIVED` without `Approver/Rationale/Limits`.
3. **Verdicts, Archetypes & Field Protocols** *(full matrix in [`verification_matrix.md`](references/verification_matrix.md))*:
   - **Verdicts**: `READY / PASS` | `READY — WITH APPROVED EXCEPTIONS` | `PRE-CHECK PASS — LOCAL VERIFIED; AWAITING PR MERGE & CI/CD DEPLOY` | `IN PROGRESS — PRE-CHECK PASS` | `READY — PENDING HUMAN CHECK`.
   - **Archetypes**: **A** Direct Preview (Shopify/Stencil) | **B** PR-Gated CI/CD | **C** Serverless IaC (`sst`) | **D** Magento 2 | **E** CLI/Daemon.
   - **Field Protocols**: **A** Blocker ([`template_blocker_escalation.md`](resources/templates/escalations/template_blocker_escalation.md)) | **B** Clean test data + `Action Required from Client` | **C** Isolate pre-existing defects | **D** Dialect hygiene (`modern-web-guidance`, zero fabricated defaults) | **E** 4-Quadrant fix | **F** Consumer aesthetic check.
4. **Git, Handover & Closure**: Code on `<TASK_ID>`/`AGENTS.md` branch; **NEVER** auto-merge locally or run `git add/commit/push` — propose commands only (excluding `tasks/`, `.gemini/`, credentials). Render **ONLY Option A** ([`template_pr_handoff_option_a.md`](resources/templates/handovers/template_pr_handoff_option_a.md)) OR **Option B** ([`template_qa_client_handover_option_b.md`](resources/templates/handovers/template_qa_client_handover_option_b.md) — forbidden before remote `READY / PASS`). **MR Dedicate (`[JiraMR]`/`MR Resouce allocate`/`moustacherepublic`)**: Skip Option A (`handover.md`) & ClickUp drafts (`in_progress.md`, `internal_code_review.md`); output **ONLY `qa_handover.md`** (`qa-handover`). Run `pt.py handover <TASK_DIR>` (non-technical QA steps, zero console JS snippets), set `01` `Status`, and update `tasks/CONSTRAINTS.md`.
