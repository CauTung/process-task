---
name: process-task
description: "Use this skill whenever receiving a task (Task ID alone, with description, or action sub-commands like '/process-task fix', '/process-task verify', '/process-task handover'). Orchestrates investigation, planning, estimation, and two-gate review across canonical task files (01, 02, 03), automatically assessing severity and invoking systematic-debugging, verification-loop, and verification-before-completion."
---

# Process Task Skill

<HARD-GATE>
CRITICAL RULE: Until the user explicitly approves the plan, execution is STRICTLY RESTRICTED to investigation, analysis, and estimation.
Do NOT write, modify, or refactor any project source code until the analysis is presented and the user explicitly approves ("OK", "Proceed", "Go ahead and code", etc.).
</HARD-GATE>

> **Read & Output Policy**: Read `SKILL.md` ONCE at task inception (NEVER re-read in `fix`/`verify`/`handover`). Lazy-load `references/*.md` only on phase entry. Reply in user's language; write `01`/`02`/`03` and handovers in English, strip `<!-- ... -->`, and link local files as `[basename](file:///abs/path)`. Lifecycle: [`task_lifecycle.yaml`](config/task_lifecycle.yaml).

> **Brain vs Task Boundary & Evolution**:
> - **2-Tier Separation**: `tasks/<TASK_DIR>/` is the cross-session Source of Truth (`01`/`02`/`03` + `evidence/`). `brain/<conversation-id>/` is ephemeral session workspace only. **NEVER** duplicate `01`/`02`/`03` or save verification shots/flows into `brain/` (`audit_task_health.py` fails on `brain/` links).
> - **User-Pasted Inputs**: Copy chat-pasted images (`brain/<id>/.user_uploaded/...`) into `evidence/user_inputs/` and link them in `01`/`02`.
> - **Auto-Archive**: `pt.py` mirrors `tasks/<TASK_DIR>/` one-way to `~/.gemini/task-archive/<repo>/<TASK_DIR>/` (0 tokens); recover via `pt.py restore <TASK_ID>`.
> - **Contract vs Execution**: Skill locks **WHAT** must hold (`01`/`02`/`03`, `<HARD-GATE>`, `pt.py` receipts, Staff invariants, Handover); leave **HOW** (batch tools, `/plan`, `/boost`, `swarm`, `run_workflow`, MCP) to platform capabilities.

## 1. Quick Script Map (Mandatory `pt.py` Orchestrator)

Execute [`scripts/pt.py`](scripts/pt.py) at each phase. **FORBIDDEN** to write ad-hoc Playwright/Puppeteer/Node scripts (`scratch/`, `node -e`) for screenshots, session sanitization, overflow/media/CLS/touch audits, `dataLayer` checks, or deploy polling. `pt.py` auto-resolves multi-repo subprojects from `01`/`02` or active `<TASK_ID>` branch/diff when `--repo` is omitted.
```bash
python3 scripts/pt.py init <TASK_ID> [--epic] [--et-only]          # Resolve ClickUp/Client ID + scaffold + toolchain + feedback
python3 scripts/pt.py check-local <TASK_ID> [--docker-service SVC] # Multi-stack Tier 1 + senior diff risk + Docker health + blast radius
python3 scripts/pt.py check-ui <TASK_ID> <URL> [OPTIONS]           # Dual-Fresh (~10s) + remote receipt + UX + Auto Live Diff + Batch
python3 scripts/pt.py check-perf <TASK_ID> [--url|--cmd|--bundle|--docker-stats]  # CWV/leak, p50/p95/p99, bundle/image size, Docker RAM burst
python3 scripts/pt.py check-api <TASK_ID> --url <URL> [OPTIONS]    # REST/GraphQL, breaking-change diff, --probe-auth-guard, burst p95
python3 scripts/pt.py check-db <TASK_ID> [--explain SQL] [--db-health] # Zero-downtime migration lock audit + read-only EXPLAIN (Docker/DSN/SQLite)
python3 scripts/pt.py handover <TASK_ID>                           # audit_task_health + export Option A/B + lint_handover
python3 scripts/pt.py restore <TASK_ID> [--repo DIR] [--force]     # Recover lost tasks/<TASK_ID>/ from ~/.gemini/task-archive/
```

