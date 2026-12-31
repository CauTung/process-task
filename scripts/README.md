# Process Task Helper Scripts Catalog

Modular, deterministic utility scripts supporting the 3-lens execution and verification lifecycle of `process-task`.

---

## Directory Architecture

```text
scripts/
├── pt.py             # Unified CLI orchestrator (init, preflight, feedback, check-local, check-ui, check-perf, check-api, check-db, handover, restore, stats, doctor)
├── syntax/           # Template syntax & markup AST linters (Liquid, Handlebars, etc.)
├── visual/           # Visual regression, Web Vitals/leak CDP profiler, responsive screenshots & CSS DNA
├── perf/             # Multi-layer performance & leak profiler (Web, CLI/Docker bench, bundle/image delta, container stats)
├── data/             # Zero-downtime DB migration lock analyzer, read-only EXPLAIN ANALYZE & pool/lock health
├── security/         # Blast radius audit, credential leak detection & stack-agnostic diff risk scanner
├── network/          # REST/GraphQL contract, breaking-change diff, auth guard & burst load testing
├── governance/       # Task lifecycle, Docker health, scaffolding, health auditing, handover linter & toolchain detection
├── git/              # Git branch preflight, working diff fingerprinting & repository hygiene
└── runners/          # Unified multi-stage execution pipelines (Docker-aware, multi-stack Tier 1 runner)
```

---

## pt.py Task-Signal Flag Matrix

| Task Signal in `00` / `01` / ACs | Required `pt.py` Flags |
| :--- | :--- |
| Responsive UI / carousel / sticky / drawer / PDP *(default)* | `check-ui` (Dual-Fresh `375px` + `1440px` + passive CLS + `broken_videos`; auto `BROWSER_TMP_PROFILE=1` on `--mode live` & Live diff; `--persistent-profile` for B2B live auth) |
| Pure CSS/copy tweak on 1 viewport (`FAST` only) | `check-ui --single-load` or `--viewport 375\|1440` (~5s) |
| Toggle / hover / modal / keyboard / scroll | `check-ui --action`: `click:<sel>`, `hover:<sel>`, `press:Escape`, `scroll-y:<px>`, `type:<sel>=<v>`, `wait:<ms>` + `--expect-visible`/`--expect-hidden`/`--expect-text`/`--assert-scroll-preserved` |
| AJAX / SPA / Empty-data / Live isolation | `check-ui --assert-no-reload` / `--expect-absent "<sel>"` |
| Analytics / GA4 / `dataLayer` / Geometry | `check-ui --expect-event "<name[:count]>"` / `--order` / `--nowrap --count N` / `--single-line` |
| Multi-step UX / Batch sweep (5–25 URLs) | `check-ui --flow evidence/.probes/ux_flow_<name>.{js,mjs}` / `--urls-file evidence/.probes/urls.txt` |
| Design-Oracle parity / Boundary widths | `check-ui --oracle-url <U> --oracle-selectors "body,h1,.btn" --breakpoints 640,641,900,901,1100,1101` |
| Perf / CWV / Leak / Bundle / Docker RAM | `check-perf --url <U> --compare-live [--mobile-throttle] [--block-third-party] [--leak-cycles 5]` / `--cmd "..." --baseline-cmd "..."` / `--bundle --docker-stats` |
| REST / GraphQL / AuthZ / Race / GTM | `check-api <U> [--auth-matrix m.json] [--race-once 5] [--baseline-url <B>] [--probe-auth-guard] [--runs 20]` / `--gtm-live <L> --gtm-staging <S>` |
| DB Migration / SQL / ORM / Query perf | `check-db [--explain "SELECT ..."] [--db-health] [--docker-service SVC]` |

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
- [`check_ui_bundle.js`](visual/check_ui_bundle.js) + [`_cdp_helper.js`](visual/_cdp_helper.js): Primary **Dual-Fresh** CDP verification engine (independent Mobile `375px` + Desktop `1440px` loads, 1-shot remote receipt, `click`/`hover`/`press`/`scroll-y` actions, `--expect-visible`/`--expect-hidden`/`--assert-scroll-preserved`/`--assert-no-reload`/`--expect-event`, passive CLS, multi-URL Batch Sweep, and Auto Live Baseline Diff).
- [`audit_web_vitals.js`](visual/audit_web_vitals.js): CDP Core Web Vitals & leak profiler (warmup + N-run `p50/p95/CV%` for TTFB/FCP/LCP/CLS/TBT, render-blocking & duplicate requests, before/after live delta, and `K`-cycle GC heap/DOM/event-listener leak detection).
- [`assert_runtime_geometry.js`](visual/assert_runtime_geometry.js): Spatial geometry & runtime defect assertion engine (derived from the real-world case study where code is deployed to remote but still breaks at runtime). Asserts relative vertical order (`--order "selA above selB"`), row packing without premature wrapping (`--nowrap "items" --count N`), single-line badge text (`--single-line "badge"`), and executes Dual-Context sweeps across mobile (375px) and desktop (1440px) to catch cross-viewport side-effects.
- [`audit_ui_page.js`](visual/audit_ui_page.js): Audits horizontal overflow (X scroll leaks), broken images, broken videos, distorted aspect ratios, touch target sizing ($\ge 44\text{px}$), and console errors. Supports component-scoped auditing via `--selector`.
- [`capture_responsive_viewports.sh`](visual/capture_responsive_viewports.sh): Captures responsive snapshots across mobile (360px–430px), tablet (768px), and desktop (1440px) using declarative presets from `presets/responsive_viewports.json`.
- [`diff_visual_snapshots.py`](visual/diff_visual_snapshots.py): Computes pixel-level mismatch percentages between baseline and candidate screenshots, highlights bounding boxes of layout shifts, and creates side-by-side tri-panel proof images.
- [`sanitize_browser_session.js`](visual/sanitize_browser_session.js): Launches an isolated throwaway `BROWSER_TMP_PROFILE=1` session on `--mode live` (or strips only preview cookies under `--persistent-profile`, never wiping `.browser/profile` logins), asserts live theme role (`role === "main"`), and dismisses obstructing overlays before capturing clean visual proof.
- [`extract_reference_styles.js`](visual/extract_reference_styles.js): Inspects live canonical UI components via Chrome CDP and extracts computed typography, spacing, dimensions, and colors for DNA Anchoring.

