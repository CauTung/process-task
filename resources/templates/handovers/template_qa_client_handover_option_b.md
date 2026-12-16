# Client & QA Handover Comment Templates (Option B & Tracker Formats)

> **Readiness Gate**: Use Option B / Jira / Teamwork QA handover ONLY when remote preview/staging is verified (`VERDICT: READY / PASS`). While `PRE-CHECK PASS` awaits PR merge/deploy, use Option A ([`template_pr_handoff_option_a.md`](template_pr_handoff_option_a.md)) — **except QA-Only Client profiles** configured in `config/local.json` (always output ONLY `evidence/changelog/qa_handover.md`).
> **Quality Guardrails** (validated by `lint_handover.py`):
> - Polite concise English, zero emojis, zero internal CLI logs or console JS snippets (recommend **Dataslayer** / **Datalayer Checker** Chrome extension for tracking), zero local file paths, zero meta-labels like `(AC 1)` or `(Based on QA Checklist)`.
> - Double line breaks (`\n\n`) between blocks; direct URLs meeting preconditions (never "visit any page").
> - **Verified-Only Scenarios (Zero Unverified Claims)**: List under `**Test Scenarios & Steps:**` ONLY scenarios that dev actually executed and verified on the target environment (`[x] PASS` in `03_verification_and_handover.md`). NEVER place `[Needs Human Check]`, credential-blocked, or unverified flows as normal test scenarios — move them into `**Needs QA / Client Verification (Not Tested by Dev):**` stating clearly why dev could not test them and what QA/Client needs to verify.
> - Omit `Scope & Implementation` by default unless scope was ambiguous or requested.
> - **Restrained Bolding**: Bold only major headers (`**Test Scenarios & Steps:**`, `**Action Required...:**`) and scenario titles; NEVER bold field labels (`Link:`, `Step 1:`, `Expected:`, `Preview Link:`); avoid excessive backticks in Jira prose.
> - **Client Action Timing**: Use `**Action Required After Deploy to Live:**` for Theme Editor / `templates/*.json` settings overwritten by theme deploy; use `**Action Required Before Go-Live:**` for store-level metafields, product tags, 3rd-party apps, or API keys ahead of a code release; use `**Action Required:**` (or `**Action Required from Client:**`) for non-code / audit / Admin-only tasks with no Go-Live (or omit if already covered).
> - **Tracker Salutations**: Follow your local tracker config (e.g. `clickup.member_salutations` referenced by `salutations_source` in `config/local.json`) with native `@Name` mentions.

## Tracker Auto-Detection (`tasks/<TASK_ID>/`)
- **QA-Only Client Profile** (matched via `qa_only_handover` markers in gitignored `config/local.json` or `PT_QA_ONLY_MARKERS`): Output **ONLY** `evidence/changelog/qa_handover.md` using **Template A (Jira)**; omit `handover.md`, `in_progress.md`, `internal_code_review.md`, and internal tracker status transitions.
- **Jira** (`00_jira_ticket.md` or prefix key like `PROJ-450`): Use **Template A**.
- **Teamwork** (`00_teamwork_ticket.md` or numeric ID): Stage 1 (PR ready, pre-deploy) -> **Template B (Teamwork TL)**; Stage 2 (deployed to Staging) -> **Template C (Teamwork QA)**.
- **QA Re-open / Failed Points Reply**: Use **Template D (`Point X`)** regardless of tracker.

---

## Template A: Jira / Direct Staging QA Handover

```markdown
Hi @[QA_Name],

This task is ready for QA on [Theme Name / Environment Name] (Theme ID: [Theme ID / URL]).

Preview Link: [Direct preview link]

**Test Scenarios & Steps:**

- **Scenario 1: [Name of Main Flow]**
  - Link: [Direct Test Link with theme_id/preconditions]
  - Step 1: [Concrete user action]
  - Step 2: [Concrete user action]
  - Expected: [Observable end-user outcome]

- **Scenario 2: [Name of Edge Case / Empty / Out-of-Stock]**
  - Link: [Direct Test Link]
  - Step 1: [Concrete user action]
  - Expected: [Observable end-user outcome]

- **Scenario 3: [Regression Check]**
  - Link: [Direct Test Link to adjacent unaffected flow]
  - Step 1: [Standard existing action]
  - Expected: [Works as before without regression]

**Needs QA / Client Verification (Not Tested by Dev):** (omit if all scenarios were dev-verified)
- **[Unverified Flow / Account-Gated Check]**: Dev could not verify [reason, e.g., missing Gold/Diamond loyalty test account]. Please test on [Direct Link] and confirm [expected behaviour].

**Action Required:** (or **Action Required Before Go-Live:** / **Action Required After Deploy to Live:** for code releases — omit if none)
- [Exact Admin/metafield/app/Theme Editor configuration needed].

Please help review.
Thanks!
```

---

## Template B: Teamwork TL Review & Merge PR (Pre-Deploy)

```markdown
Hi @[TL_Name], this ticket is ready for review.

Changelog:
- Progress: 100%
- Git branch: [branch-name]
- PR to Staging: [PR Link]

Deployment Note:
- [Concise logic / root cause / edge-case summary].

Thanks!
```

---

## Template C: Teamwork QA Handover (Post-Deploy Staging)

```markdown
Hi @[QA_Name],

This ticket has been deployed to Staging and is ready for QA.

Changelog:
- Progress: 100%
- Git branch: [branch-name]
- PR: [PR Link]

Environment: Staging
- Store URL: [https://store-staging-url/]
- Direct Page: [Direct Test Link with sample product]

**Test Scenarios & Steps:**

- **Scenario 1: [Main Flow]**
  - Step: [Action step]
  - Expected: [Expected outcome]

- **Scenario 2: [Edge Case / Regression]**
  - Step: [Action step]
  - Expected: [Expected outcome]

**Needs QA / Client Verification (Not Tested by Dev):** (omit if all scenarios were dev-verified)
- **[Unverified Flow]**: Dev could not verify [reason]. Please verify [expected outcome].

Please help review.
Thanks!
```

---

## Template D: QA Feedback / Bug Retest Reply (Strict `**Point X**` Rule)
> Bold **ONLY** `**Point X**`. All other text (titles, quoted QA feedback, `Link:`, `Status:`, `Update:`) MUST remain unbolded plain text, with 2-space indented sub-bullets and blank lines between points.

```markdown
Hi @[QA_Name],

Please refer to the updates below regarding the [N] failed test cases on [Theme Name / Environment Name] (Theme ID: [Theme ID]):

- **Point 1**: [Test Case Name] ("[QA's exact quoted issue]")
  - Link: [Direct Test Link with preconditions]
  - Status: Fixed.
  - Update: [Concise explanation of fix and expected behavior].

- **Point 2**: [Test Case Name] ("[QA's exact quoted issue]")
  - Link: [Direct Test Link with preconditions]
  - Status: Fixed.
  - Update: [Concise explanation of fix and expected behavior].

Please help retest these items. Thank you!
```