**Auto-Select `pt.py` Verification Flags by Task Signal:**

| Task Signal in `00` / `01` / ACs | Required `pt.py` Command & Flags |
| :--- | :--- |
| Responsive UI / JS carousel / sticky bar / drawer / PDP *(default)* | `check-ui`: Default **Dual-Fresh** (Mobile `375px` + Desktop `1440px` + passive CLS + `broken_videos`; auto Live diff on errors) |
| Pure CSS/copy tweak on 1 viewport (`FAST` only) | `check-ui --single-load` or `--viewport 375\|1440` (~5s) |
| Toggle / hover / modal / keyboard / scroll position | `check-ui --action`: `click:<sel>`, `hover:<sel>`, `press:Escape`, `scroll-y:<px>`, `type:<sel>=<v>`, `wait:<ms>` + `--expect-visible`/`--expect-hidden`/`--expect-text`/`--assert-scroll-preserved` |
| AJAX / SPA update / Empty-data / Live isolation | `check-ui --assert-no-reload` and/or `--expect-absent "<sel>"` |
| Analytics / GA4 / `dataLayer` / Spatial geometry | `check-ui --expect-event "<name[:count]>"` / `--order` / `--nowrap --count N` / `--single-line` |
| Multi-step UX / Multi-page Batch sweep (5–25 URLs) | `check-ui --flow evidence/probes/ux_flow_<name>.js` / `--urls-file evidence/probes/urls.txt` |
| Design-Oracle parity / Boundary breakpoints | `check-ui --oracle-url <ORACLE> --oracle-selectors "body,h1,.btn" --breakpoints 640,641,900,901,1100,1101` |
| Performance / CWV / Leak / Bundle / Docker RAM | `check-perf --url <U> --compare-live [--mobile-throttle] [--block-third-party] [--leak-cycles 5]` / `--cmd "..." --baseline-cmd "..."` / `--bundle --docker-stats` *(auto cold->warm edge guard & interleaved A/B)* |
| REST / GraphQL / AuthZ Matrix / Race / GTM Parity | `check-api <U> [--auth-matrix m.json] [--race-once 5] [--baseline-url <B>] [--probe-auth-guard] [--runs 20]` / `--gtm-live <L> --gtm-staging <S>` |
| DB Migration / SQL / ORM / Query optimization | `check-db [--explain "SELECT ..."] [--db-health] [--docker-service SVC]` |

<details>
<summary>Modular Script, Schema & Rubric Reference Map (click when invoking directly)</summary>

| Component | Path & Purpose |
| :--- | :--- |
| **Bundle / Perf** | [`check_ui_bundle.js`](scripts/visual/check_ui_bundle.js) + [`_cdp_helper.js`](scripts/visual/_cdp_helper.js), [`audit_web_vitals.js`](scripts/visual/audit_web_vitals.js), [`audit_performance.py`](scripts/perf/audit_performance.py) |
| **Init / Health** | [`detect_toolchain.py`](scripts/governance/detect_toolchain.py), [`scaffold_task.sh`](scripts/governance/scaffold_task.sh), [`triage_feedback.py`](scripts/governance/triage_feedback.py) ([`feedback_ledger.schema.json`](schemas/feedback_ledger.schema.json)), [`audit_shopify_fleet.py`](scripts/governance/audit_shopify_fleet.py), [`audit_docker_health.py`](scripts/governance/audit_docker_health.py), [`audit_task_health.py`](scripts/governance/audit_task_health.py), [`lint_handover.py`](scripts/governance/lint_handover.py) |
| **Git, Diff & DB** | [`git_preflight.sh`](scripts/git/git_preflight.sh), [`diff_fingerprint.sh`](scripts/git/diff_fingerprint.sh), [`verify_tier1.sh`](scripts/runners/verify_tier1.sh), [`lint_template_syntax.py`](scripts/syntax/lint_template_syntax.py), [`audit_diff_quality.py`](scripts/security/audit_diff_quality.py), [`audit_db_safety.py`](scripts/data/audit_db_safety.py), [`audit_blast_radius.py`](scripts/security/audit_blast_radius.py) ([`security_rules.json`](config/security_rules.json), [`blast_radius_security_rubric.yaml`](resources/rubrics/blast_radius_security_rubric.yaml), [`blast_radius_receipt.schema.json`](schemas/blast_radius_receipt.schema.json)) |
| **Network & Visual** | [`probe_remote_receipt.py`](scripts/network/probe_remote_receipt.py), [`audit_api_contract.py`](scripts/network/audit_api_contract.py) ([`api_receipt.schema.json`](schemas/api_receipt.schema.json)), [`diff_gtm_containers.py`](scripts/network/diff_gtm_containers.py), [`extract_reference_styles.js`](scripts/visual/extract_reference_styles.js), [`sanitize_browser_session.js`](scripts/visual/sanitize_browser_session.js), [`capture_responsive_viewports.sh`](scripts/visual/capture_responsive_viewports.sh) ([`responsive_viewports.json`](presets/responsive_viewports.json)), [`audit_ui_page.js`](scripts/visual/audit_ui_page.js) ([`default_thresholds.json`](config/default_thresholds.json), [`audit_receipt.schema.json`](schemas/audit_receipt.schema.json)), [`assert_runtime_geometry.js`](scripts/visual/assert_runtime_geometry.js), [`diff_visual_snapshots.py`](scripts/visual/diff_visual_snapshots.py) ([`visual_diff_receipt.schema.json`](schemas/visual_diff_receipt.schema.json)) |

