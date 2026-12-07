---
name: process-task
description: "Use this skill whenever receiving a task (Task ID alone, with description, or action sub-commands like '/process-task fix', '/process-task verify', '/process-task handover'). Orchestrates investigation, planning, estimation, and two-gate review across canonical task files (01, 02, 03), automatically assessing severity and invoking systematic-debugging, verification-loop, and verification-before-completion."
---

# Process Task Skill

<HARD-GATE>
CRITICAL RULE: Until the user explicitly approves the plan, execution is STRICTLY RESTRICTED to investigation, analysis, and estimation.
Do NOT write, modify, or refactor any project source code until the analysis is presented and the user explicitly approves ("OK", "Proceed", "Go ahead and code", etc.).
</HARD-GATE>

> **Read, Edit & Boundary Policy**:
> - Read `SKILL.md` ONCE at inception (never re-read in `fix`/`verify`/`handover`). Lazy-load [`two_gate_review.md`](references/two_gate_review.md) for `DEEP`/`CRITICAL`/Debugging (and Gate 2 audit checklist); [`three_lens_heuristics.md`](references/three_lens_heuristics.md) only for `BUILD`/`DEEP`/`CRITICAL` Phase A.
> - Use `batch_search` (never full `read_file`) for `tasks/*/02_*.md` collision scans, read targeted `<=150`-line ranges, and edit `01`/`02`/`03` via `fast_apply_edits` or single `write_file` (never parallel `edit_file` on one doc).
> - Reply in user's language; write `01`/`02`/`03` and handovers in English, strip `<!-- ... -->`, link local files as `[basename](file:///abs/path)`. Lifecycle: [`task_lifecycle.yaml`](config/task_lifecycle.yaml).
> - **2-Tier Split**: `tasks/<TASK_DIR>/` = cross-session Source of Truth (`01`/`02`/`03` + `evidence/`). Put **one-off scratch scripts** strictly in `brain/<id>/scratch/` (never in `tasks/`); never put `01`/`02`/`03`/shots in `brain/` (`audit_task_health.py` enforces). Copy chat uploads to `evidence/user_inputs/`. Durable receipts (`*.json`) & reusable `ux_flow_*.js` live in hidden `evidence/.probes/`; `cp_<N>/` checkpoints live outside workspace in `~/.gemini/task-archive/<repo>/<TASK_DIR>/attempts/` (recover lost tasks via `pt.py restore <ID>`). Skill locks **WHAT**; platform chooses **HOW**.

## 1. Quick Script Map (Mandatory `pt.py` Orchestrator)

Run [`scripts/pt.py`](scripts/pt.py) at each phase (`PT="python3 scripts/pt.py"`). **FORBIDDEN** to write ad-hoc Playwright/Puppeteer/Node scripts (`scratch/`, `node -e`) for screenshots, session sanitization, overflow/media/CLS/touch audits, `dataLayer` checks, or deploy polling. `pt.py` auto-resolves multi-repo subprojects from `01`/`02` or active `<TASK_ID>` branch/diff when `--repo` is omitted. Full helper & schema catalog: [`scripts/README.md`](scripts/README.md).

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

| Task Signal in `00` / `01` / ACs | Required `pt.py` Flags |
| :--- | :--- |
| Responsive UI / carousel / sticky / drawer / PDP *(default)* | `check-ui` (Dual-Fresh `375px` + `1440px` + passive CLS + `broken_videos`; auto Live diff on errors) |
| Pure CSS/copy tweak on 1 viewport (`FAST` only) | `check-ui --single-load` or `--viewport 375\|1440` (~5s) |
| Toggle / hover / modal / keyboard / scroll | `check-ui --action`: `click:<sel>`, `hover:<sel>`, `press:Escape`, `scroll-y:<px>`, `type:<sel>=<v>`, `wait:<ms>` + `--expect-visible`/`--expect-hidden`/`--expect-text`/`--assert-scroll-preserved` |
| AJAX / SPA / Empty-data / Live isolation | `check-ui --assert-no-reload` / `--expect-absent "<sel>"` |
| Analytics / GA4 / `dataLayer` / Geometry | `check-ui --expect-event "<name[:count]>"` / `--order` / `--nowrap --count N` / `--single-line` |
| Multi-step UX / Batch sweep (5–25 URLs) | `check-ui --flow evidence/.probes/ux_flow_<name>.js` / `--urls-file evidence/.probes/urls.txt` |
| Design-Oracle parity / Boundary widths | `check-ui --oracle-url <U> --oracle-selectors "body,h1,.btn" --breakpoints 640,641,900,901,1100,1101` |
| Perf / CWV / Leak / Bundle / Docker RAM | `check-perf --url <U> --compare-live [--mobile-throttle] [--block-third-party] [--leak-cycles 5]` / `--cmd "..." --baseline-cmd "..."` / `--bundle --docker-stats` |
| REST / GraphQL / AuthZ / Race / GTM | `check-api <U> [--auth-matrix m.json] [--race-once 5] [--baseline-url <B>] [--probe-auth-guard] [--runs 20]` / `--gtm-live <L> --gtm-staging <S>` |
| DB Migration / SQL / ORM / Query perf | `check-db [--explain "SELECT ..."] [--db-health] [--docker-service SVC]` |

