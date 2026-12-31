# Gate 1: Risk Profiling & Plan Review

Part of the Two-Gate protocol referenced by [`SKILL.md`](../SKILL.md) (do not load index `two_gate_review.md` separately).

## 1. Task Risk Profiling & Mid-Flight Escalation

| Profile | Characteristics | Model / Effort | Verification Floor | Review Gates Required |
| :--- | :--- | :--- | :--- | :--- |
| **`FAST`** | Bounded copy/text edits, minor CSS/styling tweak, documentation, links (including on Checkout/Cart/Payment UI), zero behavior, state, or contract change. | Efficient / Low | Basic (<= 1 screen docs) | No Subagent Review (`N/A`) |
| **`BUILD`** | Standard bounded feature, UI/form fix, newsletter/CRM marketing opt-in, CRM contact sync (`accepts_marketing`), analytics/tracking, or swapping a known non-transactional helper/endpoint (even inside Checkout/Cart/Order-Confirmation UI when money calculations, payment transactions, AuthN/AuthZ, order/inventory state, and DB schema are untouched). | General / Medium | Standard (focused blast radius, `batch_search` cross-task check) | Gate 1: `N/A` \| **Gate 2: Lightweight Adversarial Self-Audit** (full-file re-read + 8-Point Audit in [`gate2_code_review.md`](gate2_code_review.md) + wrapper-default check + >=2 negative probes) |
| **`DEEP`** | Multi-module logic/state refactor, XHR/`fetch` wrappers, async race conditions, unfamiliar cross-module behavior, performance/leak bottleneck, shared base layout/config side-effects, or unexplained failure. | Strong / High | Full (`batch_search` collision scan, caller audit) | **Gate 1 (Structured Machine Self-Audit; Subagent on-demand)** + **Gate 2 (Structured Machine Self-Audit; Subagent on-demand)** + **Systematic Debugging** |
| **`CRITICAL`** | **Mechanism-based only (never by folder/page name alone):** modifies logic for (1) **Money & Payment Execution** (price/tax/shipping/discount/total calculation, payment capture/refund/webhook signing or transaction state), (2) **AuthN/AuthZ & Security** (login/session/token minting, SSO, RBAC/IDOR checks, secrets handling, XSS/injection sinks — *NOT* passing existing shopper `email`/`phone` or preserving existing CSRF headers), (3) **Irreversible Transactional/Data Mutations** (order placement/status/refund, inventory transitions, ERP order/financial write sync, destructive/locking DB migrations — *NOT* marketing/newsletter preference flags), or (4) **Breaking Public API / External Contracts**. | Strong / High or XHigh | Strict (full blast radius and regression audit) | **Gate 1 (Mandatory Subagent Plan Review)** + **Gate 2 (Mandatory Subagent Code Review)** |
| **`EPIC`** | Multi-repo, multi-domain, new DB tables + 3rd-party integration, ≥ 3 new screens, or ET > 40h. Satisfies ≥ 2/5 triggers. | Strong / XHigh | **Decomposition-first**: Mini Architecture Probe → Sub-task breakdown (each ≤ 24h, single-repo scope) → Each sub-task inherits own profile (`BUILD`/`DEEP`/`CRITICAL`) and runs its own Gate 1/Gate 2 per that profile. Parent `03` aggregates all sub-task verdicts via AND logic. | **Decomposition Gate (User Approval)** before sub-task scaffold. Per-sub-task gates per inherited profile. |

### Mid-Flight Profile Escalation Rule (CRITICAL GUARD)
If at any point during investigation, coding, or testing, a task triaged as `FAST`, `BUILD`, or `DEEP` expands into:
1. **Triggers**: (a) Modifying logic for money/pricing/discount calculation, payment execution/webhooks, AuthN/AuthZ/RBAC/secrets, transactional order/inventory state mutations, or destructive/locking DB migrations (`CRITICAL`), (b) Breaking public API contracts or shared cross-system schemas (`CRITICAL`), or (c) Shared layout/config, global `XHR`/`fetch` hooks, or multi-module state edits introducing cross-page side-effects (`DEEP`). *(Non-Trigger: UI visibility, copy, styling, newsletter/CRM marketing sync, pass-through email/CSRF preservation, or analytics edits inside Checkout/Cart/Payment pages stay `FAST`/`BUILD` unless they touch the logic above.)*
2. **Mandatory Action**:
   - **IMMEDIATELY PAUSE CODING**: Preserve existing working diff as-is (do NOT revert work in progress; write zero additional code).
   - Escalate profile to `CRITICAL` (for trigger a/b) or `DEEP` (for trigger c).
   - Expand File `02` concisely (`batch_search` collision scan + blast radius audit, referencing current diff).
   - Execute **Gate 1 Plan Review** (`CRITICAL`: Subagent; `DEEP`: Machine Self-Audit).
   - Present current diff, escalated scope, blast radius, and revised ET to the user for **explicit re-approval** before resuming code modifications.

---

## 2. Gate 1: Plan Review (Before User Approval)

- **`CRITICAL` tasks (or on explicit user request)**: Invoke independent Subagent (`Strict Tech Lead / Architect Reviewer`, `Model: inherit`) under **Strict No-Priming** (pass **`00_*_ticket.md` / original ticket ask & approved ET**, `01_requirement.md`, `02_analysis_and_estimation.md`, and `tasks/CONSTRAINTS.md` — zero leading self-assurances). Proactively suggest `/boost` to the user to leverage DeepInvestigator to pressure-test assumptions and identify edge cases prior to code modification.
- **Scope-Creep Reject Mandate**: Gate 1 MUST verify that `02` stays strictly bounded to what `00_*_ticket.md` asks and proportional to the approved ET. If `02` proposes modifying unrelated neighboring flows/steps for pre-existing bugs outside the ticket ask, flag `NEEDS FIX: Unapproved Scope Creep` and instruct moving those items to `Out of Scope / Pre-Existing Defects (Protocol C)`. Do **not** demand fixes to untouched files unless a change in scope breaks their contract.
- **`DEEP` tasks**: Execute **Structured Machine Self-Audit** against the 5-point mandate below, citing concrete machine checks in `02`.

