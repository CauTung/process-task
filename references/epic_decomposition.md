# Epic Decomposition Reference

This reference is lazy-loaded when a task is triaged as `EPIC` (≥ 2/5 triggers in [`SKILL.md`](../SKILL.md) §1 Step 2).

---

## 1. When to Activate

A task reaches Profile `EPIC` when it satisfies **≥ 2 of 5 triggers**:

1. Touches ≥ 2 repositories or ≥ 2 independent bounded contexts
2. Requires new DB tables or complex schema migration
3. Integrates a new third-party system (ERP, Payment gateway, SSO)
4. Requires ≥ 3 new screens/pages designed from scratch
5. Preliminary ET estimate > 40h (5 Man-Days)

---

## 2. Decomposition Workflow

### Phase 1: Mini Architecture Probe (populates `02` Section 1)

1. **Repo & Branch Mapping**: List each affected repo/workspace, branch strategy per repo (e.g. `<TASK_ID>` on repo A, `<TASK_ID>-staging` on repo B), and deploy pipeline differences.
2. **Schema Impact Assessment**: Which tables/columns are affected? New tables needed? Migration risk (downtime, lock duration, backward compatibility)?
3. **Dependency Graph**: Mermaid diagram or text-list showing mandatory execution order between sub-tasks (e.g. Backend API must exist before Frontend can integrate).
4. **State Machine Overview** (if applicable): Core state transitions of new entities, identifying potential dead-ends or missing cancel/error/expiry branches.
5. **Third-Party Contract Inventory**: External API endpoints, webhook URLs, authentication methods, sandbox availability, and known rate limits.

### Phase 2: Sub-Task Breakdown (populates `02` Section 2: Sub-Task Inventory & Decomposition)

Each sub-task **MUST** satisfy **3 mandatory conditions**:

1. **Single-Repo Scope**: Touches primarily 1 repository (or 1 bounded context in a monorepo). Cross-repo reads are acceptable; cross-repo writes are not.
2. **Independently Verifiable**: Can run V-01 (CLI: build/typecheck/lint/test) and V-02 (Browser/API inspection) independently, without requiring other sub-tasks to be completed first (except explicitly declared dependencies).
3. **Budget ≤ 24h**: If a sub-task exceeds 24h, decompose further.

#### Sub-Task Definition Format (in `02` Section 2)

| Field | Description |
| :--- | :--- |
| **Slug** | Short identifier (e.g. `integration`, `checkout`, `theme`, `e2e`) |
| **Scope Summary** | 1-sentence description of what this sub-task delivers |
| **Target Repo/Workspace** | Path to the primary repository or workspace folder |
| **Inherited Profile** | `BUILD` / `DEEP` / `CRITICAL` — determined by sub-task content, not parent |
| **Start Dependencies** | Other sub-task slugs that must complete first, or `NONE` |
| **ET** | Hours (Investigation + Implementation + Verification) |
| **Key Deliverables** | Primary files created/modified |
| **Branch** | Git branch name for this sub-task in its target repo |

### Phase 3: Aggregated Verification (Parent `03`)

The parent `03_verification_and_handover.md` has a specialized structure:

