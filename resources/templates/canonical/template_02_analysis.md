# Analysis & Estimation: [<TASK_ID>] <Task Title>
<!-- Strip instructional HTML comments when generating the actual task file. Compact Mode (FAST): keep <= 1 screen. -->

- **Execution Profile**: [FAST | BUILD | DEEP | CRITICAL]
<!-- For Profile EPIC, use resources/templates/canonical/template_02_epic_analysis.md instead of this template. -->
- **Verification Floor**: [Basic | Standard | Full | Strict]
- **Plan Review Gate (Gate 1)**: [NOT RUN | IN PROGRESS | NEEDS FIX | BLOCKED (No Subagent) | PASS (Audited by Subagent — CRITICAL) | PASS (Self-Audited with Machine Trace — DEEP) | N/A (FAST/BUILD)]
- **Expected Branch**: Strictly follow project `AGENTS.md` (Default is `<TASK_ID>` only, e.g., `PROJ-1234`, `TASK-453`, `41833773`; or project-specific format like `feature/<TASK_ID>` if required by `AGENTS.md`).
- **Base Branch**: `<Base branch, e.g., main, master, or parent task branch PARENT-100>`
- **Deployment Archetype**: [Archetype A (Direct Preview Push) | Archetype B (PR-Gated CI/CD Staging)]

## 1. Requirement Analysis & Impacted Areas
- **Summary Analysis**: Detailed technical breakdown of verified root cause / what needs to be changed.
- **Verified Technical Specs / Contracts**:
  - [Concrete verified specs: Figma/Design Oracle tokens/breakpoints (for UI); Schema fields/API contract/fallbacks (for Data); or Preconditions/State transitions (for Logic)].
- **Source-of-Truth & Drift Check** *(DEEP/CRITICAL/Multi-Repo — omit if N/A)*:
  - Authoritative source & latest ADR verified: [None | Confirmed against `<doc/ADR>` — zero drift / drift flagged: `...`]
  - Staging-vs-Prod & Out-of-Git Parity (GTM/Admin/CMS/Branches): [Aligned | Discrepancy: `...`]
- **Cross-Task Collision / History Check**:
  - `file1.ext`: [No collision | Touched in task XXX — Gotchas: ...]
- **Affected Files / Components**:
  - `path/to/feature-file.ext` (Line XX–YY): [Feature-scoped | Specific change description]
  - `path/to/shared-file.ext`: [SHARED/CORE - Strict Blast Radius Guard | Specific change description]

## 2. Expected File Changes
- **`path/to/file1.ext`**:
  - **Lines**: XX–YY
  - **Proposed Change**: [Precise logic change or draft code snippet/diff]
- **`path/to/file2.ext`** [NEW]:
  - **Proposed Content**: [Outline function/class/template structure]

## 3. Solution & Technical Approach
- **Selected Approach**:
  - High-level architecture / flow of changes and key logic updates.
- **Trade-offs & Alternatives (if applicable)**:
  - Comparison of options with clear recommendation.

## 4. Risk Assessment & Live Behavior Check
- **Scope Discipline & Live Verification**:
  - Distinguish core code requirement vs existing live behavior vs 3rd-party app/CMS config.
- **Pre-existing Defects & Scope Boundary**:
  - [None detected | Detected existing defect on target screen: <Description> -> Proof: <Commit/Live baseline> -> Action: <Split into separate ticket to preserve blast radius>].
- **Baseline Common-Sense Guardrails & Code Hygiene**:
  - Form validation, 4 UI States (Loading skeleton, Empty, Error with retry, Success), basic security (no hardcoded secrets or PII logging), and context-aware code hygiene (Greenfield: 100% data-driven; Brownfield: follow existing patterns to minimize blast radius; Zero fabricated defaults).
- **Spec / Design Discrepancy Note (if applicable)**:
  - [None | Discrepancy detected: <Point of spec/design error or infeasibility> -> Alternative proposed: <Alternative solution> -> User approval status].
- **Staff Invariants & Failure Boundaries** *(DEEP/CRITICAL only — omit for FAST/simple UI)*:
  - State Machine & Fail-Closed Sentinels: [404 vs 5xx/timeout, sentinel values like `'0'`/`null`, forbidden transitions]
  - Concurrency, Lock Order & Idempotency: [Lock order, `409` stale guard, double-submit/`F5`/webhook dedup]
  - AuthZ & Ownership Matrix: [`401` unauth | `403` wrong role | `404` foreign owner/IDOR | role levels]
  - Hidden System Bounds: [3rd-party pagination limits, UTC vs local-day timezone cutoffs, event bubbling/capture]
- **Technical Risks & Edge Cases**:
  - Direct risks (breaking changes, null/empty states, mobile responsiveness, performance).
- **Mitigation Plan**:
  - Defensive fallbacks and local verification steps.

## 5. Estimation (ET) & Verification Probe Plan
<!-- For full sprint/retainer quotes or multi-batch migrations, include Story Points (SP), split Dev ET vs QA ET, and break down by Phased Batches (Batch 1 Pilot / Batch 2 Bulk) where applicable. -->
- **Approved / Contractual Budget**: X.Xh / X SP (or N/A)
- **Independent Engineering Estimate (ET)**: Y.Yh (or Total: Y.Yh — Dev: D.Dh | QA: Q.Qh)
- **Variance**: [On track / +/- Z.Zh - Note: If ET exceeds budget, highlight scope adjustment or phased delivery]
- **Breakdown** (English, concise, zero emojis, hours ONLY on the 3 main phases — no sub-item hour splits, no unsolicited deep technical jargon):
  - Technical Investigation & Solution Analysis: X.Xh
    - <Concise work-item summary>
    - <Concise work-item summary>
  - Implementation: X.Xh
    - <Concise work-item summary>
    - <Concise work-item summary>
  - Dev Self-Test: X.Xh
    - <Concise verification / regression summary>
    - <Concise verification / regression summary>
