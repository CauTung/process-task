# [<TASK_ID>] <Task Title>
<!-- Strip HTML comments when generating. Compact Mode (FAST): <= 1 screen. Keep criteria concise (1-2 lines each; 2-3 relevant items per lens, zero boilerplate). -->

## 1. Context & Overview
- **Task ID**: <TASK_ID>
- **Title**: <Task Title>
- **Target Project/Folder**: <e.g., storefront/ or apps/web/>
- **Base Branch (if applicable)**: <e.g., master/main>
- **Figma / Design Reference**: <Figma URL or clickable file:// links or None>
- **Date Created**: YYYY-MM-DD
- **Status**: [IN PROGRESS | PRE-CHECK PASS (AWAITING DEPLOY) | BLOCKED | REOPENED | COMPLETED]

## 2. Detailed Description & Acceptance Criteria
<!-- Format: Condition -> Action -> Observable Outcome. Inherit client/QA AC 1..N verbatim. Always include QA 1..N (functional, technical UI/UX, edge cases, regression). Include BA and End-User ONLY when the task genuinely changes business rules or user-facing flows; omit those subsections otherwise (never write filler or mechanical DOM syntax). -->

### 2.1 Ticket Acceptance Criteria & QA Verification (`AC 1..N`, `QA 1..N`)
- **AC 1 [Verbatim from QA/Ticket]**: [Condition -> Action -> Observable Outcome]
- **QA 1 [Derived | <Functional / Edge / Technical UI-UX / Regression Check>]**: [Condition -> Action -> Observable Outcome]

### 2.2 Business Rules (`BA 1..N` — Omit if Routine Technical/UI Task)
- **BA 1 [<Business Rule / State Lifecycle / RBAC Policy>]**: [Condition -> Action -> Observable Outcome]

### 2.3 Real End-User Perspective (`UX 1..N` — Omit if No User-Facing Flow/Experience Change)
- **UX 1 [<Clarity / Flow Continuity / Trust / Real-World Expectation>]**: [Condition -> Action -> Observable Outcome]

## 3. Key Objectives & Scope
- **In Scope**:
  - ...
- **Proposed Scope / Behavior Additions (Requires User Approval)**:
  - [Omit or list [Proposed] items]
- **Out of Scope / Existing Live Behavior**:
  - ...

## 4. Operational Guardrails & Dependencies
- **External Dependencies & Potential Blockers**: [3rd-party apps, credentials, Admin toggles, or None]
- **Baseline Common-Sense Guardrails**: [Validation, 4 UI states, error fallback, zero hardcoded secrets]
- **Data Preconditions**: [Mandatory catalog/test records required before verification]