</details>

---

## 2. Context Discovery, Risk Triage & Sub-Commands

1. **Workspace Context**: Read project `AGENTS.md` (or `CLAUDE.md`, `.gemini.md`) and `tasks/CONSTRAINTS.md` (<50 lines) first. Run `pt.py init <TASK_ID>`. Never hardcode/commit credentials (`/var/www/html/credentials/`).
2. **Skill Boundaries**: `task-sync` owns syncing `00_*`, worklogs, tracker comments/statuses, and creating `feedback_ledger.json`; `process-task` updates ledger item statuses only after verified fixes. Hand off RFP/SOW/new-project bids (>40h) to `project-et`.
3. **Input Resolution (`00` -> `01` -> `02`)**:
   - **ClickUp ID**: If `<TASK_ID>` lacks a direct folder, resolve client key via `tasks/*/00_clickup_ticket.md` or `raw_data*.json`; when both client (`00_jira_*`/`00_teamwork_*`) and `00_clickup_*` exist, scope strictly by client ID.
   - **Case A (ID only)**: If `00_*` exists and `01` is missing, inspect `00_*`, `images/`, `attachments/` (run `markitdown` on PDF/DOCX), generate `01` AND immediately investigate + draft `02` in the same turn before stopping at `<HARD-GATE>`. Ask the user if neither `00_*` nor `01` exists.
   - **Case B (ID + details)**: Cross-check `00_*`, generate `01` + `02` together before `<HARD-GATE>`. Read linked Google Docs/Sheets via `gdocs`/`gsheets`.
   - **Feedback Delta Mode**: Run `triage_feedback.py <TASK_DIR>`, inspect full comments + screenshots, classify into 5 buckets (*Defect in Scope*, *Scope Change* `[Proposed]` + STOP, *Precondition Mismatch*, *Question*, *Duplicate*), reopen `01` only on tracker reopen or valid defect/approved change, append `## 7. Delta Plan` ([`template_delta_plan.md`](resources/templates/delta/template_delta_plan.md)), and mark impacted items `[ ] RE-CHECK NEEDED` in `03`.
4. **Risk Profiles**:
   - `INVESTIGATE / ET-ONLY`: Investigation/quote only (`pt.py init <ID> --et-only`) -> compact `01` + `02` + `evidence/changelog/et.md`, skip `03`.
   - `FAST`: Bounded CSS/copy tweak -> compact `01`/`02` <=1 screen, `03` <=60 lines.
   - `BUILD`: Standard feature/bug -> standard depth; dev self-review.
   - `DEEP`: Cross-module/unexplained bug -> full depth + Machine Self-Audit (Gate 1 & 2); suggest `/boost`.
   - `CRITICAL`: Checkout, Cart, Payment, Auth, DB Migration, Core/Shared files -> full depth + **Mandatory Subagent Review (`Model: inherit`, Strict No-Priming)** at Gate 1 & 2.
   - `EPIC` (>=2 triggers: >=2 repos, DB migration, 3rd-party integration, >=3 new screens, >40h): Lazy-load [`epic_decomposition.md`](references/epic_decomposition.md), stop for approval before `subtasks/<slug>/`.