---

## 2. Context Discovery, Risk Triage & Sub-Commands

1. **Workspace Context**: Read project `AGENTS.md` (or `CLAUDE.md`, `.gemini.md`) and `tasks/CONSTRAINTS.md` (<50 lines) first. Run `pt.py init <TASK_ID>`. Never hardcode/commit credentials (load from env or external credential store).
2. **Skill Boundaries**: `task-sync` owns syncing `00_*`, worklogs, tracker comments/statuses, and `feedback_ledger.json`; `process-task` updates ledger statuses only after verified fixes. Hand off RFP/SOW/new-project bids (>40h) to `project-et`.
3. **Input Resolution (`00` -> `01` -> `02`)**:
   - **Secondary Tracker ID (e.g. ClickUp)**: If `<TASK_ID>` has no direct folder, resolve client key via `tasks/*/00_clickup_ticket.md` or `raw_data*.json`; when both client (`00_jira_*`/`00_teamwork_*`) and `00_clickup_*` exist, scope strictly by client ID.
   - **Case A (ID only)**: If `00_*` exists and `01` is missing, inspect `00_*`, `images/`, `attachments/` (`markitdown` on PDF/DOCX), generate `01` AND investigate + draft `02` in the same turn before `<HARD-GATE>`. Ask user if neither `00_*` nor `01` exists.
   - **Case B (ID + details)**: Cross-check `00_*`, generate `01` + `02` together before `<HARD-GATE>`. Read linked Google Docs/Sheets via `gdocs`/`gsheets`.
   - **Feedback Delta Mode**: Run `triage_feedback.py <TASK_DIR>`, inspect full comments + screenshots, classify into 5 buckets (*Defect in Scope*, *Scope Change* `[Proposed]` + STOP, *Precondition Mismatch*, *Question*, *Duplicate*), reopen `01` only on reopen or valid defect/approved change, append `## 7. Delta Plan` ([`template_delta_plan.md`](resources/templates/delta/template_delta_plan.md)), and mark impacted items `[ ] RE-CHECK NEEDED` in `03`.
4. **Risk Profiles** *(By **mechanism & failure risk**, NEVER by folder/page like `checkout`/`payment` — see [`two_gate_review.md`](references/two_gate_review.md))*:
   - `INVESTIGATE / ET-ONLY`: Investigation/ET (`pt.py init <ID> --et-only`) -> compact `01` + `02` + `evidence/changelog/et.md`, skip `03`.
   - `FAST`: Copy/CSS/static tweak (even on Checkout/Cart UI), zero logic/state change -> `01`/`02` <=1 screen, `03` <=60 lines.
   - `BUILD`: Bounded feature, UI/form fix, opt-in/CRM sync, tracking, or non-transactional endpoint (even on Checkout/Cart UI if money/payment/AuthZ/order/DB untouched) -> Gate 1 `N/A`, **Gate 2 Self-Audit** (re-read + defaults + >=2 negative probes).
   - `DEEP`: Multi-module state refactor, XHR/fetch hooks, async race, perf/leak, shared layout side-effects, or unclear bug -> Machine Self-Audit (Gate 1 & 2, no subagent unless requested); suggest `/boost`.
   - `CRITICAL`: ONLY when modifying logic for **Money/Payment Execution** (pricing/discount/tax/payment capture/webhooks), **AuthN/AuthZ/RBAC/Secrets**, **Transactional Order/Inventory/DB Migrations**, or **Breaking Public Contracts** (NOT CRM/newsletter sync, tracking, or pass-through email/CSRF) -> **Mandatory Subagent Review (`Model: inherit`, Strict No-Priming)** at Gate 1 & 2.
   - `EPIC` (>=2 triggers: >=2 repos, DB migration, 3rd-party integration, >=3 screens, >40h): [`epic_decomposition.md`](references/epic_decomposition.md), approve before `subtasks/<slug>/`.
