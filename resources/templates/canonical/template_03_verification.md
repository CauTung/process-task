# Verification & Handover: [<TASK_ID>] <Task Title>
<!-- Strip instructional HTML comments when generating the actual task file. Compact Mode (FAST): keep <= 60 lines total. Omit Section 1.4 when no blockers/exceptions exist, and omit Section 4.3 in Round 1. -->

- **Overall Verdict**: [VERDICT: READY / PASS (Y/Y PASS, 0 FAIL, N N/A) | VERDICT: READY — WITH APPROVED EXCEPTIONS (Y/Y PASS, 0 FAIL, N N/A | Gate: WAIVED) | VERDICT: PRE-CHECK PASS — LOCAL VERIFIED; AWAITING PR MERGE & CI/CD DEPLOY (Y/Y Local PASS | Remote Pending Deploy) | VERDICT: IN PROGRESS — PRE-CHECK PASS (Pending Remote Data/Sign-off) | VERDICT: READY — PENDING HUMAN CHECK (Y/Y Agent PASS, H Pending Human Check) | VERDICT: IN PROGRESS / NOT READY (X/Y PASS, Z FAIL) | VERDICT: BLOCKED (X/Y PASS, Z BLOCKED)]
- **Required Gates Summary**: See Section 2 below (Single Source of Truth for Gate 2, Tier 1 Local, and Tier 2 Remote)
- **Last Retest Round**: [Round 1 | Round 2 | Round 3]
- **Feedback Watermark**: [Initial Ticket Sync | Comment #<ID> / Sync <timestamp>]
- **Verification Environment**: [Remote Preview / Theme / Branch URL (list all regional stores if multi-store) | Staging URL | Local Dev Runtime | Sandbox]
- **Feature Branch**: `<expected_branch>` (Repo(s): `<repo_path(s)>`)

---

## 1. Environment Preconditions & Deployment Runbook
<!-- Record ONLY account alias, role, and retrieval method. NEVER write plaintext passwords, tokens, or secrets. Distinguish [Executed] from [Recipe]. -->

### 1.1 Target Environment & Test Preconditions
- **Environment URL**: `https://...` (e.g., Preview Theme ID `?preview_theme_id=...` or Staging URL)
- **Test Account Alias & Role**: Alias `<account_alias>`, Role `<role_name>` (Credentials retrieved from authorized project config/store; zero secrets in task file)
- **Precondition Data**: Product SKU with inventory > 0, customer tags, or specific store context
- **Direct Test Links**:
  - Main Test URL: `https://...`
  - Secondary / Edge Case URL: `https://...`

### 1.2 Deployment / Sync Runbook (Sequential Steps to Activate Code)
1. **Asset Compilation**: `npm run build` (or project build command from `AGENTS.md`)
2. **Remote Synchronization / Upload**: Execute deployment/upload command per `AGENTS.md` and `tasks/CONSTRAINTS.md`.
3. **Runtime Configuration & Admin Activation** (if applicable): Configure settings, script tags, or app blocks as mandated by ticket.
4. **Cache Invalidation & Receipt Verification**: Inspect network headers (`cf-cache-status`, `age`, asset timestamps) to verify new assets are actively delivered.

### 1.3 Client Preconditions & Admin Setup (if applicable)
- **Action Required from Client (Data/Configuration requiring Client Setup)**:
  - *Item requiring client setup*: `<None | Metafield, 3rd-party App config, webhook URL, sample products...>`
  - *Admin page URL*: `<Direct URL to admin configuration page>`
  - *Standard sample data*: `<JSON schema or verified sample value>`
  - *Technical rationale*: `<Why the system requires this data for the feature to function>`

### 1.4 Field Operations & Exception Log (Include ONLY when blockers, pre-existing bugs, or spec discrepancies occur; omit if all are None)
- **Blocker Escalation (3rd-Party / Human Blocker)**:
  - *Blocker Source*: `[None | Blocked by: 3rd-Party App / Awaiting Client Permission / API Outage]`
  - *Technical Evidence*: `<cURL error log, HTTP status code, or screenshot link>`
  - *Action Required to Unblock*: `<Who needs to do what to unblock>`
  - *Parallel Workstream*: `<Other module/task that can proceed in the interim>`
- **Pre-existing Defects & Scope Boundary**:
  - *External Defect Description*: `<None | What bug, where it occurs>`
  - *Baseline Proof*: `<Log/Screenshot proving defect pre-existed on commit HEAD~1 or Production>`
  - *Recommendation*: `<Advise PM to open a separate ticket to preserve task Blast Radius>`
- **Spec / Design Discrepancy Note**:
  - *Discrepancy / Infeasibility Point*: `<None | Description of unreasonable/broken point>`
  - *Empirical Evidence*: `<Machine error log, actual API response, or measurement results>`
  - *Proposed Resolution*: `<More optimal alternative solution>`

---

## 2. Required Quality & Review Gates
<!-- Mark inapplicable gates N/A (with reason). For web apps/themes, unpushed local code is BLOCKED (Awaiting Deploy), NEVER N/A. Format waivers as WAIVED (Approver: <name>, Rationale: <reason>, Limits: <scope>). -->

- [ ] **Gate 2: Code Review**: [PASS (Audited by Subagent — CRITICAL) | PASS (Machine Self-Audit — DEEP) | WAIVED (with approver & rationale) | BLOCKED (No Subagent) | RE-CHECK NEEDED | NOT RUN | N/A (FAST/BUILD)]
  - *Auditor*: [Tech Lead Subagent (CRITICAL) | Machine Self-Audit (DEEP) | N/A]
  - *Scope Inspected*: Full surrounding context + git status --porcelain + revision diff + verification-loop receipts
  - *Status Note*: [Audit clean, zero regressions / WAIVED: User approved override with rationale]
- [ ] **Tier 1: Done Local Quality Gates**: [PASS | FAILED | RE-CHECK NEEDED | NOT RUN]
  - *Compilation & Type-Check*: [PASS (zero errors) | FAILED | N/A (with reason)]
  - *Linter / Code Style*: [PASS | FAILED | N/A (with reason)]
  - *Scoped Automated Tests*: [PASS (X passed, 0 failed) | N/A (with reason)]
  - *Debug Residue Check*: [PASS (temporary logging/probes removed, verified via diff) | FAILED | N/A (no Runtime Evidence Mode used)]
  - *Blast Radius Local Audit*: [PASS (only scoped feature files touched) | FAILED]
- [ ] **Tier 2: Done Remote Quality Gates**: [PASS | FAILED | BLOCKED (Awaiting Deploy) | WAIVED | RE-CHECK NEEDED | N/A (Genuinely local-only tool with zero remote host)]
  - *Remote Build Receipt*: [PASS (fresh asset timestamps confirmed) | FAILED | N/A]
  - *Remote Staging / Preview Verification*: [PASS | FAILED | BLOCKED | WAIVED | N/A]

---

## 3. Living Acceptance Verification Matrix (3 Perspectives)
<!-- Save UI screenshots strictly in evidence/screenshots/r<round>_<ac_id>_<viewport>.png (never in images/). Require raw machine proof for PASS.
AESTHETIC & PROPORTIONAL MANDATE: For UI tasks, boolean DOM existence (element.exists) alone is rejected. Proof must verify aspect ratio integrity (no squished media), flow resilience (no awkward orphaned button/pill wraps across 360px–430px), typography scale, and zero layout shift.
ANTI-CARGO-CULT: BA = Commercial outcome & data coherence; QA = Destructive breakdown & boundary hunting; UX = Human perception & visual polish. Ensure Protocol F (Discerning Stakeholder Sanity Gate) is fully confirmed before sign-off.
For non-UI tasks (Data/CSV Migration, Backend API, CWV Performance), use the same Section 3 structure with API/Job/Before-vs-After Lighthouse receipts. For multi-store tasks (AU/NZ/SG/US), verify each target store individually. -->

### 3.1 Business Analyst (BA) & Business Rules Perspective
- [ ] **AC 1 [<Explicit ticket AC from QA>]**: [PASS | FAILED | BLOCKED | NOT RUN | RE-CHECK NEEDED | Needs Human Check]  
  - *Target Surface / Input*: [Desktop 1440px & Mobile 375px | Store/Region | API Endpoint | Matrixify Job / Sitemap URL]
  - *Tested Build / Commit*: `<commit_hash_or_build_id>`
  - *Evidence*: `[r1_ac1](evidence/screenshots/r1_ac1_desktop_1440.png)` (Screenshot, Network/API payload, Before/After table, or Console log)
  - *Observation*: Concise description of observed runtime behavior.
- [ ] **BA 1 [<Task-Relevant Business / Boundary / State Rule>]**: [PASS | FAILED | BLOCKED | NOT RUN | RE-CHECK NEEDED | Needs Human Check]  
  - *Tested Build / Commit*: `<commit_hash_or_build_id>`
  - *Evidence*: `<boundary proof / state trace / error recovery check>`
  - *Observation*: Concise description of observed runtime behavior.

### 3.2 Adversarial QA & Destructive Perspective (Negative, Edge & Side-Effects)
- [ ] **QA 1 [<Task-Relevant Negative / Boundary / Viewport / Multi-Store / Concurrency Check>]**: [PASS | FAILED | BLOCKED | NOT RUN | RE-CHECK NEEDED | Needs Human Check]  
  - *Tested Build / Commit*: `<commit_hash_or_build_id>`
  - *Evidence*: `<Malformed payload trace / 375px & 1440px screenshot / multi-store receipt / concurrency trace>`
  - *Observation*: Concise description of observed runtime behavior.
- [ ] **QA 2 [<Task-Relevant Intermediate State / Contextual Sibling / Blast-Radius Check>]**: [PASS | FAILED | BLOCKED | NOT RUN | RE-CHECK NEEDED | Needs Human Check]  
  - *Tested Build / Commit*: `<commit_hash_or_build_id>`
  - *Evidence*: `<Multi-state click trace / sibling DOM textContent & innerHTML inspect>`
  - *Observation*: Intermediate states and adjacent sibling nodes verified intact with zero layout regression or unescaped markup.

### 3.3 End-User & Consumer Ergonomics Perspective (UX & Resilience)
- [ ] **UX 1 [<Task-Relevant Feedback / Input / F5 Reload / Touch Ergonomics>]**: [PASS | FAILED | BLOCKED | NOT RUN | RE-CHECK NEEDED | Needs Human Check | N/A (with reason)]  
  - *Tested Build / Commit*: `<commit_hash_or_build_id>`
  - *Evidence*: `<Screenshot / DOM attribute audit / F5 reload trace>`
  - *Observation*: Concise description of observed runtime behavior.

---

## 4. Retest & Regression Sweep History (Anti-Bloat Compaction Rule)
<!-- Never create 04_*.md, 05_*.md, or 00_baseline_*.md. Compact older round narratives into 1 summary line each while preserving valid Section 3 evidence. Omit Section 4.3 in Round 1. -->

### 4.1 Attempt Ledger (Verify-Fix Loop)
| Attempt | Bug Type | Hypothesis | Target Files | Probe Result | Reverted? | Notes / Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 0 (baseline) | Logic | N/A (pre-fix probe) | N/A | FAIL (expected RED) | N/A | Probe tier 1/2/3; evidence in `evidence/probes/` |
| 1 | Logic | <hypothesis> | `path/to/file` | PASS / FAIL | Y (cp_1) / N | <notes> |

### 4.2 Historical Rounds (Narrative Compacted)
- `[YYYY-MM-DD HH:mm] Round 1`: Initial verification — 18/20 Applicable PASS, 2 defects identified (AC 2, QA 1). Untouched passing AC evidence preserved in Section 3.

### 4.3 Latest Retest & Regression Sweep (Include ONLY in Round 2+)
- **Date**: YYYY-MM-DD HH:mm
- **Feedback Ledger Checkpoint**:
  - Addressed Items: `[comment_<id> (Author: <name>, Bucket: <bucket>) -> linked to criteria [AC X, QA Y]]`
  - Unaddressed Items Still Pending (if any): `[comment_<id2> (e.g. Blocked on user clarification)]`
  - Ledger Artifact: `evidence/sync/feedback_ledger.json`
- **Files Modified in Delta Fix**: `path/to/file1.ext`, `path/to/file2.ext`
- **Reviewed / Tested Revision or Diff Fingerprint**: `<commit_hash>` | `<base_commit + sha256(working_diff + untracked_files)>` | `<deterministic_build_id>`
- **Regression Blast Radius Analysis**:
  - Delta fix impacts: [AC 1, AC 3, QA 1]
  - Reset status of impacted items in Section 3 and affected Section 2 gates to: `[ ] RE-CHECK NEEDED`
- **Retest & Regression Sweep Observations**:
  - Defect Fix (QA 1): Re-tested on `<revision>` -> PASS (Evidence: `...`)
  - Regression Check (AC 1, AC 3): Re-tested on `<revision>` -> PASS
  - Gate Re-verification: Gate 2 / Tests / Remote Receipt re-verified -> PASS on `<revision>`
- **Updated Section 3 Criteria Summary**:
  - Applicable Criteria: Y total (Y PASS, 0 FAILED, 0 BLOCKED, 0 NOT RUN, 0 RE-CHECK NEEDED, H Needs Human Check)
  - Inapplicable Criteria: N N/A (with explicit rationale)
- **Required Gates Check**: Section 2 Applicable Gates [ALL PASS | WAIVED (with record) | RE-CHECK NEEDED]
- **Updated Overall Verdict**: [VERDICT: READY / PASS (Y/Y PASS, 0 FAIL, N N/A) | VERDICT: READY — WITH APPROVED EXCEPTIONS (Y/Y PASS, 0 FAIL, N N/A | Gate: WAIVED) | VERDICT: PRE-CHECK PASS — LOCAL VERIFIED; AWAITING PR MERGE & CI/CD DEPLOY | VERDICT: IN PROGRESS — PRE-CHECK PASS (Pending Remote Data/Sign-off) | VERDICT: READY — PENDING HUMAN CHECK | VERDICT: IN PROGRESS / NOT READY | VERDICT: BLOCKED]

---

## 5. QA & Stakeholder Handover Comment
<!-- MUTUALLY EXCLUSIVE: Render ONLY Option A (when Verdict is PRE-CHECK PASS awaiting PR merge/CI/CD deploy) OR Option B (ONLY when remote preview/staging is verified). NEVER render both Option A and Option B at the same time. Option B is STRICTLY BLOCKED while Verdict is PRE-CHECK PASS, IN PROGRESS, BLOCKED, or NOT READY. 
QA TESTING METHOD RULE: Option B MUST be non-technical and user-friendly. Never instruct QA to type dev code, execute JS snippets in console, or inspect raw network headers. Guide them using normal UI steps and visual browser extensions (e.g. Dataslayer / Datalayer Checker). -->

### Option A: PR / Tech Lead Handoff Block (Local Code Complete — Awaiting PR Merge & CI/CD Deploy)
- **PR Title**: `[<TASK_ID>] <Concise Task Title>`
- **Branch**: `<TASK_ID>` -> Base: `<base_branch>`
- **Local Verification Status**: Clean Build, Lint & Scoped Tests PASS (Tier 1 Verified)
- **Deployment / Implementation Note**:
  - <Concise summary of architectural / logic change or root cause fix>
  - <Validation / edge case safeguard>
- **Key Files Changed**: `path/to/file1.ext`, `path/to/file2.ext` (omit task-internal `tasks/` docs)
- **Pending Remote Actions Post-Merge**: Deployment trigger, cache flush, or staging QA verification

### Option B: Final QA & Client Handover Comment (Remote Preview Verified / Staging Ready)
Hi @<QA_or_PM_Name>

This task is ready for QA on `<Theme Name / Staging Environment>` (`<Theme ID / Store URL>`).

- **Preconditions**: Test account `<account_alias>` (Role: `<role>`), Sample Product / SKU: `<SKU>` (zero plaintext passwords/secrets in comment)
- **Root Cause / Scope Note** *(Include ONLY for bug fixes — state the single root cause; or when scope was ambiguous. Omit for standard clear feature tasks)*:
  - <Concise 1-line root cause or scope boundary>

Test Scenarios & Steps:

- Scenario 1: <Natural Title of Main Flow — no internal (AC 1) labels>
  - Link: `<Direct Test URL meeting all preconditions>`
  - Step: <Concrete user action to perform>
  - Expected: <Observable end-user outcome>

- Scenario 2: <Natural Title of Edge Case / Validation / Empty or Out-of-Stock State>
  - Link: `<Direct Test URL>`
  - Step: <Concrete user action to perform>
  - Expected: <Observable end-user outcome>

- Scenario 3: <Natural Title of Regression Check on Adjacent Flow>
  - Link: `<Direct Test URL>`
  - Step: <Concrete user action to perform>
  - Expected: <Existing flow works as expected without regression>

- **Action Required from Client / External** *(Include ONLY if third-party/Admin config, CMS publish, or GTM tag is required to complete E2E)*:
  - Configuration needed: `<Exact setting / metafield / toggle required>`
  - Admin Link & Sample Input: `<ADMIN_URL>` (`<sample_value>`)

- **Approved Exceptions / Pre-existing Out-of-Scope Notes** *(Include ONLY if applicable)*:
  - <If remote gate was explicitly waived: `Verification achieved: Local Verified; Remote Unverified` + Waiver record + `[missing: preview test]` items; or pre-existing legacy bug flagged for separate ticket>

---

## 6. Project Memory & Closure Checklist
- [ ] **Test Data Hygiene (Protocol B)**: Dev test data (accounts, orders, variants, vouchers) wiped clean or transitioned to Draft on Staging/Preview (or `N/A — no synthetic records created`).
- [ ] **Status Updated in `01_requirement.md`**: Set to `Status: COMPLETED` ONLY when Verdict is `READY / PASS` (or `READY — WITH APPROVED EXCEPTIONS`); set to `Status: PRE-CHECK PASS (AWAITING DEPLOY)` while awaiting PR merge / CI/CD deploy.
- [ ] **Shared Memory Audit**: Evaluated recurring gotchas -> Appended 1 concise line to `tasks/CONSTRAINTS.md` (or marked `Memory audit: No new constraint`).
