# Process Task Helper Scripts Catalog

Modular, deterministic utility scripts supporting the 3-lens execution and verification lifecycle of `process-task`.

---

## Directory Architecture

```text
scripts/
├── pt.py             # Unified CLI orchestrator (init, check-local, check-ui, handover)
├── syntax/           # Template syntax & markup AST linters (Liquid, Handlebars, etc.)
├── visual/           # Visual regression, responsive screenshots, CSS DNA & .browser/ CDP helper
├── security/         # Blast radius audit, credential leak detection & path governance
├── network/          # API & cache contract validation, HTTP headers & JSON Schema verification
├── governance/       # Task lifecycle, scaffolding, health auditing, handover linter & toolchain detection
├── git/              # Git branch preflight, working diff fingerprinting & repository hygiene
└── runners/          # Unified multi-stage execution pipelines (Tier 1 local health runner)
```

---

## Subdirectory Details

### 1. `syntax/` (Template & Markup Linters)
Dedicated to static syntax parsing, tag balancing, and schema validation across e-commerce and web template engines.
- [`lint_template_syntax.py`](syntax/lint_template_syntax.py):
  - Validates Shopify Liquid (`{% tag %}`, `{{ var }}`) and BigCommerce Stencil Handlebars (`{{{ var }}}`, `{{#if}}`).
  - Audits tag balancing (`{% if %}` / `{% endif %}`, `{% form %}` / `{% endform %}`, `{% paginate %}` / `{% endpaginate %}`).
  - Validates embedded `{% schema %}` JSON blocks in Shopify sections.
  - Catches spaced end tags (`{% end if %}`) and template-breaking syntax before pushing.
  - Supports `--git-diff` to lint only changed files in milliseconds.

### 2. `visual/` (Visual & Aesthetic Verification)
Automated visual QA, headless Chrome CDP automation, and visual regression detection.
- [`assert_runtime_geometry.js`](visual/assert_runtime_geometry.js): Spatial geometry & runtime defect assertion engine (derived from the real-world case study where code is deployed to remote but still breaks at runtime). Asserts relative vertical order (`--order "selA above selB"`), row packing without premature wrapping (`--nowrap "items" --count N`), single-line badge text (`--single-line "badge"`), and executes Dual-Context sweeps across mobile (375px) and desktop (1440px) to catch cross-viewport side-effects.
- [`audit_ui_page.js`](visual/audit_ui_page.js): Audits horizontal overflow (X scroll leaks), broken images, distorted aspect ratios, touch target sizing ($\ge 44\text{px}$), and unhandled JS errors. Supports component-scoped auditing via `--selector`.
- [`capture_responsive_viewports.sh`](visual/capture_responsive_viewports.sh): Captures responsive snapshots across mobile (360px–430px), tablet (768px), and desktop (1440px) using declarative presets from `presets/responsive_viewports.json`.
- [`diff_visual_snapshots.py`](visual/diff_visual_snapshots.py): Computes pixel-level mismatch percentages between baseline and candidate screenshots, highlights bounding boxes of layout shifts, and creates side-by-side tri-panel proof images.
- [`sanitize_browser_session.js`](visual/sanitize_browser_session.js): Purges preview cookies (`preview_theme_id`), asserts live theme role (`role === "main"`), clears session storage, and dismisses obstructing cookie banners or popups before capturing clean visual proof.
- [`extract_reference_styles.js`](visual/extract_reference_styles.js): Inspects live canonical UI components via Chrome CDP and extracts computed typography, spacing, dimensions, and colors for DNA Anchoring.

### 3. `security/` (Security & Blast Radius Governance)
Guards against repository pollution, secret leaks, and unapproved core modifications.
- [`audit_blast_radius.py`](security/audit_blast_radius.py): Pre-check Gate 2 auditor. Scans working diff for API tokens, secret keys, passwords, and private certificates based on `config/security_rules.json`. Verifies modified files against planned files in Section 3 of `02_analysis_and_estimation.md`.