5. **Sub-Commands & Routing**:
   - `/process-task fix [desc]`: `systematic-debugging` (Preconditions -> Red Probe -> Root Cause) + 4-Quadrant Matrix -> `02` Delta Plan -> `<HARD-GATE>`.
   - `/process-task verify [IDs]`: `pt.py check-local` -> `pt.py check-ui` -> update `03`. Multi-ID on same store uses 1 browser sweep.
   - `/process-task handover`: `pt.py handover <TASK_DIR>` -> `qa-handover`. `/process-task human-check`: promote `[Needs Human Check]` only on explicit user confirmation.
   - Route cleanly via `brainstorming`, `subagent-driven-development` (**Single-Writer Rule**: Main Agent only writes `03`), `smart-test`, `receiving-code-review`, `repo-browser-session`, `chrome-devtools-plugin`.

---

## 3. Canonical 3-Document Lifecycle (`01` -> `02` -> `03`)

Strict 3-doc cap (`01_requirement.md`, `02_analysis_and_estimation.md`, `03_verification_and_handover.md`); never create `04_*`, `05_*`, or comment/ET drafts at task root (`evidence/changelog/` only).

```text
<workspace_root>/tasks/
├── CONSTRAINTS.md                      <-- Shared append-only traps (<50 lines)
└── <TASK_DIR_NAME>/
    ├── images/ & attachments/          <-- [TRACKER ONLY] Synced ticket media/docs
    ├── evidence/
    │   ├── screenshots/                <-- Verification shots (r<round>_<ac>_<vp>.png)
    │   ├── .probes/                    <-- Hidden receipts (*.json) & reusable ux_flow_*.js
    │   ├── changelog/                  <-- Draft comments, ET drafts, handover.md
    │   ├── sync/                       <-- feedback_ledger.json (task-sync)
    │   └── user_inputs/                <-- User-pasted chat uploads
    └── 00_*_ticket.md + 01 + 02 + 03 (+ subtasks/<slug>/ for EPIC)
```

### Phase A — `01_requirement.md` ([std](resources/templates/canonical/template_01_requirement.md) | [epic](resources/templates/canonical/template_01_epic_requirement.md) | [`three_lens_heuristics.md`](references/three_lens_heuristics.md) | [`evaluation_criteria.yaml`](resources/rubrics/evaluation_criteria.yaml))
- Always include verbatim client `AC 1..N` (`FAILED`/`BLOCKED` in `03` if unfeasible) + **QA `QA 1..N`** (scoped to ticket surface; log neighboring pre-existing bugs as `Out of Scope`/`Protocol C`, never `In Scope`), using `Condition -> Action -> Observable Outcome` and zero cargo-cult DOM syntax.
- **Opt-in lenses only (omit completely on routine technical/UI tasks)**: add `BA` only when business rules, calculations, state lifecycles, or RBAC change; add `End-User (UX)` only for meaningful user-facing flow/experience changes (clarity, effort, trust, real-world context — never repeat QA checks).

### Phase B — `02_analysis_and_estimation.md` ([std](resources/templates/canonical/template_02_analysis.md) | [epic](resources/templates/canonical/template_02_epic_analysis.md) | [`two_gate_review.md`](references/two_gate_review.md))
1. **Preconditions & DNA**: Check remote deploy + data preconditions first; capture live CSS DNA (`extract_reference_styles.js`) for UI styling and Red Probe baseline for bugs. Pause immediately for re-approval if mid-flight edits hit `CRITICAL`/`DEEP` escalation triggers or >=2 `EPIC` triggers.
2. **Gate 1 & Probe Map**: Run Gate 1 per Risk Profile (`CRITICAL`: Subagent with `00_*`, `01`, `02`; `DEEP`: Self-Audit; log out-of-scope suggestions in `Protocol C`). Map `01` IDs concisely in `02` Sec 5.
3. **Dev ET & Check-With-User-First**:
   - Strictly 3 headings (`Technical Investigation & Solution Analysis: X.Xh`, `Implementation: X.Xh`, `Dev Self-Test: X.Xh`) with `-` functional bullets, **hours ONLY on the 3 headings**, zero emojis, zero unsolicited code symbols. Never bundle QA hours into Dev ET.
   - Check configs/live site first; for Admin/CMS settings the agent lacks access to, **ask user first** before adding `Clarifying Questions` (`[Blocking]` or `[Non-blocking] — Assumed: ...`).
