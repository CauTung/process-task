# Analysis & Estimation: [<TASK_ID>] <Task Title>
<!-- Strip HTML comments when generating. Keep concise & non-repetitive; <= 1 screen for FAST. Always keep backticked `path/to/file.ext` in Sections 1-3 for audit_blast_radius.py. -->

- **Execution Profile**: [FAST | BUILD | DEEP | CRITICAL]
- **Verification Floor**: [Basic | Standard | Full | Strict]
- **Plan Review Gate (Gate 1)**: [NOT RUN | PASS (Self-Audited — DEEP) | PASS (Audited by Subagent — CRITICAL) | N/A (FAST/BUILD)]
- **Expected Branch**: `<TASK_ID>`
- **Base Branch**: `<master/main>`
- **Deployment Archetype**: [Archetype A (Direct Preview Push) | Archetype B (PR-Gated CI/CD Staging)]

## 1. Requirement Analysis & Impacted Areas
- **Summary Analysis**: Concise technical root cause and verified live baseline.
- **Verified Technical Specs / Contracts**:
  - [Figma tokens/breakpoints, Schema/API fields, or State preconditions].
- **Cross-Task Collision Check** *(via `batch_search` only)*:
  - `path/to/file.ext`: [No collision | Touched in `TASK-X` — Gotcha: ...]
- **Config / i18n / Token Sources** *(Anti-Hardcoding)*: [Locale/schema/env/CSS-token files to reuse (include them in Affected Files below) | Mandatory/Brownfield exception: <reason>]
- **Affected Files / Components**:
  - `path/to/file1.ext` (Lines XX–YY): [Feature-scoped | Shared-Guarded] | Exact change summary.

## 2. Expected File Changes
<!-- List exact lines & surgical edits per file (avoid duplicating prose from Sec 1; skip full code dumps on FAST/BUILD). -->
- **`path/to/file1.ext`** (Lines XX–YY): [Precise logic/template/style change]
- **`path/to/file2.ext`** `[NEW]`: [Concise responsibility & key guards]

## 3. Solution & Technical Approach
- **Selected Approach**: Concise architecture / control flow and why it fits with minimal blast radius.
- **Trade-offs & Alternatives**: Brief rejected option (omit if straightforward).

## 4. Risk Assessment & Live Behavior Check
- **Scope Discipline & Pre-existing Defects**: [None | Pre-existing defect on live: <Desc> -> Out of scope].
- **Staff Invariants & Failure Boundaries** *(Include ONLY for `DEEP`/`CRITICAL` stateful/auth/async flows; omit for simple UI)*:
  - State Machine / Fail-Closed | Concurrency & Idempotency | Hidden System Bounds (script order, capture, race guards).
- **Technical Risks & Mitigation**: Direct edge cases and local/remote verification guard.

## 5. Estimation (ET) & Verification Probe Plan
- **Approved / Contractual Budget**: X.Xh (or N/A) | **Dev ET**: Y.Yh | **Variance**: [On track / +/- Z.Zh]
- **Breakdown** *(English, zero emojis, hours ONLY on the 3 main headings)*:
  - Technical Investigation & Solution Analysis: X.Xh
    - <Concise summary>
  - Implementation: X.Xh
    - <Concise summary>
  - Dev Self-Test: X.Xh
    - <Concise summary>
- **Clarifying Questions & Assumptions** *(Omit section if 100% clear; check codebase/live/User Admin first)*:
  - `[Blocking | Non-blocking]` <Question>? — Assumed: <Default>.
- **Test Data Hygiene & Client Preconditions**:
  - Test data cleanup: [Confirmed / N/A] | Action required from client: [None / <Summary>].

### Verification & Probe Plan
- **`AC`/`BA`/`QA`/`UX` Probes**: Map `01` IDs concisely to `pt.py check-ui` / `ux_flow_*.js` / `check-perf` / `check-api` / unit tests (covering edge/boundary/negative + `375px`/`1440px`).
- **Tier 1 (Local)**: `pt.py check-local <TASK_ID> [--repo <dir>]`
- **Tier 2 (Remote)**: `<Preview Theme ID / Staging URL / N/A>`
- **Gate 2 (Code Review)**: [Subagent (`CRITICAL`) | Machine Self-Audit (`DEEP`) | Lightweight Self-Audit (`BUILD`) | N/A (`FAST`)]

## 6. Changelog & Evidence (Milestone-Only)
- `[YYYY-MM-DD HH:mm] [Plan/Scope]` Initialized analysis & finalized technical approach.
- `[YYYY-MM-DD HH:mm] [Code]` Files: `path/to/file1.ext` | Concise summary of final code changes.
- `[YYYY-MM-DD HH:mm] [Verified]` Final verdict: `<VERDICT>` | Tracked in `03_verification_and_handover.md`.

## 7. Delta Plan — Feedback Round X (Optional - QA Re-opens & Synced Feedback)
- **Feedback Items & Root Cause**: `comment_<id>` (`<Bucket>`) | Concise originating defect mechanism.
- **Targeted Delta Fix & Regression Scope**: `path/to/file.ext` (lines) | Surgical patch & adjacent components.
- **Delta ET & Gates**: `<X>h` | `[Tier 1 | Scoped Retest | Tier 2 | Gate 2]` | **Approval**: `[Pending | Approved]`.