### 3. `perf/` & `data/` (Performance, Memory & Database Safety)
Stack-agnostic, Docker-first performance benchmarking and zero-downtime database safety gates.
- [`audit_performance.py`](perf/audit_performance.py): Orchestrates browser Web Vitals/leak profiling (`--url`), host or Docker service CLI micro-benchmarking (`--cmd`, `--baseline-cmd`, `--docker-service`), bundle/artifact/Docker image size diffing (`--bundle`, `--artifact`, `--docker-image`), and Docker container CPU/RAM/PID burst profiling (`--docker-stats`, `--burst-url`).
- [`audit_db_safety.py`](data/audit_db_safety.py): Audits SQL/Prisma migrations for zero-downtime lock hazards, runs strictly read-only `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` inside auto-detected Docker Postgres/MySQL/MariaDB or SQLite databases, and checks live connection pool saturation & lock waits (`--db-health`).

### 4. `security/` (Security, Diff Quality & Blast Radius Governance)
Guards against repository pollution, secret leaks, unapproved core modifications, and common runtime anti-patterns.
- [`audit_blast_radius.py`](security/audit_blast_radius.py): Pre-check Gate 2 auditor. Scans working diff for API tokens, secret keys, passwords, and private certificates based on `config/security_rules.json`. Verifies modified files against planned files in Sections 1–3 of `02_analysis_and_estimation.md` (with multi-repo prefix matching).
- [`audit_diff_quality.py`](security/audit_diff_quality.py): Stack-agnostic `+`-line diff risk & anti-hardcoding scanner catching SQL string interpolation, shell injection, N+1 I/O in loops, missing HTTP timeouts, swallowed exceptions, sync I/O in handlers, `SELECT *`, and Brownfield-aware anti-hardcoding `WARN`s (hardcoded URLs/origins, fabricated default fallbacks, entity IDs/thresholds, CSS hex colors outside tokens, localized UI copy; supports `pt-ignore` suppression).

