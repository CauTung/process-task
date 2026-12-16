# Verification & Handover: [<TASK_ID>] <Task Title>
<!-- Strip HTML comments when generating the file. Keep concise: ~50-65 lines for standard tasks; omit empty optional subsections. -->

- **Overall Verdict**: VERDICT: NOT STARTED (Awaiting Implementation)
- **Next Action**: `<Single concrete next step so a cold-start / post-compact session can resume immediately>`
- **Last Retest Round**: Round 1
- **Feedback Watermark**: Initial Ticket Sync
- **Verification Environment**: `<Preview / Staging / Local URL>`
- **Feature Branch**: `<expected_branch>` (Repo(s): `<repo_path(s)>`)
- **Tested Build / Commit**: `<commit_hash_or_diff_fingerprint>`

---

## 1. Environment Preconditions & Deployment
- **Target & Direct Test Links**: Main `<URL>` | Edge Case `<URL>`
- **Account Alias & Preconditions**: Alias `<alias>` (`<role>`, zero plaintext secrets); data preconditions `<SKU / state>`
- **Deploy / Sync**: `<build & upload command per AGENTS.md>` | Remote receipt verified via `pt.py check-ui`
<!-- Optional (omit if None): add concise bullets for Client Admin Setup or Field Blockers / Pre-existing Out-of-Scope Defects (Protocol C). -->

---

## 2. Required Quality & Review Gates
- [ ] **Gate 2: Code Review**: NOT RUN *(PASS Lightweight/Machine Self-Audit or Subagent CRITICAL | N/A FAST | WAIVED with Approver/Rationale/Limits)*
- [ ] **Tier 1: Done Local Quality Gates**: NOT RUN *(Build / Type-Check / Lint / Scoped Tests / Debug Residue / Blast Radius via `pt.py check-local`)*
- [ ] **Tier 2: Done Remote Quality Gates**: NOT RUN *(Remote Build Receipt + Preview/Staging Check via `pt.py check-ui` | BLOCKED Awaiting Deploy | N/A local-only)*

---

## 3. Living Acceptance Verification Matrix
<!-- Save UI screenshots in evidence/screenshots/r<round>_<ac_id>_<viewport>.png. Keep PASS items to 1 line with observed outcome + evidence link; expand sub-bullets only for FAILED/BLOCKED. Add BA/UX items only if present in 01_requirement.md. -->
- [ ] **AC 1 [<Explicit ticket AC>]**: NOT RUN — `<observed outcome>` ([evidence](evidence/screenshots/r1_ac1_desktop_1440.png)).
- [ ] **QA 1 [<Edge / Viewport / Regression Check>]**: NOT RUN — `<observed outcome>` ([evidence](evidence/.probes/ui_audit_r1_ui.json)).

---

## 4. Retest & Attempt History
- `[YYYY-MM-DD HH:mm] Round 1`: Initial verification — `<summary>`.
<!-- Expand Attempt Ledger table only if Attempt 1 fails, and Delta Retest Sweep (files, diff fingerprint, reset impacted ACs) only in Round 2+. -->

---

## 5. QA & Stakeholder Handover Comment
<!-- MUTUALLY EXCLUSIVE: Render ONLY Option A (PRE-CHECK PASS awaiting PR merge/CI/CD) OR Option B (remote READY / PASS). See resources/templates/handovers/ for Jira, Teamwork, QA-Only Client, and QA Retest Point X formats. -->

### Option A: PR / Tech Lead Handoff
- **PR**: `[<TASK_ID>] <Title>` (`<TASK_ID>` -> `<base_branch>`) | Tier 1 Local PASS
- **Changes**: `<concise root cause / implementation summary>`
- **Files**: `path/to/file.ext` (omit `tasks/`) | **Next**: Merge PR & run staging verification

### Option B: Final QA & Client Handover
Hi @<QA_or_PM_Name>,

This task is ready for QA on `<Environment / Theme Name>` (`<Theme ID / URL>`).

**Test Scenarios & Steps:**

- **Scenario 1: <Main Flow>**
  - Link: `<Direct Test URL meeting preconditions>`
  - Step 1: `<Concrete user action>`
  - Expected: `<Observable end-user outcome>`

- **Scenario 2: <Edge Case / Regression>**
  - Link: `<Direct Test URL>`
  - Step 1: `<Concrete user action>`
  - Expected: `<Observable end-user outcome>`

**Needs QA / Client Verification (Not Tested by Dev):** *(omit if all scenarios were dev-verified)*
- **<Unverified Flow>**: Dev could not verify `<reason>`. Please verify `<expected outcome>`.

---

## 6. Project Memory & Closure Checklist
- [ ] **Test Data Hygiene (Protocol B)**: Dev test data cleaned up (or `N/A`).
- [ ] **Status Updated in `01_requirement.md`**: `COMPLETED` only on `READY / PASS` (`PRE-CHECK PASS (AWAITING DEPLOY)` while awaiting merge).
- [ ] **Shared Memory Audit**: Appended recurring trap to `tasks/CONSTRAINTS.md` (or `No new constraint`).
