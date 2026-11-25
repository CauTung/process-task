# [<EPIC_ID>] <Epic Title> (Epic Overview)
<!-- Used for Parent Epic task (01_requirement.md). Detailed AC/BA/QA/UX criteria reside inside subtasks/<slug>/01_requirement.md. -->

## 1. Context & Epic Overview
- **Epic ID**: <EPIC_ID>
- **Title**: <Epic Title>
- **Target Repositories / Workspaces**: <List affected repos, e.g. store-stencil, store-integration, store-checkout>
- **Base Branches**: <List base branch per repo, e.g. staging or master>
- **Figma / Design Reference**: <Figma URL or links to design images in images/>
- **Execution Profile**: `EPIC`
- **Date Created**: YYYY-MM-DD
- **Status**: [IN PROGRESS — Pending Decomposition | IN PROGRESS — Sub-Tasks Executing | PRE-CHECK PASS (Awaiting Deploy) | COMPLETED]

## 2. Epic Business Scope & System Goals
- **Business Objectives**: High-level business outcomes this Epic delivers from stakeholder / client perspective.
- **In-Scope Boundaries**: What belongs to this Epic across all affected repositories.
- **Out-of-Scope Boundaries**: Explicit exclusions to preserve blast radius and prevent scope creep.

## 3. High-Level Screen & Domain Inventory
- **Impacted Systems / Domains**:
  - `Domain / Repo 1`: <e.g. Backend ERP Integration — Account Hierarchy & Customer Number Mapping>
  - `Domain / Repo 2`: <e.g. Buyer Portal & Checkout — Masquerade Context & Payment Guard>
  - `Domain / Repo 3`: <e.g. Stencil Theme — Header UI, Postcode Selector, Mobile Menu>
- **Screen Inventory**: List of all user-facing screens / pages added or modified.

## 4. External Dependencies & Preconditions
- **Third-Party Services**: <ERP, Payment Gateways, Carrier APIs, Auth providers>
- **Client Admin Preconditions**: <Configurations or data client must supply>
- **Cross-Task Dependencies**: <e.g. depends on TASK-202 fix for warehouse helpers>
