# [<TASK_ID>] <Task Title>
<!-- Strip instructional HTML comments when generating the actual task file. Compact Mode (FAST): keep <= 1 screen. -->

## 1. Context & Overview
- **Task ID**: <TASK_ID>
- **Title**: <Task Title>
- **Target Project/Folder**: <e.g., shop/src/ or simply-for-strings2/ or root>
- **Base Branch (if applicable)**: <e.g., PARENT-100 or master/main>
- **Figma / Design Reference**: <Figma URL or clickable file:// links to local images in tasks/<TASK_DIR_NAME>/images/>
- **Date Created**: YYYY-MM-DD
- **Status**: [IN PROGRESS | PRE-CHECK PASS (AWAITING DEPLOY) | BLOCKED | REOPENED | COMPLETED]

## 2. Detailed Description & Acceptance Criteria

### Multi-Persona Synthesis (BA + Adversarial QA + End-User Lenses)
<!-- Formulate ONLY task-relevant criteria (BA 1..N, QA 1..N, UX 1..N) in format: Condition → Action → Observable Outcome. Inherit QA/Ticket checklists 100% verbatim as AC 1..N.
ANTI-CARGO-CULT MANDATE: Mechanical developer assertions (element.exists) are strictly forbidden under these headers.
- BA: Commercial purpose & domain sanity (Does this achieve the business goal? Coherent for 0, 1, or 20 items? Prices/options aligned?).
- QA: Destructive boundary hunting (360px–430px mobile viewports, tablet, layout shifts on scroll, extreme text overflows).
- UX: Human visual polish & friction (Zero squished media, zero orphaned ragged buttons on mobile, design system typography & balanced whitespace). -->

### 2.1 Business Analyst (BA) & Business Logic Perspective
- **AC 1 [Verbatim from QA/Ticket]**: [Condition → Action → Observable Outcome]
- **BA 1 [<Task-Relevant Business / Boundary / State Rule>]**: [Condition → Action → Observable Outcome]
- **BA 2 [<Task-Relevant Edge / Recovery / Security Rule>]**: [Condition → Action → Observable Outcome]

### 2.2 Adversarial QA & Destructive Perspective
<!-- Tag [Derived] for safety invariants or [Proposed] for scope additions requiring user approval. Cover relevant negative/boundary inputs, concurrency, viewport/caching, intermediate states, and sibling DOM side-effects. -->
- **QA 1 [Derived | <Task-Relevant Negative / Edge / Concurrency / Viewport Check>]**: [Condition → Action → Observable Outcome]
- **QA 2 [Derived | <Task-Relevant Intermediate State / Contextual Sibling / Blast-Radius Check>]**: [Condition → Action → Observable Outcome]

### 2.3 End-User & Consumer Ergonomics Perspective
<!-- Cover relevant loading/error feedback, input attributes, F5 reload resilience, and mobile touch ergonomics (or mark N/A with 1-line reason if headless/CLI). -->
- **UX 1 [<Task-Relevant Feedback / Input / Reload / Mobile Ergonomics>]**: [Condition → Action → Observable Outcome]

## 3. Key Objectives & Scope
- **In Scope**:
  - ...
- **Proposed Scope / Behavior Additions (Requires User / Stakeholder Approval)**:
  - [List any [Proposed] criteria here for explicit user sign-off]
- **Out of Scope / Existing Live Behavior**:
  - ...

## 4. Operational Guardrails & Dependencies
- **External Dependencies & Potential Blockers**: [Third-party APIs, merchant credentials, app blocks, or external team approvals required]
- **Baseline Common-Sense Guardrails**: [Mandatory basic validation, 4 UI States, error feedback, zero hardcoded secrets]
- **Data Preconditions**: [Mandatory test data/catalog requirements that must exist before verification]
