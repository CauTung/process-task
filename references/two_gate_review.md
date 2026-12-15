# Two-Gate Independent Review & Systematic Debugging Protocol

This reference defines the specialized review checklists, subagent contracts, and systematic debugging procedures referenced by [`SKILL.md`](../SKILL.md).

---

## 1. Task Risk Profiling & Mid-Flight Escalation

| Profile | Characteristics | Model / Effort | Verification Floor | Review Gates Required |
| :--- | :--- | :--- | :--- | :--- |
| **`FAST`** | Bounded copy/text edits, minor CSS/styling tweak, documentation, links (including on Checkout/Cart/Payment UI), zero behavior, state, or contract change. | Efficient / Low | Basic (<= 1 screen docs) | No Subagent Review (`N/A`) |
| **`BUILD`** | Standard bounded feature, UI/form fix, newsletter/CRM marketing opt-in, CRM contact sync (`accepts_marketing`), analytics/tracking, or swapping a known non-transactional helper/endpoint (even inside Checkout/Cart/Order-Confirmation UI when money calculations, payment transactions, AuthN/AuthZ, order/inventory state, and DB schema are untouched). | General / Medium | Standard (focused blast radius, `batch_search` cross-task check) | Gate 1: `N/A` \| **Gate 2: Lightweight Adversarial Self-Audit** (full-file re-read + 8-Point Audit below + wrapper-default check + >=2 negative probes) |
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
2. **Schema & Payload Verification**: Cross-reference models, database schemas, or sample API payloads to verify assumed data fields exist (anti-guessing).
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

## 3. Gate 2: Code Review (Post-Implementation)