### 5. `network/` (API, GraphQL & Cache Contracts)
Automated assertions for backend APIs, microservices, and CDN edge caching.
- [`probe_remote_receipt.py`](network/probe_remote_receipt.py): Task-scoped Remote Preview & CDN Cache Probe Gatekeeper. Analyzes git diff, extracts modified assets or template DOM markers, polls remote preview with cache-busting headers (max 30s with smart backoff), asserts theme ID matching, and ensures clean preview sessions before visual verification.
- [`audit_api_contract.py`](network/audit_api_contract.py): Executes REST/GraphQL requests with dot-path field assertions (`--expect-field`), deep JSON breaking-change diffing (`--baseline-url`/`--baseline-json`), adversarial auth & stack-trace leak probing (`--probe-auth-guard`), AuthZ/IDOR role matrix (`--auth-matrix`), Barrier race-condition hammer (`--race-once`), concurrent burst latency (`p50/p95/p99` + auto warmup), CDN cache checks, and secret header redaction.
- [`diff_gtm_containers.py`](network/diff_gtm_containers.py): Extracts and diffs embedded GTM `resource` JSON (DataLayer variables, Custom JS, tag events) between Live and Staging containers to prevent staging-pass / production-fail tracking mismatches.

### 6. `governance/` (Task Lifecycle, Docker Health & Handover Auditing)
Orchestration of canonical task files (`01`, `02`, `03`), project discovery, Docker stack health, and quality gates.
- [`audit_docker_health.py`](governance/audit_docker_health.py): Read-only Docker container inspector catching `OOMKilled`, `unhealthy`, restart loops, non-zero exits, and crash signatures in recent container logs.
- [`audit_shopify_fleet.py`](governance/audit_shopify_fleet.py): Multi-project Shopify theme governance & toolchain auditor (`--root` defaults to `PT_WORKSPACES_ROOT`, `config/local.json`, or `cwd`).
- [`detect_toolchain.py`](governance/detect_toolchain.py): Instantly detects framework (Shopify, BigCommerce, Next.js, Nuxt, Laravel, etc.), package manager, recommended build/lint/test commands, and deploy archetypes in $<15\text{ms}$.
- [`audit_task_health.py`](governance/audit_task_health.py): Evaluates task completion, canonical file hygiene, evidence veracity, and status synchronization.
- [`lint_handover.py`](governance/lint_handover.py): Validates QA/Client handover comments against skill conventions (zero emoji, non-technical steps, specific test links, action required blocks).
- [`scaffold_task.sh`](governance/scaffold_task.sh): Bootstraps task directory tree and Phase A–B canonical templates (`01_requirement.md`, `02_analysis_and_estimation.md`; `03_verification_and_handover.md` is created lazily on Phase C `pt.py check-*` or via `--with-03`).
- [`triage_feedback.py`](governance/triage_feedback.py): Ingests `task-sync` `feedback_ledger.json` items (`comment`, `attachment_added`, `description_change`), resolves/classifies items into the 5 canonical buckets (`--resolve`, `--bucket`, `--round`), and generates structured Delta Plans conforming to `schemas/feedback_ledger.schema.json`.

### 9. Schemas, Config & Presets
- **Schemas**: `schemas/api_receipt.schema.json`, `schemas/audit_receipt.schema.json`, `schemas/blast_radius_receipt.schema.json`, `schemas/feedback_ledger.schema.json`, `schemas/visual_diff_receipt.schema.json`.
- **Config & Presets**: `config/default_thresholds.json`, `config/security_rules.json`, `config/task_lifecycle.yaml`, `config/local.example.json` (copy to gitignored `config/local.json` for optional machine-local `workspaces_roots` / `archive_dir`), `presets/responsive_viewports.json`.

### 7. `git/` (Git Preflight & Diff Integrity)
Ensures repository safety and reproducible verification state.
- [`diff_fingerprint.sh`](git/diff_fingerprint.sh): Generates a deterministic revision hash combining the base git commit and SHA-256 of all unstaged, staged, and untracked changes.
- [`git_preflight.sh`](git/git_preflight.sh): Validates working branch alignment, upstream sync, and working directory cleanliness before development begins.

### 8. `runners/` (Execution Pipelines)
Unified runners combining multiple checks into standard verification gates.
- [`verify_tier1.sh`](runners/verify_tier1.sh): Multi-stack, Docker-aware (`--docker-service`) local quality gate running build, linter, type-check, unit tests (Node/TS, PHP, Python, Go, Rust, Dart/Flutter), template syntax lint, diff quality scan, and read-only Docker health audit.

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
