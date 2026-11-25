# Process Task Resources Catalog

Standardized, machine-readable artifacts, templates, test data fixtures, and evaluation rubrics supporting the end-to-end task lifecycle of `process-task`.

---

## Directory Architecture

```text
resources/
├── templates/                        # Reusable task documentation & handover templates
│   ├── canonical/                    # Baseline lifecycle templates (01, 02, 03)
│   │   ├── template_01_requirement.md
│   │   ├── template_02_analysis.md
│   │   ├── template_03_verification.md
│   │   ├── template_01_epic_requirement.md
│   │   ├── template_02_epic_analysis.md
│   │   └── template_03_epic_verification.md
│   ├── delta/                        # Feedback triage & multi-round delta plans
│   │   └── template_delta_plan.md    # 5-Bucket classification, root cause & 4-quadrant matrix
│   ├── handovers/                    # Standardized delivery comments
│   │   ├── template_pr_handoff_option_a.md       # PR / Tech Lead Handoff Block
│   │   └── template_qa_client_handover_option_b.md # End-User & QA Handover Comment
│   └── escalations/                  # Governance escalation templates
│       └── template_blocker_escalation.md        # Protocol A 4-part blocker report
├── data/                             # Adversarial QA & boundary test vectors
│   └── edge_cases/                   # Defect-revealing stress test vectors
│       ├── boundary_test_vectors.json # Extreme unbroken strings, unicode, RTL, emojis, negative prices
│       └── empty_states_fixtures.json # Empty cart, 0 search results, out-of-bounds pagination
└── rubrics/                          # Machine-readable evaluation criteria & checklists
    ├── evaluation_criteria.yaml      # 3-Lens heuristics (BA / Adversarial QA / UX)
    ├── aesthetic_inspection_rubric.yaml # Aspect ratio, typographic hierarchy, touch targets & CLS
    └── blast_radius_security_rubric.yaml # Secret leak detection & file drift containment rules
```

---

## Asset Directory Details

### 1. `templates/`
- **`templates/canonical/`**: Foundation templates copied during task scaffolding via `scripts/governance/scaffold_task.sh`. Contains both standard single-task templates and parent Epic templates for multi-repo / multi-domain initiatives.
- **`templates/delta/template_delta_plan.md`**: Structured template for Round 2+ feedback fixes. Enforces root-cause isolation, 5-bucket feedback triage, and 4-quadrant impact auditing to prevent "whack-a-mole" symptom patching.
- **`templates/handovers/`**:
  - `template_pr_handoff_option_a.md`: Formats Tier 1 machine receipts, file change breakdowns, and local proof when awaiting PR merge and staging deployment (`Archetype B`).
  - `template_qa_client_handover_option_b.md`: Formats polite, zero-emoji, non-technical instructions for QA and Clients once deployed on preview (`READY / PASS`).
- **`templates/escalations/template_blocker_escalation.md`**: Standardizes Protocol A external blocker reports (source, machine evidence, required action, parallel workaround).

### 2. `data/` (Adversarial Edge-Case Vectors)
Powers deterministic boundary and empty-state testing when live backend data is not yet provisioned or during QA stress sweeps:
- **`data/edge_cases/`**: Boundary test vectors (`boundary_test_vectors.json`, `empty_states_fixtures.json`) containing unbroken 250-character words, multi-language/RTL strings, emojis, zero/negative pricing, and 0-item states to ensure UI and logic resilience.

### 3. `rubrics/` (Evaluation Criteria)
Machine-readable rubrics loaded during Gate 1/2 reviews and verification:
- **`evaluation_criteria.yaml`**: The canonical 3-lens evaluation matrix (Business Analyst, Quality Assurance, UX / Consumer Sanity).
- **`aesthetic_inspection_rubric.yaml`**: Visual criteria enforcing $\le 0.15$ aspect ratio distortion, $\ge 44\text{px}$ touch targets, zero horizontal scroll, and design token conformity.
- **`blast_radius_security_rubric.yaml`**: Pre-check Gate 2 rules against secret leakage and undeclared file mutations.