### 4. `network/` (API & Cache Contracts)
Automated assertions for backend APIs, microservices, and CDN edge caching.
- [`probe_remote_receipt.py`](network/probe_remote_receipt.py): Task-scoped Remote Preview & CDN Cache Probe Gatekeeper. Analyzes git diff, extracts modified assets or template DOM markers, polls remote preview with cache-busting headers (max 30s with smart backoff), asserts theme ID matching, and ensures clean preview sessions before visual verification.
- [`audit_api_contract.py`](network/audit_api_contract.py): Executes HTTP/REST/GraphQL requests, asserts status codes, latency thresholds, CDN cache headers (`cf-cache-status`, `age`), and payload schema compliance against `schemas/api_receipt.schema.json`.

### 5. `governance/` (Task Lifecycle & Handover Auditing)
Orchestration of canonical task files (`01`, `02`, `03`), project discovery, and quality gates.
- [`detect_toolchain.py`](governance/detect_toolchain.py): Instantly detects framework (Shopify, BigCommerce, Next.js, Nuxt, Laravel, etc.), package manager, recommended build/lint/test commands, and deploy archetypes in $<15\text{ms}$.
- [`audit_task_health.py`](governance/audit_task_health.py): Evaluates task completion, canonical file hygiene, evidence veracity, and status synchronization.
- [`lint_handover.py`](governance/lint_handover.py): Validates QA/Client handover comments against skill conventions (zero emoji, non-technical steps, specific test links, action required blocks).
- [`scaffold_task.sh`](governance/scaffold_task.sh): Bootstraps task directory tree and canonical templates (`01_requirement.md`, `02_analysis_and_estimation.md`, `03_verification_and_handover.md`).
- [`triage_feedback.py`](governance/triage_feedback.py): Ingests stakeholder feedback items and generates structured Delta Plans conforming to `schemas/feedback_ledger.schema.json`.

### 6. `git/` (Git Preflight & Diff Integrity)
Ensures repository safety and reproducible verification state.
- [`diff_fingerprint.sh`](git/diff_fingerprint.sh): Generates a deterministic revision hash combining the base git commit and SHA-256 of all unstaged, staged, and untracked changes.
- [`git_preflight.sh`](git/git_preflight.sh): Validates working branch alignment, upstream sync, and working directory cleanliness before development begins.

### 7. `runners/` (Execution Pipelines)
Unified runners combining multiple checks into standard verification gates.
- [`verify_tier1.sh`](runners/verify_tier1.sh): Executes local build, linter, type-check, tests, and syntax verification (`scripts/syntax/lint_template_syntax.py`), formatting outputs for Section 2 of `03_verification_and_handover.md`.

---

## Guidelines for Adding Future Scripts

When introducing new helper scripts:
1. **Choose the Matching Domain Subdirectory**:
   - Template/markup parsers $\rightarrow$ `scripts/syntax/`
   - UI/DOM/visual/screenshot tools $\rightarrow$ `scripts/visual/`
   - Access control/secrets/drift audit $\rightarrow$ `scripts/security/`
   - Network/HTTP/API/GraphQL tools $\rightarrow$ `scripts/network/`
   - Task lifecycle/handover/triage $\rightarrow$ `scripts/governance/`
   - Git/worktree/commit tools $\rightarrow$ `scripts/git/`
   - Multi-stage runners $\rightarrow$ `scripts/runners/`
2. **Relative Path Resolution**:
   - Use two levels up (`../../presets/`, `../../config/`, `../../schemas/`, `../../resources/`) to access skill root assets.
3. **Register in `skill.json`**:
   - Add tool definition with appropriate `entrypoint`, `description`, and `args`.
4. **Generalization Rule**:
   - Zero hardcoded client or store names in code or documentation. Use declarative configs or runtime CLI arguments.
