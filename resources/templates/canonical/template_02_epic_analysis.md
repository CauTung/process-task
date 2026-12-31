# Epic Architecture & Decomposition: [<EPIC_ID>] <Epic Title>
<!-- Used for Parent Epic task (02_analysis_and_estimation.md). Sub-tasks reside in subtasks/<slug>/ and use standard templates. -->

- **Execution Profile**: `EPIC`
- **Total Estimated Budget**: `<Total>h` / `<Total> SP` (Phased across N sub-tasks)
- **Target Repositories / Workspaces**:
  - `repo-1`: `<Path>` (Base branch: `<branch>`, Deploy: `<Pipeline/Theme ID>`)
  - `repo-2`: `<Path>` (Base branch: `<branch>`, Deploy: `<Pipeline/CI-CD>`)
- **Decomposition Gate**: [NOT RUN | IN PROGRESS | APPROVED BY USER]
- **Decomposition Triggers Met**: [List the ≥ 2 triggers: multi-repo, new DB tables, 3rd-party integration, ≥ 3 screens, ET > 40h]

## 1. Multi-Repo Context & System Architecture
- **Epic Technical Overview**: High-level architectural objective and integration flow across systems.
- **Affected Repositories & Workspaces**:
  - `<repo_1>`: Role in this feature, key modules impacted.
  - `<repo_2>`: Role in this feature, key modules impacted.
- **Database & Schema Impact (if applicable)**:
  - New tables / columns required.
  - Migration strategy (Expand & Contract, zero-downtime, backward-compatibility).
- **Third-Party Integrations & Contracts (if applicable)**:
  - External endpoints, auth tokens, webhooks, rate limits, sandbox credentials.

## 2. Sub-Task Inventory & Decomposition (The Core)
<!-- Each sub-task MUST have single-repo scope, be independently verifiable, and budget <= 24h. -->
| Sub-Task Slug | Scope Summary | Target Repo | Inherited Profile | Start Dependencies | ET | Key Deliverables |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `<slug-1>` | <Summary> | `<repo_1>` | `[BUILD | DEEP | CRITICAL]` | `NONE` | `<X>h` | `<key files/routes>` |
| `<slug-2>` | <Summary> | `<repo_2>` | `[BUILD | DEEP | CRITICAL]` | `<slug-1>` | `<Y>h` | `<key files/routes>` |
| `<slug-3>` | <Summary> | `<repo_3>` | `[BUILD | DEEP | CRITICAL]` | `<slug-1>, <slug-2>` | `<Z>h` | `<key files/routes>` |
| `e2e` | End-to-end integration verification | All repos | `BUILD` | `<all sub-tasks>` | `<W>h` | `<E2E test suite>` |

## 3. Dependency Graph & Execution Roadmap
```mermaid
flowchart TD
    S1["<slug-1>: Backend / Integration"] --> S2["<slug-2>: Core API / Portal"]
    S1 --> S3["<slug-3>: Theme / UI"]
    S2 --> E2E["e2e: Integration Verification"]
    S3 --> E2E
```
- **Execution Strategy**: [Sequential | Parallel lanes with subagents | Phased milestone batches]

## 4. Cross-Repo Contracts, Shared Schemas & State Machine
- **Target Interfaces / Contracts**:
  - Shared DTO / API response format connecting sub-tasks across repos.
- **Shared Config, i18n & Design-Token Sources**: [Central env/schema/locale/token ownership across sub-tasks]
- **Entity State Machine (if applicable)**:
  - Diagram / State list (Draft -> Active -> Suspended -> Closed, with zero dead-ends).

## 5. Multi-Repo Risk Assessment & Blast Radius
- **Cross-Repo Regression Blast Radius**:
  - Potential collision points across repos; shared helpers and caching.
- **Pre-existing Defects & Scope Boundary**:
  - Existing legacy defects isolated from this Epic (with baseline commit proof).
- **Rollback & Failure Strategy**:
  - Feature flags, fallback logic, or order of deployment to avoid broken state.

## 6. Total Epic Estimation & Phased Milestones
- **Approved / Contractual Budget**: `<Budget>h` / `<SP>`
- **Total Independent Engineering Estimate (ET)**: `<Sum of all sub-tasks + E2E buffer>h`
- **Milestone Breakdown**:
  - Milestone 1: `<slug-1>` (<X>h)
  - Milestone 2: `<slug-2>` (<Y>h)
  - Milestone 3: `<slug-3>` (<Z>h)
  - Milestone 4: `e2e` & Handover (<W>h)
- **Test Data Hygiene & Client Preconditions**:
  - Dev test data cleanup mandate across all repos.
  - Action required from client: [None | Metafield / Admin setup required].

## 7. Epic Changelog & Sub-Task Progress Ledger
<!-- Tracks overall Epic progress and sub-task milestone completion. -->
- `[YYYY-MM-DD HH:mm] [Plan/Decomposition]` Initialized Epic Architecture & Sub-task decomposition.
- `[YYYY-MM-DD HH:mm] [Sub-task Scaffold]` User approved decomposition. Scaffolded N sub-tasks into `subtasks/`.
- `[YYYY-MM-DD HH:mm] [Progress]` Sub-task `<slug-1>` completed (`READY / PASS`).
- `[YYYY-MM-DD HH:mm] [Final Verified]` All sub-tasks passed. E2E verified in `03_verification_and_handover.md`.

## 8. Delta Plan — Feedback Round X (Optional - For Post-Release Epic QA Re-opens)
- **Feedback Scope & Impact**: [Identify which sub-tasks / repos are impacted by QA feedback]
- **Targeted Sub-Task**: `subtasks/<slug>/`
- **Re-Verification Strategy**: Run feedback loop inside the affected sub-task; re-check E2E in parent `03`.
