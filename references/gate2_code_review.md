# Gate 2: Code Review (Post-Implementation)

Part of the Two-Gate protocol referenced by [`SKILL.md`](../SKILL.md) (do not load index `two_gate_review.md` separately).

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
8. **Contextual Siblings, Side-Effects & Convention Mirroring** (per [`references/code_hygiene_conventions.md`](code_hygiene_conventions.md)): Confirm DOM/state updates do not corrupt adjacent sibling nodes or leak unescaped tags; confirm every anti-hardcoding `WARN` emitted by `audit_diff_quality.py` in `pt.py check-local` is either resolved or explicitly justified (never ignored silently); and confirm zero fabricated default fallbacks and 100% adherence to the surrounding module's native dialect and naming conventions.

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
