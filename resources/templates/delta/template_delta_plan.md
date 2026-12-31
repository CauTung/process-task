# Feedback Delta Plan & Triage Ledger

> **Task ID**: `<TASK_ID>` | **Round**: `Round <N>` | **Date**: `YYYY-MM-DD`
> **Trigger**: Synced Feedback / QA Re-open / Stakeholder Comment

---

## 1. Feedback Ledger & Triage Mapping

| Item Ref | Stakeholder Comment Summary | Triage Classification (5-Bucket) | Action Taken / Status |
| :--- | :--- | :--- | :--- |
| `comment_<ID>` | `<Verbatim or concise summary of reported defect>` | `Defect in Scope` / `Scope Change` / `Precondition Mismatch` / `Question` / `Duplicate` | `Planned for fix` / `Pending User Approval` / `Clarification Drafted` |

---

## 2. Root Cause Analysis & Investigation (Preconditions First)

- **Precondition & Environment Verification**:
  - Remote build receipt verified: `[Yes / No]` (Commit: `<HASH>`, Theme/Asset ID: `<ID>`)
  - User permissions / test flags / geo-IP preconditions met: `[Yes / No]`
- **Root Cause (Single isolated cause)**:
  `<Concise explanation of the underlying failure mechanism — zero speculation>`
- **Red Probe (Empirical Reproduction Proof)**:
  - Repro URL / Scenario: `<Exact URL / SKU>`
  - Observed Failure: `<Verbatim error, layout shift, or unexpected behavior>`
  - Machine Proof: `tasks/<TASK_DIR>/evidence/screenshots/repro_round_<N>.png` or `evidence/.probes/` receipt / raw CLI trace

---

## 3. 4-Quadrant Impact Matrix (Anti-Whack-A-Mole Audit)

| Quadrant | Evaluation Dimension | Target Defect State | Adjacent / Normal Context | Risk & Mitigation |
| :--- | :--- | :--- | :--- | :--- |
| **Q1: Viewports** | Mobile (360px–430px) vs Desktop (1440px) | `<Reported failing viewport>` | `<Passing sibling viewports>` | Scoped via strict media query; zero global CSS leak |
| **Q2: Quantity** | Single Item vs Multi-Item / Empty | `<Tested volume>` | `<Empty or overflow volumes>` | Tested with 0, 1, and 5+ items |
| **Q3: Content** | Short string vs Multiline / Overflow | `<Tested string length>` | `<Localized / Extreme string>` | `line-clamp` or truncation applied |
| **Q4: State** | Logged-in vs Guest / Swatch states | `<Tested state>` | `<Default baseline state>` | Sibling DOM values verified intact |

---

## 4. Surgical Implementation Plan

- **Target Files & Scoped Classes**:
  - `path/to/file.ext`: Scoped fix inside `.target-selector` or conditional branch
- **Config / Copy / Token Source**: [Reuse existing config/locale/token or document Brownfield/mandatory exception]
- **Context Containment Iron Law**:
  - Fix is strictly confined to target context (e.g. `@media (max-width: 767px)` or `if (role === 'X')`).
  - Zero modification to global reset, body styling, or untyped core abstractions.
- **Estimated Delta ET**: `<N>h`

---

## 5. Dual-Context Retest & Regression Sweep Plan

- [ ] **Target Context Fix**: Verify reported defect is 100% resolved on target viewport/state.
- [ ] **Dual Sweep (Non-Target Context)**: Verify adjacent baseline context (e.g. Desktop when Mobile fixed) remains intact with 0 visual regression.
- [ ] **Sibling Element Audit**: Verify price, badge, inventory, and buttons in adjacent DOM do not corrupt.
- [ ] **Diff Fingerprint Check**: Record new fingerprint via `scripts/git/diff_fingerprint.sh`.