### 5-Point Deep Plan Audit Mandate (Subagent & Self-Audit)
1. **Callers & Contract Check**: Inspect callers (`grep`, `view_file`) invoking the affected components/functions to confirm zero type errors, broken props, or layout collapses elsewhere.
2. **Schema, Payload & Config-Source Verification**: Cross-reference models, database schemas, or sample API payloads to verify assumed data fields exist (anti-guessing), and confirm new copy/thresholds/URLs/design tokens map to real config/locale/schema/token files included in `02` Affected Files (or explicitly documented as mandatory/Brownfield exceptions).
3. **Past Gotchas Cross-Check**: Inspect `tasks/CONSTRAINTS.md` and `tasks/*/02_*.md` to prevent regressing prior fixes.
4. **Blast Radius Optimization**: Challenge whether the change can be achieved with a smaller diff or scoped helper without altering shared base templates.
5. **Multi-Persona Criteria Audit (Anti-Happy-Path Gate)**: Verify `01` covers task-relevant BA, Adversarial QA, and End-User criteria. If only developer happy-path scenarios exist, return `NEEDS FIX: Superficial Acceptance Criteria` and specify missing edge cases.

### Staff-Level Reasoning Protocol (Mandatory for `DEEP` / `CRITICAL` / Multi-Repo Tasks)
Before locking an implementation plan on complex, multi-repo, or stateful domains, explicitly resolve these 3 dimensions in `02_analysis_and_estimation.md`:

1. **Source-of-Truth & Cross-Env Drift Audit**:
   - Establish the workspace's **Truth Hierarchy** (approved feature/ADR docs > newest code > historical/superseded docs). Check whether newer ADRs supersede legacy terms or architecture diagrams before trusting a spec.
   - Audit **Out-of-Git & Staging-vs-Prod Parity**: verify external runtime surfaces (GTM/Analytics containers, CMS/Admin Script Managers, IAM/roles, feature flags, seed data) and unmerged staging branches so a staging pass cannot mask a production contract mismatch.
2. **4 Non-Negotiable Invariant Pillars**:
   - **State Machine & Sentinel/Failure Boundaries**: Explicitly separate expected domain states (e.g. `404` guest/not-found) from transient faults (`5xx`/timeout/network error) and legacy sentinel values (`"0"`, `""`, `undefined`). Specify which paths MUST **fail-closed**.
   - **Concurrency, Lock Ordering & Idempotency**: When mutations touch shared inventory, bookings, quotas, or orders, define deterministic lock ordering (prevent deadlocks), optimistic-lock guards (`409` on stale state), and idempotency across simultaneous requests, double-clicks, page reloads (`F5`), and webhook retries (`pt.py check-api --race-once`).
   - **AuthZ & Ownership Matrix**: Specify expected behavior across `Unauthenticated (401)`, `Wrong Role (403 pre-validation)`, `Foreign Owner / Cross-Tenant (404/403 IDOR, non-leaking)`, and hierarchical permission levels (`pt.py check-api --auth-matrix`).
   - **Hidden System Bounds**: Check implicit third-party API pagination caps (e.g. `limit=10`), UTC storage vs local business-day/timezone cutoffs (midnight boundaries), and DOM event bubbling traps (`stopPropagation` requiring capture listeners).
3. **3-Tier Certification Ladder (Never Conflate Levels)**:
   - **Tier 1 (Static/Unit)**: `typecheck` + `lint` + `build` + unit tests. *Does NOT prove runtime boot or ESM/SSR context integrity.*
   - **Tier 2 (Real-Process Runtime Smoke)**: Boot the actual server/container/entrypoint and verify real HTTP/DB/auth behavior.
   - **Tier 3 (Design-Oracle Parity & Boundary Breakpoints)**: When an approved design prototype/Storybook/Figma exists, verify computed CSS tokens (`--oracle-url`) and adjacent media-query boundary widths (`--breakpoints 640,641,900,901,1100,1101`) — passing "no overflow" on 390/1440px alone does NOT certify visual parity.

### Output, Context Economy & No-Loop Re-Review Rule
- Status cycle: `NOT RUN` → `IN PROGRESS` → `NEEDS FIX` → `PASS (Audited by Subagent — CRITICAL)` | `PASS (Self-Audited with Machine Trace — DEEP)` (or `BLOCKED — No Subagent Support`).
- Every critique MUST cite **exact file path, line number, and failure scenario**.
- **No-Loop Re-Review & Scope Filter**: Read targeted line ranges (`<=150` lines) and use `batch_search` for sibling collisions. When Gate 1 returns `NEEDS FIX`, verify every finding technically against code/constraints: address valid *in-scope* findings in `01`/`02` in one clean pass, push back with evidence on mistaken items, and log *out-of-scope / pre-existing* suggestions in `Protocol C` rather than expanding `Affected Files`. Do **not** re-invoke the Gate 1 subagent for wording/detail adjustments — re-invoke only if the core architecture changed or a Critical security/data-loss flaw required a full redesign.
- For `CRITICAL` when subagents are unavailable: Record `BLOCKED — No Subagent Support` alongside the machine self-audit trace and pause for explicit user override approval.

---