5. **Action Sub-Commands & Sub-Skills**:
   - `/process-task fix [desc]`: `systematic-debugging` (Preconditions First -> Red Probe -> Root Cause) + 4-Quadrant Matrix -> `02` Delta Plan -> `<HARD-GATE>`.
   - `/process-task verify [IDs]`: `pt.py check-local` -> `pt.py check-ui` -> update `03`. Multi-ID on same store uses 1 browser sweep.
   - `/process-task handover`: `pt.py handover <TASK_DIR>` -> `qa-handover`. `/process-task human-check`: promote `[Needs Human Check]` ONLY on explicit user confirmation.
   - Route design/complex/tests/web/UI cleanly via `brainstorming`, `subagent-driven-development` (**Single-Writer Rule**: Main Agent only writes `03`), `smart-test`, `receiving-code-review`, `repo-browser-session`, `chrome-devtools-plugin` skills.

---

## 3. Canonical 3-Document Lifecycle (`01` -> `02` -> `03`)

Strict 3-doc cap (`01_requirement.md`, `02_analysis_and_estimation.md`, `03_verification_and_handover.md`); NEVER create `04_*`, `05_*`, or comment/ET drafts at task root (`evidence/changelog/` only).

```text
<workspace_root>/tasks/
├── CONSTRAINTS.md                      <-- Shared append-only traps (<50 lines)
└── <TASK_DIR_NAME>/
    ├── images/                         <-- [TRACKER ONLY] Synced ticket screenshots (task-sync)
    ├── attachments/                    <-- [TRACKER ONLY] Synced ticket docs/PDFs (task-sync)
    ├── evidence/
    │   ├── screenshots/                <-- Verification shots (r<round>_<ac>_<vp>.png)
    │   ├── probes/                     <-- Machine receipts (*.json) & reusable ux_flow_*.js
    │   ├── attempts/                   <-- Pre-edit checkpoints (cp_<N>/)
    │   ├── changelog/                  <-- Draft comments, ET drafts, handover.md
    │   ├── sync/                       <-- feedback_ledger.json (task-sync)
    │   └── user_inputs/                <-- User-pasted chat images/files (from .user_uploaded/)
    └── 00_*_ticket.md + 01 + 02 + 03 (+ subtasks/<slug>/ for EPIC)
```

### Phase A — `01_requirement.md` ([std](resources/templates/canonical/template_01_requirement.md) | [epic](resources/templates/canonical/template_01_epic_requirement.md) | [`three_lens_heuristics.md`](references/three_lens_heuristics.md) | [`evaluation_criteria.yaml`](resources/rubrics/evaluation_criteria.yaml))
- Synthesize **only task-relevant** `Condition -> Action -> Observable Outcome` criteria (`AC`, `BA`, `QA`, `UX`), no cargo-cult DOM syntax, inherit client `AC 1..N` **verbatim** (`FAILED`/`BLOCKED` in `03` if unfeasible).
- Cover BA combinatorics (0/1/N/pagination/nulls/RBAC), Adversarial QA (`[Derived]`, `[Proposed]`, edge vectors in `resources/data/edge_cases/`), and End-User UX (feedback states, F5 retention, >=44px tap targets, zero horizontal scroll, media proportionality).

### Phase B — `02_analysis_and_estimation.md` ([std](resources/templates/canonical/template_02_analysis.md) | [epic](resources/templates/canonical/template_02_epic_analysis.md) | [`two_gate_review.md`](references/two_gate_review.md))
1. **Preconditions & DNA**: Check remote deploy + data preconditions first; capture live CSS DNA (`extract_reference_styles.js`) for UI styling and Red Probe baseline for bugs. Pause immediately for re-approval if mid-flight edits hit Core/Shared files or >=2 `EPIC` triggers.
2. **Gate 1 & Plan Mapping**: `CRITICAL` requires independent Subagent Gate 1; `DEEP` runs Machine Self-Audit. Map `01` IDs concisely in `02` Sec 5.
3. **Dev ET & Check-With-User-First**:
   - Use strictly 3 headings (`Technical Investigation & Solution Analysis: X.Xh`, `Implementation: X.Xh`, `Dev Self-Test: X.Xh`) with `-` functional bullets, **hours ONLY on the 3 headings**, zero emojis, zero unsolicited code symbols. Never bundle QA hours into Dev ET.
   - Check configs/live site first; for Admin/CMS settings the agent lacks access to, **ask the user first** before adding `Clarifying Questions` (`[Blocking]` or `[Non-blocking] — Assumed: ...`).
