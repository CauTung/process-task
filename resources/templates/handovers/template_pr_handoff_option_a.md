# Pull Request & Tech Lead Handoff Block (Option A)

> **Mandatory Usage**: Use this block exclusively when code is completed locally, Tier 1 local gates pass, and deployment is gated by PR merge and CI/CD (`VERDICT: PRE-CHECK PASS — LOCAL VERIFIED; AWAITING PR MERGE & CI/CD DEPLOY`). Strictly do NOT format Option B until remote deployment is verified.

---

### Pull Request Summary
- **PR Title**: `[<TASK_ID>] <Concise Imperative Feature Title>`
- **Feature Branch**: `<TASK_ID>` (e.g. `feat/<TASK_ID>` or `<TASK_ID>`)
- **Target Base Branch**: `<base_branch>` (e.g. `master`, `main`, or `PARENT-100`)
- **Deployment Archetype**: `Archetype B (PR-Gated CI/CD Staging)`

---

### Root Cause & Implementation Details
- **Objective / Defect**: `<1 concise sentence explaining the problem or requirement>`
- **Root Cause (for bugs)**: `<1 sentence identifying the single underlying failure mechanism>`
- **Architectural Solution**: `<Key implementation details, data sourcing, or component structure>`

---

### Modified Files & Blast Radius Audit
- **Feature-Scoped Files**:
  - `path/to/feature_component.ext`
- **Core / Shared Files (if any, justified via Gate 1)**:
  - `None` (or `path/to/shared.ext` — `<Explicit rationale>`)
- **Blast Radius Audit Receipt**:
  - Scanned diff files: `<N>`
  - Secret leaks detected: `0 [PASS]`
  - Undeclared file modifications: `0 [PASS]`

---

### Local Verification Proof (Tier 1 Local Health)
- **Local Build**: `PASS` (`<build command>`)
- **Type-Check / Linter**: `PASS` (`<lint command>`)
- **Unit / Contract Tests**: `PASS (<M> passed, 0 failed)`)
- **Template Syntax (Liquid / Handlebars)**: `PASS (0 syntax errors, 0 spaced end tags)`)
- **Diff Fingerprint**: `<COMMIT_HASH>+sha256:<DIFF_HASH>`

---

### Next Steps for Tech Lead & QA
1. Review and approve PR.
2. Merge into `<base_branch>` to trigger staging CI/CD pipeline.
3. Upon deployment receipt, agent will execute Round 2 remote visual and acceptance verification to issue final `VERDICT: READY / PASS`.