- **Clarifying Questions & Assumptions** *(Include ONLY genuine external business/scope ambiguities. Check codebase, configs, and live storefront first; for Admin/CMS/dashboard checks the agent cannot access directly — e.g. Shopify Admin Theme Editor — ALWAYS ask the user first before escalating to PM/Client; omit any question resolvable by self-check or user access; omit section entirely if 100% clear)*:
  - `[Blocking]` <Business logic or scope question that cannot be answered from code/user access and must be resolved before coding>?
  - `[Non-blocking]` <Edge-case scope question not covered by code/ticket>? — Assumed: <Recommended default behavior/boundary>.
- **Test Data Hygiene & Client Preconditions**:
  - Dev test data cleanup mandate: [Confirmed: will delete or draft test records post-verification]
  - Action required from client: [None | Requires client/admin setup: <Summary>]

### Verification & Probe Plan (Static Planning Baseline — Zero AC Text Duplication)
<!-- Map criteria IDs from 01_requirement.md concisely to their planned verification probe. Living checkboxes and runtime proof belong exclusively in 03_verification_and_handover.md. -->

#### Pillar 1: Criteria-to-Probe Mapping (Referencing `01_requirement.md` IDs)
- **`AC 1..N`, `BA 1..N` (Business & Functional Rules)**: Planned Probe → `<repo-browser-session inspect / chrome-devtools-mcp / Scoped Script / Unit Test>`
- **`QA 1..N` (Adversarial QA, Intermediate States, Sibling DOM & Blast Radius)**: Planned Probe → `<Boundary/negative input test / Multi-state click trace / Viewport 375px & 1440px inspect>`
- **`UX 1..N` (End-User Ergonomics & State Resilience)**: Planned Probe → `<Loading/input/reload DOM inspect | N/A with reason if headless>`

#### Pillar 2: Blast Radius & System Protection Baseline
- **Zero Shared Blast Radius**: Preserves existing contracts, interfaces, and layouts across shared modules.
- **Integration & Telemetry Integrity**: Preserves existing analytics events, webhooks, and telemetry pipelines.
- **Third-Party Coexistence**: Coexists cleanly with active extensions/apps without runtime exceptions.

#### Pillar 3: Edge Cases, Viewport & Preconditions Baseline
- **Data Permutations & Boundaries**: Covers applicable empty, single-item, boundary, and null/partial states.
- **Viewport & Client Resilience**: Covers target screen resolutions (375px/1440px) and client quirks (e.g. iOS Safari `100dvh`).
- **Defensive Error Handling**: Handles network latency, timeouts, and failure states without state corruption.

#### Pillar 4: Planned Quality & Review Gates Baseline
- **Tier 1 (Done Local)**: Clean Build, Linter, Type-Check & Scoped Tests (Planned commands: `<e.g. npm run build, yarn type-check>`)
- **Tier 2 (Done Remote)**: Target Preview / Staging Environment (Planned target: `<Theme ID / Staging URL / N/A for local CLI>`)
- **Gate 2 (Code Review)**: [Subagent for CRITICAL | Machine Self-Audit for DEEP | N/A for FAST/BUILD]

## 6. Changelog & Evidence (Milestone-Only)
<!-- Append 1 concise line per milestone as reached: (1) [Plan/Scope] at inception, (2) [Code] after implementation, (3) [Verified] after 03_verification_and_handover.md is initialized and verified. -->
- `[YYYY-MM-DD HH:mm] [Plan/Scope]` Initialized analysis & finalized technical approach.
- `[YYYY-MM-DD HH:mm] [Code]` Files: `path/to/file1.ext`, `path/to/file2.ext` | Concise summary of final code changes.
- `[YYYY-MM-DD HH:mm] [Verified]` Final verdict: `[READY / PASS (Y/Y PASS, 0 FAIL, N N/A) | READY — WITH APPROVED EXCEPTIONS (Y/Y PASS, 0 FAIL, N N/A | Gate: WAIVED) | IN PROGRESS / NOT READY (X/Y PASS, Z FAIL, N N/A)]` | Full living runbook, matrix & proof tracked in `03_verification_and_handover.md`.

## 7. Delta Plan — Feedback Round X (Optional - Used for QA Re-opens & Synced Feedback)
- **Feedback Items Evaluated**:
  - Item 1: `comment_<id>` (Author: `<name>`, Bucket: `[Defect in Scope | Proposed Scope Change | Precondition Mismatch | Question | Duplicate]`)
- **Ledger Artifacts**: `evidence/sync/feedback_ledger.json` | `evidence/sync/latest_sync_delta.json`
- **Root Cause & Defect Mechanism**: Concise explanation of the originating defect mechanism.
- **Targeted Delta Fix**:
  - File(s) to touch: `path/to/file.ext`
  - Surgical modification: <Exact function / lines to update>
- **Regression Blast Radius**: <Adjacent components or dependent paths potentially affected>
- **Delta Engineering Estimate (ET)**: `<X>h` (Technical Analysis + Fix Implementation + Retest & Regression Sweep)
- **Required Gates to Re-run**: `[Gate 2 Code Review (if DEEP/CRITICAL) | Tier 1 Compilation & Linter | Scoped Retests | Tier 2 Remote Receipt]`
- **User Approval Status**: `[Pending User Approval | Approved by User]`