4. **STOP at `<HARD-GATE>`**: Present summary, modified files, `<Expected Branch>`, ET, Clarifying Questions, and `[Needs Human Check]` ACs.

### Phase C — Execution, `03_verification_and_handover.md` & Handover ([std](resources/templates/canonical/template_03_verification.md) | [epic](resources/templates/canonical/template_03_epic_verification.md) | [`verification_matrix.md`](references/verification_matrix.md) | [`code_hygiene_conventions.md`](references/code_hygiene_conventions.md))
1. **Git Pre-Flight & Checkpoints**: Run `git_preflight.sh` (fetch/branch from fresh `origin/<base>`). Save `evidence/attempts/cp_<N>/` before editing; roll back only attempt files on failure. Respect Circuit Breaker (**Build/TS: 1, Logic: 2, CSS/Visual: 3** -> stop & fresh-context debug). Update `02` `## 6. Changelog` at milestones only (1 line).
2. **Verification & Aesthetic/Hygiene Gates**: Run `pt.py check-local` -> Gate 2 (`CRITICAL` Subagent on `git status` + diff + full context; `DEEP` self-audit) -> `pt.py check-ui` (clean session, zero ghost preview cookies, visual check + [`aesthetic_inspection_rubric.yaml`](resources/rubrics/aesthetic_inspection_rubric.yaml)). Never use `WAIVED` without `Approver/Rationale/Limits`.
3. **5 Standardized Verdicts**:
   - `VERDICT: READY / PASS` (all Sec 2 & 3 `PASS` on live/remote)
   - `VERDICT: READY — WITH APPROVED EXCEPTIONS` (remaining `WAIVED`)
   - `VERDICT: PRE-CHECK PASS — LOCAL VERIFIED; AWAITING PR MERGE & CI/CD DEPLOY` (Archetype B Stop-Gate)
   - `VERDICT: IN PROGRESS — PRE-CHECK PASS (Pending Remote Data/Sign-off)` (missing remote data/sandbox tested locally)
   - `VERDICT: READY — PENDING HUMAN CHECK`
4. **5 Deployment Archetypes**: **A** Direct Preview (Shopify/Stencil) | **B** PR-Gated CI/CD (`PRE-CHECK PASS` + Option A) | **C** Serverless IaC (`sst`) | **D** Magento 2 (`di:compile`, Varnish) | **E** CLI/Daemon (Tier 2 web `N/A`).
5. **6 Field Protocols**: **A** Blocker ([`template_blocker_escalation.md`](resources/templates/escalations/template_blocker_escalation.md)) | **B** Clean test data + `Action Required from Client` | **C** Isolate pre-existing defects (`HEAD~1`/Live) | **D** Dialect hygiene (Greenfield data-driven + `modern-web-guidance`; Brownfield surgical; zero fabricated defaults) | **E** 4-Quadrant holistic fix | **F** Consumer aesthetic check.
6. **Git, Handover & Closure**: Code on `<TASK_ID>`/`AGENTS.md` branch; **NEVER** auto-merge locally or run `git add/commit/push` — propose commands only (excluding `tasks/`, `.gemini/`, credentials). Render **ONLY Option A** ([`template_pr_handoff_option_a.md`](resources/templates/handovers/template_pr_handoff_option_a.md)) OR **Option B** ([`template_qa_client_handover_option_b.md`](resources/templates/handovers/template_qa_client_handover_option_b.md) — forbidden before remote `READY / PASS`). Run `pt.py handover <TASK_DIR>` (non-technical QA steps via Dataslayer/Omnibug, never console JS snippets), set `01` `Status: COMPLETED` (or `PRE-CHECK PASS`), and audit `tasks/CONSTRAINTS.md`.