- **Section 2 (Gates)**: Aggregated status uses AND logic — all sub-tasks must `PASS` for parent to `PASS`.
- **Section 3 (Living Matrix)**: Does NOT duplicate individual ACs (those live in each sub-task's `03`). Instead, lists each sub-task with a link to its `03` and its current verdict:

```markdown
| Sub-Task | Profile | Verdict | Link |
| :--- | :--- | :--- | :--- |
| `integration` | DEEP | READY / PASS | [03](subtasks/integration/03_verification_and_handover.md) |
| `checkout` | CRITICAL | IN PROGRESS | [03](subtasks/checkout/03_verification_and_handover.md) |
| `theme` | BUILD | READY / PASS | [03](subtasks/theme/03_verification_and_handover.md) |
```

- **Section 5 (Handover)**: Consolidates handover comments from all sub-tasks into a single QA comment, grouped by domain/repo.

---

## 3. Example: Multi-Repo Epic Decomposition (EPIC-230 Account Hierarchy)

If an enterprise multi-repo initiative (e.g. `EPIC-230`) were decomposed using this framework:

**Sub-tasks**:

| Slug | Scope | Repo | Profile | Depends On | ET |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `integration` | ERP mapping, account fallback, company_id matching | `store-integration` | DEEP | NONE | 16h |
| `checkout` | Masquerade context, payment method guard, address state | `store-checkout` | CRITICAL | `integration` | 16h |
| `theme` | Header UI redesign, Postcode selector, Mobile menu | `store-stencil` | BUILD | `integration` | 12h |
| `e2e` | Cross-repo integration test, company switch flow | All repos (read) | BUILD | `checkout`, `theme` | 8h |

**Dependency Graph**:

```mermaid
flowchart LR
    INT["integration<br/>(DEEP, 16h)"] --> CHK["checkout<br/>(CRITICAL, 16h)"]
    INT --> THM["theme<br/>(BUILD, 12h)"]
    CHK --> E2E["e2e<br/>(BUILD, 8h)"]
    THM --> E2E
```

**Directory Structure**:

```
tasks/EPIC-230/
├── 00_jira_ticket.md
├── 01_requirement.md            ← Epic Overview
├── 02_analysis_and_estimation.md ← Decomposition Plan + Dependency Graph
├── 03_verification_and_handover.md ← Aggregated Verdict
├── images/
├── evidence/
└── subtasks/
    ├── integration/
    │   ├── 01_requirement.md
    │   ├── 02_analysis_and_estimation.md
    │   ├── 03_verification_and_handover.md
    │   └── evidence/
    ├── checkout/
    │   └── ...
    ├── theme/
    │   └── ...
    └── e2e/
        └── ...
```

---

## 4. Canonical Template Mapping

To maintain total consistency and prevent document bloat:

| Document Level | File Name | Canonical Template Source | Purpose |
| :--- | :--- | :--- | :--- |
| **Parent Epic** | `01_requirement.md` | [`resources/templates/canonical/template_01_epic_requirement.md`](../resources/templates/canonical/template_01_epic_requirement.md) | High-level goals, boundaries, repo & screen inventory |
| **Parent Epic** | `02_analysis_and_estimation.md` | [`resources/templates/canonical/template_02_epic_analysis.md`](../resources/templates/canonical/template_02_epic_analysis.md) | Multi-repo architecture, Section 2 Sub-tasks, Roadmap, Total ET |
| **Parent Epic** | `03_verification_and_handover.md` | [`resources/templates/canonical/template_03_epic_verification.md`](../resources/templates/canonical/template_03_epic_verification.md) | Aggregated gates, Sub-tasks status matrix, E2E suite, Combined QA comment |
| **Each Sub-Task** (`subtasks/<slug>/`) | `01_requirement.md` | [`resources/templates/canonical/template_01_requirement.md`](../resources/templates/canonical/template_01_requirement.md) | Granular multi-lens criteria (AC, BA, QA, UX) for this sub-task |
| **Each Sub-Task** (`subtasks/<slug>/`) | `02_analysis_and_estimation.md` | [`resources/templates/canonical/template_02_analysis.md`](../resources/templates/canonical/template_02_analysis.md) | Standard file changes, blast radius, single-repo ET, probes |
| **Each Sub-Task** (`subtasks/<slug>/`) | `03_verification_and_handover.md` | [`resources/templates/canonical/template_03_verification.md`](../resources/templates/canonical/template_03_verification.md) | Living verification runbook, raw machine receipts, Gate 2 |

---

## 5. Epic Lifecycle, Feedback Loop & Scope Evolution

### 5.1 Full Lifecycle Loop (From Intake to Handover)

```mermaid
flowchart TD
    Ticket["00_jira_ticket.md<br/>(Task-sync pulls Epic)"] --> Intake["Step 1 & 2: Epic Triage<br/>(Profile EPIC: >=2/5 triggers)"]
    Intake --> Overview["Step 2c: Parent 01 & 02<br/>(01 Epic Overview + 02 Architecture & Sub-tasks)"]
    Overview --> DecompGate{"Decomposition Gate<br/>(User Approves Plan)"}
    DecompGate -->|Approved| Scaffold["Scaffold subtasks/<slug>/<br/>(Directory & standard templates)"]
    
    subgraph SubtasksExecution ["Sub-Tasks Execution (Standard process-task Loop)"]
        direction TB
        ST1["Sub-task 1 (e.g. Backend API)<br/>01 -> 02 -> Code -> 03 (PASS)"]
        ST2["Sub-task 2 (e.g. Frontend UI)<br/>01 -> 02 -> Code -> 03 (PASS)"]
        ST1 --> ST2
    end
    
    Scaffold --> SubtasksExecution
    SubtasksExecution --> AggGate{"All Sub-tasks PASS?<br/>(Parent 03 Sec 3 Matrix)"}
    AggGate -->|Yes| E2ESuite["Execute Parent 03 Sec 4<br/>(Cross-System E2E Journeys)"]
    E2ESuite --> FinalVerdict{"E2E Passed?"}
    FinalVerdict -->|Yes| Handover["Parent 03 Sec 5<br/>(Consolidated QA Handover Comment)"]
    Handover --> Closure["Task Closure & Memory Audit<br/>(Status COMPLETED + CONSTRAINTS.md)"]
```

### 5.2 Epic Feedback Handling & QA Re-Open (Feedback Delta Mode)

When QA or the client comments on the parent tracker ticket (`tasks/<EPIC_ID>/`):
1. **Source of Truth**: `task-sync --update` writes feedback into `tasks/<EPIC_ID>/evidence/sync/feedback_ledger.json`.
2. **Sub-Task Dispatching (Triaging)**:
   - Identify which sub-task slug (`subtasks/<slug>/`) owns the affected code.
   - Example: *"Postcode popup overlapping on mobile"* → Dispatched to `subtasks/theme/`.
   - Example: *"Payment method missing after company switch"* → Dispatched to `subtasks/checkout/`.
3. **Delta Fix Inside Sub-Task**:
   - Append `## 7. Delta Plan — Feedback Round X` in `subtasks/<slug>/02_analysis_and_estimation.md`.
   - Mark impacted criteria `[ ] RE-CHECK NEEDED` in `subtasks/<slug>/03_verification_and_handover.md`.
   - Modify code, re-run Gate 1/2, verify with fresh machine proof.
4. **Parent State Propagation**:
   - In Parent `03` Section 3: Reset that sub-task's row from `PASS` to `[ ] RE-CHECK NEEDED` (Overall Epic Verdict drops from `READY / PASS` to `IN PROGRESS`).
   - Once the sub-task reaches `READY / PASS`: Re-run Parent `03` Section 4 (E2E Integration Suite).
   - Once E2E passes: Update parent `feedback_ledger.json` (`status: "addressed"`).

### 5.3 Epic Scope Evolution & Change Requests (Zero-Wipeout Law)

When requirements change mid-flight or new capabilities are added:
1. **Never Wipe Out Completed Work**: Preserves 100% of verified code and passing proofs in completed subtasks.
2. **3 Change Scenarios**:
   - **Scenario A (Sub-task Scoped Change)**: Affects only 1 sub-task's internal logic → Handle via `Delta Plan` inside that sub-task.
   - **Scenario B (Contract / Interface Change)**: A shared DTO, DB schema, or API payload changes:
     * Update Parent `02` Section 4 (Cross-Repo Contracts).
     * Mark both the Provider sub-task (e.g. Backend) and Consumer sub-task (e.g. Frontend) as `[ ] RE-CHECK NEEDED`.
   - **Scenario C (New Module / Sub-Task Required)**: Client requests an additional major capability:
     * Add a new sub-task entry `<slug-new>` into Parent `02` Section 2.
     * Update Parent `02` Section 3 (Dependency Graph) and Section 6 (Total Epic ET).
     * Present delta scope to User for explicit approval.
     * Post-approval: Scaffold `subtasks/<slug-new>/` and execute standard loop.
