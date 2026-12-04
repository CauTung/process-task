# Epic Decomposition Reference

This reference is lazy-loaded when a task is triaged as `EPIC` (≥ 2/5 triggers in [`SKILL.md`](../SKILL.md) §2).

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
1. **Repo & Branch Mapping**: Affected repos/workspaces, branch strategy per repo, and deploy pipeline differences.
2. **Schema Impact Assessment**: Tables/columns affected, migration risk (downtime, lock duration, backward compatibility).
3. **Dependency Graph**: Mandatory execution order between sub-tasks (e.g., Backend API before Frontend integration).
4. **State Machine Overview** *(if applicable)*: Core entity state transitions, cancel/error/expiry branches.
5. **Third-Party Contract Inventory**: Endpoints, webhooks, auth methods, sandbox availability, rate limits.

### Phase 2: Sub-Task Breakdown (populates `02` Section 2)
Each sub-task **MUST** satisfy **3 conditions**:
1. **Single-Repo Scope**: Writes strictly within 1 repository (or 1 bounded context in a monorepo).
2. **Independently Verifiable**: Can run Tier 1 (CLI) and Tier 2 (Runtime) checks independently once declared dependencies complete.
3. **Budget ≤ 24h**: Decompose further if a sub-task exceeds 24h.

| Field | Description |
| :--- | :--- |
| **Slug** | Short identifier (e.g., `api`, `web`, `worker`, `e2e`) |
| **Scope Summary** | 1-sentence deliverable summary |
| **Target Repo/Workspace** | Primary repository or package path |
| **Inherited Profile** | `BUILD` / `DEEP` / `CRITICAL` based on sub-task risk |
| **Start Dependencies** | Prerequisite sub-task slugs, or `NONE` |
| **ET** | Dev hours (Investigation + Implementation + Dev Self-Test) |
| **Key Deliverables** | Primary files created/modified |
| **Branch** | Git branch name in the target repo |

### Phase 3: Aggregated Verification (Parent `03`)
- **Section 2 (Gates)**: AND logic — all sub-tasks must `PASS` for parent to `PASS`.
- **Section 3 (Living Matrix)**: Do not duplicate sub-task ACs; link each sub-task's `03` and verdict:

```markdown
| Sub-Task | Profile | Verdict | Link |
| :--- | :--- | :--- | :--- |
| `api` | DEEP | READY / PASS | [03](subtasks/api/03_verification_and_handover.md) |
| `checkout` | CRITICAL | IN PROGRESS | [03](subtasks/checkout/03_verification_and_handover.md) |
| `web` | BUILD | READY / PASS | [03](subtasks/web/03_verification_and_handover.md) |
```

- **Section 5 (Handover)**: Consolidate QA handover notes across sub-tasks, grouped by domain/repo.

---

## 3. Abstract Structure Example (`<EPIC-ID>`)

```text
tasks/<EPIC-ID>/
├── 00_<tracker>_ticket.md
├── 01_requirement.md               # Epic overview & boundaries
├── 02_analysis_and_estimation.md   # Architecture, sub-task table & dependency graph
├── 03_verification_and_handover.md # Aggregated verdict & E2E checks
├── images/ & evidence/
└── subtasks/
    ├── api/                        # DEEP (NONE) — 01, 02, 03, evidence/
    ├── web/                        # BUILD (depends on api)
    └── e2e/                        # BUILD (depends on api, web)
```

```mermaid
flowchart LR
    API["api (DEEP)"] --> WEB["web (BUILD)"]
    API --> E2E["e2e (BUILD)"]
    WEB --> E2E
```

---

## 4. Canonical Template Mapping

| Document Level | File Name | Canonical Template Source | Purpose |
| :--- | :--- | :--- | :--- |
| **Parent Epic** | `01_requirement.md` | [`template_01_epic_requirement.md`](../resources/templates/canonical/template_01_epic_requirement.md) | High-level goals, boundaries, repo & screen inventory |
| **Parent Epic** | `02_analysis_and_estimation.md` | [`template_02_epic_analysis.md`](../resources/templates/canonical/template_02_epic_analysis.md) | Multi-repo architecture, sub-tasks, dependency graph, total ET |
| **Parent Epic** | `03_verification_and_handover.md` | [`template_03_epic_verification.md`](../resources/templates/canonical/template_03_epic_verification.md) | Aggregated gates, sub-task matrix, E2E suite, combined handover |
| **Sub-Task** (`subtasks/<slug>/`) | `01`, `02`, `03` | Standard canonical templates (`template_01/02/03`) | Standard single-repo requirement, plan, and verification |

---

## 5. Epic Lifecycle, Feedback Loop & Scope Evolution

### 5.1 Lifecycle Flow
`00` Ticket -> Epic Triage (`>=2/5` triggers) -> Parent `01` + `02` -> **User Decomposition Gate** -> Scaffold `subtasks/<slug>/` -> Execute sub-tasks per dependency graph -> Parent `03` E2E verification -> Consolidated Handover -> Closure.

### 5.2 Feedback Handling (Delta Mode)
1. Synced parent feedback lands in `tasks/<EPIC-ID>/evidence/sync/feedback_ledger.json`.
2. Dispatch each defect to the owning `subtasks/<slug>/` (append `## 7. Delta Plan` in sub-task `02`, mark impacted criteria `[ ] RE-CHECK NEEDED` in sub-task `03`, verify with fresh proof).
3. Propagate status to Parent `03`: reset the affected sub-task row to `[ ] RE-CHECK NEEDED`, re-run Parent E2E once sub-task passes, then mark ledger items `addressed`.

### 5.3 Scope Evolution (Zero-Wipeout Law)
Never discard verified code or passing proofs in completed sub-tasks:
- **Sub-task Scoped Change**: Handle via `Delta Plan` inside that sub-task only.
- **Shared Contract Change**: Update Parent `02` contract section and mark both Provider and Consumer sub-tasks `[ ] RE-CHECK NEEDED`.
- **New Sub-Task Needed**: Add `<slug-new>` to Parent `02` (table, dependency graph, ET), get user approval, then scaffold `subtasks/<slug-new>/`.