Triggered once code implementation is complete on `<TASK_ID>`:
- **`BUILD` tasks**: Executed via **Lightweight Adversarial Self-Audit** directly by the Main Agent (zero subagent cost, mandatory before finalizing `03`):
  1. Re-read the full modified and newly created files (`read_file` + `git status --porcelain`, never rely on `git diff` alone).
  2. Audit modified/new code against the **8-Point Deep Code Quality & Security Audit Mandate** below (Security/AuthZ/sinks, infinite loops/N+1/unbounded queries, resource cleanup, swallowed errors/transactions, behavior-first scoped tests).
  3. Verify actual runtime behavior/defaults of any framework or library wrappers invoked (caching visibility, middleware, escaping, retries, timeouts, serialization — never assume passed options aren't overridden).
  4. Execute at least **2–3 adversarial/negative probes** matching the task surface (e.g., type-confused inputs, malformed/boundary encodings, auth/cache leaks, cross-layer normalization mismatches, or sibling UI regressions) with fresh receipts.
  5. Record as `PASS (Lightweight Self-Audit — BUILD)` in `03` Section 2.
- **`DEEP` tasks**: Executed via **Structured Machine Self-Audit** directly by the Main Agent against the 8-Point Audit Mandate below to maximize speed and conserve token budget.
- **`CRITICAL` tasks (or on explicit user request)**: Mandatory independent Subagent review under **Strict No-Priming** (`TypeName: "self"`, `Role: "Code Reviewer"`, `Model: "inherit"`) using the working-tree inspection contract and 8-Point Audit Mandate below.

> [!WARNING]
> **Anti-Blindspot Iron Law: Never Rely on `git diff` Alone**
> Raw `git diff` is frequently incomplete or misleading because:
> 1. It completely hides new untracked files (check `git status --porcelain`).
> 2. It strips out the surrounding class/function architecture and lifecycle context.
> 3. It cannot prove that code compiles, types pass, or edge cases run cleanly.
> **Mandatory Review Scope**: Always pair revision diffs with `git status --porcelain`, `read_file` on surrounding code, and raw machine receipts from `pt.py check-local`.

### Subagent Invocation & Working Tree Inspection (Strict No-Priming — CRITICAL)
- **Role**: `Strict Code Reviewer / Auditor` (`Model: inherit`, read-only tools: `read_file`, `batch_search`, `run_command` read-only).
- Provide ONLY `00_*_ticket.md` (original ticket ask), `01_requirement.md`, **Approved File Allowlist** & verified contracts from `02` Sec 1–2, and the **complete working context**:
  - `git status --porcelain` + `read_file` for all untracked files.
  - `git diff origin/<base_branch>` (or `git diff origin/<base_branch>...HEAD` + `git diff HEAD` if commits exist).
  - Machine outputs from `pt.py check-local` (Build, Type-Check, Lint, Scoped Tests, Blast Radius).
  - Output required from reviewer: `Strengths`, `Issues` grouped into `Critical (Blocker)` / `Important (Quality Blocker)` / `Minor (Suggestion)` using `File:line | What's wrong | Why it matters | How to fix` (write "None found" for empty tiers — never fabricate), and final `Verdict: PASS | WITH FIXES | REJECTED`.
  - **File Allowlist Lock**: Reviewer (and Debugger) subagents MUST NOT demand refactoring or bug-fixing in files outside the user-approved `02` allowlist unless the diff directly introduces a build/type/caller break there — if that happens, Main Agent pauses for explicit user approval before modifying extra files.
  - **Non-Interactive Tool Guard**: NEVER run bare `npx <pkg>` inside subagents or automated checks when `node_modules` may be absent (interactive `Ok to proceed?` prompts hang forever). Always use `npx --no-install <pkg>` or check `[ -x node_modules/.bin/<pkg> ]` first.
  - **agy-fast Brief**: Always instruct subagents to use `mcp_agy-fast_fast_*` when mounted (otherwise `node ~/.gemini/config/plugins/agy-fast/dist/mcp-server.mjs --cli ...`), `quick_outline` for large files, and ranged `read_file` (`<=200` lines).
  - *Never pass the author's trial-and-error notes or self-justifications.*

### 8-Point Deep Code Quality & Security Audit Mandate
1. Inspect **full surrounding file context** (`view_file`) around modified lines.
2. Audit hidden pitfalls: memory leaks, unmounted async callbacks, event listener cleanups, null-safety, array bounds, CSS leakage, **silent exception swallowing (`catch {}`), atomic DB transactions for multi-step writes**, and public contract preservation.
3. **Security & AuthZ Sinks Audit**: Verify server-side AuthN/AuthZ/IDOR checks, parameterized queries (no SQLi/NoSQLi), output escaping (no raw XSS sinks), SSRF/mass-assignment/path-traversal guards, and zero leaked secrets/PII (applies to `BUILD`/`DEEP` as well as `CRITICAL`).
4. **Loops, Complexity & Query Performance Audit**: Verify termination bounds on loops/recursion and reactive hooks (`useEffect`/`watch`, no infinite loop/re-render), zero N+1 DB queries or sequential API calls inside loops, no nested `O(n^2)` over unbounded datasets, and pagination/`LIMIT` on list queries.
5. Verify 100% delivery of every criterion in `01_requirement.md`.
6. **Regression Audit on Delta Fixes (Round 2+)**: Confirm patches do not regress previously passing ACs.
7. **Intermediate State Transition Verification**: Confirm option/swatch clicks, dropdown toggles, and multi-step transitions handle intermediate states cleanly without throwing exceptions.
8. **Contextual Siblings, Side-Effects & Convention Mirroring** (per [`references/code_hygiene_conventions.md`](code_hygiene_conventions.md)): Confirm DOM/state updates do not corrupt adjacent sibling nodes or leak unescaped tags, and confirm zero hardcoded copy/thresholds/magic numbers, zero fabricated default fallbacks, and 100% adherence to the surrounding module's native dialect and naming conventions.

### Finding & Sign-Off Protocol
1. **Severity Tiers**:
   - 🔴 **Critical (Hard Blocker)**: Logic bugs, data loss, security/auth flaws, crashes, or AC regressions -> blocks `PASS`.
   - 🟡 **Important (Quality Blocker)**: Missing null/edge guards, missing error handlers, architecture fragility -> blocks `PASS`.
   - 🟢 **Minor (Non-Blocking)**: Style/naming nitpicks, micro-optimizations -> recorded as suggestions; does NOT block `PASS`.
   - ⚪ **Out-of-Scope / Pre-Existing (Non-Blocking — DO NOT FIX)**: Pre-existing bugs or improvements noticed in neighboring flows/files outside `00_*_ticket.md` and the `02` allowlist -> Main Agent logs under `Protocol C` (`03` Sec 1.4) and **never** treats them as `Important`/`Critical` blockers.
2. **4-Field Finding Format (Anti-Vague Feedback)**: Every issue MUST specify:
   - `File:line` | `What's wrong` | `Why it matters` | `How to fix`.
3. **Verdict**: `Ready to merge / verify: YES` (`PASS`) | `WITH FIXES` (`NEEDS FIX`) | `NO` (`NEEDS FIX`).
4. **Legitimate Technical Push-Back**: If the Reviewer misunderstood platform constraints (Shopify Liquid limits, BigCommerce Stencil, Magento XML, or intentional design), the Primary Agent may push back citing concrete docs, machine proof, or test outputs for re-evaluation.
5. **Delta Fix Invalidation & Fallback**: Code edits in Round 2+ reset Gate 2 in `03` Sec 2 to `[ ] RE-CHECK NEEDED`. If subagents are unsupported, record `BLOCKED — No Subagent Support`, run self-audit citing at least one **Negative Machine Probe**, and await user waiver (`WAIVED (Approver: <User>, Rationale: <reason>, Limits: <scope>)`).

---

## 4. Systematic Debugging Protocol (Diagnosis + Execution Loop)

### Part A — Diagnosis (Pre-Approval Investigation)
1. **Reproduction & Preconditions**: Verify Preconditions First (asset receipt + data state), then reproduce expected vs actual behavior; if non-reproducible locally, document the gap explicitly rather than guessing.
2. **Backward State Tracing**: Trace invalid state backward through callers and component boundaries to isolate the single originating root cause.
3. **Falsifiable Hypothesis & Minimal Repro**: Formulate ONE falsifiable hypothesis with evidence; preserve or write a minimal reproduction check before proposing the fix in `02`.

### Part B — Execution Loop (Post-Approval Verify-Fix Loop)
- **`FAST` Tasks Exemption**: Single before/after check (1 line, no ledger row unless Attempt 1 fails; breaker and checkpoint rules apply from first failure).
1. **AC-Aligned Probe (Red before Green)**: Use browser inspection (`repo-browser-session` / `chrome-devtools-mcp` / `/browser`) for UI/visual bugs, or fastest deterministic script/unit test for logic/API. Ensure probe was seen failing (or feature absence confirmed) before Attempt 1.
2. **Re-Evaluation Checkpoints (Max attempts without forward progress)**:
   - **Build / TypeScript / Import**: `1`
   - **Logic / API / State**: `2`
   - **CSS / Visual / Responsive**: `3`
3. **File Checkpoints (`cp_<N>`) & Selective Rollback**:
   - Before Attempt `N`, copy target files outside the workspace to `~/.gemini/task-archive/<repo>/<TASK_DIR>/attempts/cp_<N>/` (NEVER copy source files into `tasks/<TASK_DIR>/` where search tools can confuse them with live code) and note any new files created.
   - *Forward Progress*: If Attempt `N` resolves a blocker to expose a downstream step, advance base to `cp_<N+1>`.
   - *No Progress / Wrong Hypothesis*: Restore ONLY modified files from `cp_<N>/` and delete newly created attempt files.
   - **STRICTLY FORBIDDEN**: `git restore .`, `git checkout .`, `git clean`, or `git checkout HEAD -- <file>` on uncommitted approved work.
4. **Precondition Guards (Before counting an attempt as FAILED)**: Confirm (a) build/hot-reload/CDN actually served the new code, and (b) edited file is the active source of truth in `02` (not a compiled artifact).
5. **Circuit Breaker & Escalation**:
   - Trips when attempts reach the step 2 limit without progress, or on repeating identical failures, erratic failures, regressions, or exhausted hypotheses.
   - **On Trip**:
     1. STOP editing code -> enter **Runtime Evidence Mode** (log inputs/payloads/state at boundaries; for Build/TS inspect `tsconfig`/imports/versions; redact secrets/PII; remove all temporary logs afterwards and verify via diff).
     2. Spawn **Fresh-Context Debugger** (Strict No-Priming) with ONLY original code, verbatim failure output, runtime evidence, and failed hypotheses list.
     3. Execute at most **ONE** evidence-backed attempt. If it fails or regresses, STOP, finalize the Attempt Ledger in `03` Sec 4.1, and report to the user (if subagents unsupported, prompt user to resume in a fresh chat).
