# Systematic Debugging Protocol

Part of the Two-Gate protocol referenced by [`SKILL.md`](../SKILL.md) (do not load index `two_gate_review.md` separately).

## 4. Systematic Debugging Protocol (Diagnosis + Execution Loop)

### Part A — Diagnosis (Pre-Approval Investigation)
1. **Reproduction & Preconditions**: Verify Preconditions First (asset receipt + data state), then reproduce expected vs actual behavior; if non-reproducible locally, document the gap explicitly rather than guessing.
2. **Backward State Tracing**: Trace invalid state backward through callers and component boundaries to isolate the single originating root cause.
3. **Falsifiable Hypothesis & Minimal Repro**: Formulate ONE falsifiable hypothesis with evidence; preserve or write a minimal reproduction check before proposing the fix in `02`.

### Part B — Execution Loop (Post-Approval Verify-Fix Loop)
- **`FAST` Tasks Exemption**: Single before/after check (1 line, no ledger row unless Attempt 1 fails; breaker and checkpoint rules apply from first failure).
1. **AC-Aligned Probe (Red before Green)**: Prioritize `repo-browser-session` first for UI/visual bugs (`.browser/bin/chrome.sh` + `pt.py check-ui [--snapshot --annotate]` or `run-cdp-check.mjs --snapshot --diff-snapshot --assert-actionable`; fall back to `chrome-devtools-mcp` / `/browser` only if unavailable), or fastest deterministic script/unit test for logic/API. Ensure probe was seen failing (or feature absence confirmed) before Attempt 1.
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