4. **STOP at `<HARD-GATE>`**: Present summary, modified files, `<Expected Branch>`, ET, Clarifying Questions, and `[Needs Human Check]` ACs.

### Phase C — Execution, `03_verification_and_handover.md` & Handover ([std](resources/templates/canonical/template_03_verification.md) | [epic](resources/templates/canonical/template_03_epic_verification.md) | [`verification_matrix.md`](references/verification_matrix.md) | [`code_hygiene_conventions.md`](references/code_hygiene_conventions.md))
1. **Git Pre-Flight & Checkpoints**: Run `git_preflight.sh` (fresh `origin/<base>`; if dirty from parallel tabs, isolate via `git worktree add`). Save `cp_<N>/` outside workspace (`~/.gemini/task-archive/<repo>/<TASK_DIR>/attempts/`); roll back only attempt files on failure. Circuit Breaker (**Build/TS: 1, Logic: 2, CSS/Visual: 3** -> stop & fresh-context debug). Update `02` `## 6. Changelog` at milestones only (1 line).
2. **Verification & Gates**: Run `pt.py check-local` -> Gate 2 per Risk Profile -> `pt.py check-ui` (clean session, zero ghost preview cookies, visual check + [`aesthetic_inspection_rubric.yaml`](resources/rubrics/aesthetic_inspection_rubric.yaml)). Never use `WAIVED` without `Approver/Rationale/Limits`.
3. **5 Verdicts**: `VERDICT: READY / PASS` | `VERDICT: READY — WITH APPROVED EXCEPTIONS` | `VERDICT: PRE-CHECK PASS — LOCAL VERIFIED; AWAITING PR MERGE & CI/CD DEPLOY` | `VERDICT: IN PROGRESS — PRE-CHECK PASS (Pending Remote Data/Sign-off)` | `VERDICT: READY — PENDING HUMAN CHECK`.
4. **5 Archetypes**: **A** Direct Preview (Shopify/Stencil) | **B** PR-Gated CI/CD (`PRE-CHECK PASS` + Option A) | **C** Serverless IaC (`sst`) | **D** Magento 2 (`di:compile`, Varnish) | **E** CLI/Daemon (Tier 2 web `N/A`).
5. **6 Field Protocols**: **A** Blocker ([`template_blocker_escalation.md`](resources/templates/escalations/template_blocker_escalation.md)) | **B** Clean test data + `Action Required from Client` | **C** Isolate pre-existing defects (`HEAD~1`/Live) | **D** Dialect hygiene (Greenfield data-driven + `modern-web-guidance`; Brownfield surgical; zero fabricated defaults) | **E** 4-Quadrant holistic fix | **F** Consumer aesthetic check.
6. **Git, Handover & Closure**: Code on `<TASK_ID>`/`AGENTS.md` branch; **NEVER** auto-merge locally or run `git add/commit/push` — propose commands only (excluding `tasks/`, `.gemini/`, credentials). Render **ONLY Option A** ([`template_pr_handoff_option_a.md`](resources/templates/handovers/template_pr_handoff_option_a.md)) OR **Option B** ([`template_qa_client_handover_option_b.md`](resources/templates/handovers/template_qa_client_handover_option_b.md) — forbidden before remote `READY / PASS`). **MR Dedicate (`[JiraMR]`/`MR Resouce allocate`/`moustacherepublic`)**: Skip Option A (`handover.md`) & ClickUp drafts (`in_progress.md`, `internal_code_review.md`); output **ONLY `qa_handover.md`** (`qa-handover`). Run `pt.py handover <TASK_DIR>` (non-technical QA steps, zero console JS snippets), set `01` `Status`, and update `tasks/CONSTRAINTS.md`.
