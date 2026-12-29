# Verification Matrix & Multi-Platform Evidence Standards

This reference defines the environmental Definitions of Done (Tier 1 vs Tier 2), platform/caching traps, and multi-platform evidence standards referenced by [`SKILL.md`](../SKILL.md).

---

## 1. Environmental Definition of Done (Tier 1 Local vs Tier 2 Remote)

### Tier 1: Done Local (Precondition for Git Commit & Branch Push)
- **Compilation & Types**: Clean build and type-check (`tsc`, PHP lint, static analysis), distinguishing newly introduced warnings from pre-existing baseline warnings.
- **Code Hygiene**: Passes project-configured Linter (ESLint, Prettier, Stylelint, PHPCS).
- **Automated Tests**: Scoped unit, integration, or headless tests passing (skip compiler/test runner only for pure documentation/static text tasks with `N/A` reason).
- **Local Runtime & Blast Radius Audit**: Verified on local runtime across target viewports/inputs; `git status` / `git diff` confirms only scoped files were modified and all temporary debug logs were removed.
- **Branch Action Authorization**: Achieving Tier 1 Done Local authorizes proposing `git add` / `git commit` / `git push` on the feature branch (or outputting the **Option A: PR / Tech Lead Handoff Block** for Archetype B CI/CD workflows; exempt for QA-only client profiles configured in `config/local.json` — write only `evidence/changelog/qa_handover.md`).

### Tier 2: Done Remote (Mandatory for Final Task Completion & QA Handover across 5 Archetypes)
- **Archetype A — Direct Preview Push (Shopify Themes, Stencil Themes)**:
  - Push code directly to designated preview theme/channel per `AGENTS.md` (e.g. `shopify theme push --theme <ID>` or `stencil push`). Confirm remote asset receipt (asset timestamps/build hashes) and visually verify runtime ACs on live preview URL with required data preconditions (inventory > 0, customer tags, markets) before issuing `VERDICT: READY / PASS`.
- **Archetype B — PR-Gated CI/CD Staging (Modern Headless Next.js, React, Monorepos)**:
  - Halt at Deploy Stop-Gate after Tier 1 (`VERDICT: PRE-CHECK PASS — LOCAL VERIFIED; AWAITING PR MERGE & CI/CD DEPLOY`) and output **Option A (PR / Tech Lead Handoff Block)** (for QA-only client profiles configured in `config/local.json`, skip Option A `handover.md` and internal tracker drafts — output only `evidence/changelog/qa_handover.md`). Following PR merge and CI/CD deploy, re-verify on the live remote Staging URL to confirm edge caches (Vercel, CloudFront), env vars, and auth states before issuing `VERDICT: READY / PASS` and generating Option B Final QA Handover (`qa_handover.md` for QA-only client profiles).
- **Archetype C — AWS Serverless Cloud IaC (SST, Serverless Framework, Lambda, Fastify)**:
  - Local verification via unit/integration tests and edge-case vectors (`resources/data/edge_cases/`). For remote testing, deploy to staging stage (`npx sst deploy --stage <stage>`), confirm API Gateway route registration, SQS worker processing, and payment/IPN webhooks before final sign-off.
- **Archetype D — Adobe Commerce Cloud / Magento 2 Enterprise (`.magento.app.yaml`, ece-tools)**:
  - Local Tier 1 via `php bin/magento setup:di:compile` and `php -l`. Staging deployment gated by Bitbucket/GitHub CI/CD pipelines. Remote verification must assert Varnish/Fastly cache purges, Elasticsearch indexing, and B2B pricing tier visibility.
- **Archetype E — Developer CLI & Automation Engines (Python Tooling, Task Sync, Daemons)**:
  - Local verification via test suite (`pytest`, `python3 -m unittest`) and edge-case fixtures (`resources/data/edge_cases/`). Mark Tier 2 `N/A (Local / CLI Tooling)` ONLY when tool has zero remote web host; otherwise verify cron trigger and API token authentication.

---

## 2. Blast Radius & System Protection Guards

- **Core & Shared Layout Isolation**: Base layouts, root wrappers, global API interceptors, and DB models are strictly protected. Prefer isolated, scoped components/hooks and scoped styles (CSS Modules, BEM, Tailwind boundaries) over global overrides.
- **Integration & Telemetry Continuity**: Preserve public props, schema fields, DOM attributes, and existing analytics/webhook/telemetry triggers (`dataLayer.push`, GTM).
- **Third-Party Coexistence**: Cross-check `AGENTS.md` and `tasks/CONSTRAINTS.md` for third-party scripts/apps to ensure in-scope changes introduce zero unhandled exceptions.

---

## 3. Real-World Preconditions, Viewport & Caching Traps

1. **Preconditions First Order**: When behavior diverges, verify in strict order: (1) Remote build/preview asset receipt, (2) Data/state preconditions (auth, role, active records, inventory > 0, market/currency), (3) Application code logic.
2. **Viewport & Client Traps**:
   - *iOS WebKit / Safari*: Avoid raw `100vh` on mobile drawers/modals (overflows under Safari toolbars); use `100dvh` or CSS variables. Ensure input `font-size >= 16px` to prevent unwanted iOS auto-zoom.
   - *Sticky & Stacking Contexts*: Do not combine `position: sticky` with `overflow: hidden` on parent containers.
   - *Touch Ergonomics*: Ensure mobile tap targets respond cleanly without tap delay or horizontal overflow across the 360px–430px range (verified at 375px compact anchor, minimum 44x44px per target).
3. **Caching & CDN Realities**: Query strings (`?v=...`) or incognito windows do not guarantee bypassing edge caches. Inspect response headers (`cf-cache-status`, `x-cache`, `age`, `etag`) and asset timestamps.
4. **Clean-Slate Fallback Trap (Zero-Data Reality)**: When verifying fallback mechanisms (e.g. alt text fallback when primary metafields/APIs are missing), testing against records with partial or legacy metadata is invalid. Verification MUST be executed in a 100% clean-slate state (all primary and legacy fields completely stripped). Residual legacy fields mask broken fallback gates.

---

## 4. Multi-Platform Evidence Standards

Every `PASS` in `03_verification_and_handover.md` Section 3 requires fresh, raw machine proof matching the platform:

- **Web UI & Interactive Components**:
  - Target URL, tested viewports (Core Anchors: Mobile `375px`, Desktop `1440px`; Multi-Device Sweep: `360px–430px`), and runtime screenshot saved strictly in `tasks/<TASK_DIR>/evidence/screenshots/r<round>_<ac_id>_<viewport>.png` (linked as `evidence/screenshots/...`).
  - **Tooling Hierarchy (STRICT PRIORITY: `repo-browser-session` first)**:
    1. *Primary / First-Choice (`repo-browser-session` + `pt.py check-ui`)*: Always check/start the repo's isolated `.browser/bin/chrome.sh` first (scaffold via `repo-browser-session/scripts/scaffold-browser-session.sh` when `.browser/` is missing). Run `$PT check-ui` (zero-Playwright WebSocket CDP engine driving `.browser/bin/chrome.sh`, auto-loading `repo-browser-session/scripts/core.mjs` for `--snapshot`, `--annotate`, `@eN` refs, occlusion diagnostics, and early auth/CAPTCHA gate detection; auto `BROWSER_TMP_PROFILE=1` on `--mode live` & Live diff; pass `--persistent-profile` only for authenticated B2B live sessions). For targeted single-shot probes, diff snapshots, or bulk Admin checks, run `repo-browser-session/scripts/run-cdp-check.mjs` with `--task-dir <TASK_DIR> --receipt-out tasks/<TASK_DIR>/evidence/.probes/<name>.json`.
    2. *Fallback ONLY when `repo-browser-session` is unavailable or interactive DevTools inspection is explicitly needed*: `chrome-devtools-mcp` (`navigate_page`, `resize_page`, `take_screenshot`, `evaluate_script`, `list_console_messages`) or `/browser`.
    3. *Script Exceptions (Reusable `ux_flow_*.{js,mjs}` in `tasks/<TASK_DIR>/evidence/.probes/`)*: Authorized for (a) 10+ page multi-viewport sweeps, (b) telemetry/network interception (`dataLayer.push`, GraphQL), (c) 20+ field form entry, (d) complex session/cookie pre-seeding, or (e) synchronized visual diffing. Export `async ({ send, cdp, setViewport, runActions, url, captureSnapshot, diffSnapshot, clickRef, fillRef, checkActionability, withAnnotatedOverlay }) => [...]` for `pt.py check-ui --flow ...` (never `npm install playwright-core` in `scratch/`; if standalone Playwright CDP is required, reuse `repo-browser-session/scripts/cdp-connect.mjs`). One-off scratch scripts MUST live in `brain/<conversation-id>/scratch/`, never inside `tasks/`.
  - **Aesthetic & Proportional Verification Gate (Beyond Boolean Assertion)**:
    - Boolean assertion (`count === 4`, `topA < topB`, `element.exists = true`) proves only structural syntax, NOT visual acceptance. Every UI acceptance requires:
      a. *Aspect Ratio & Media Fidelity*: Zero distorted, stretched, or compressed media (`object-fit: cover/contain` with strict preservation of expected aspect ratios).
      b. *Grid & Flow Resilience (Zero Orphan Wraps)*: Test across a realistic responsive viewport range (mobile 360px–430px, tablet 768px–1024px, desktop 1280px–1920px). Grid items, button rows, tag lists, and size pills must not wrap into awkward single-item orphan lines unless explicitly fluid.
      c. *Typographic Scale & Truncation*: Heading and body font sizes must align with established design system scales; multi-line labels must be resiliently constrained (e.g. `line-clamp`, `text-overflow: ellipsis`) to prevent container overflow.
      d. *Zero Layout Shift (CLS) & Dynamic Resilience*: Visual stability during page load, image render, dynamic scroll (address bar hide/show), and interaction transitions.
  - **Canonical Reference Comparison (DNA Anchoring)**:
    - When extending an existing UI or matching an established pattern (e.g. catalog cards, list items, headers, filters), never style in a vacuum. Inspect the reference component's computed CSS (`window.getComputedStyle`: `font-size`, `font-weight`, `line-height`, `letter-spacing`, `padding`, `gap`, `aspect-ratio`, `background-color`, `border-radius`, `box-shadow`) and verify that the implementation adheres to these extracted tokens or shared design tokens.
  - **Intermediate State & Sibling Proof**: Include DOM inspection traces (`evaluate_script` checking `textContent`/`innerHTML`) across option/swatch clicks confirming adjacent sibling elements (price, badge, stock) do not corrupt or leak raw HTML tags.
  - **Zero-Obstruction Law**: Dismiss or strip all overlays/popups (modals, newsletter bars, cookie consent) before screenshotting; obscured screenshots are invalid.
- **Backend APIs & Microservices**:
  - Exact `curl` / HTTP request (headers + payload), actual HTTP status code (`200 OK`, `400 Bad Request`, etc.), raw JSON response snippet, and relevant application log lines (or execute [`scripts/network/audit_api_contract.py`](../scripts/network/audit_api_contract.py) `--url <URL> --expect-status <CODE> --check-cache` to generate machine receipts adhering to [`schemas/api_receipt.schema.json`](../schemas/api_receipt.schema.json)).
- **Analytics, Telemetry & Tracking Integrations**:
  - *Outbound Dispatch Proof Over In-Memory Arrays*: Inspecting in-memory `window.dataLayer` objects alone is insufficient when no active tag manager container (`GTM-*`) is mounted on the page to consume them. Verification MUST capture either the actual outbound network beacon leaving the browser to the destination endpoint (e.g., `/g/collect`, `/tr`, `/track`) OR confirm an active tag container / Web Pixel subscriber forwarding the event.
  - *Live Stack & QA Extension Parity*: Emit events in the exact signal format observed by the active telemetry stack and standard QA inspection extensions (e.g., calling `gtag('event', ...)` alongside `dataLayer.push({ event: ... })` when native `gtag` is active without a GTM container, never relying on QA typing console snippets).
  - *No Mock Substitution for Runnable Browser Flows*: Local/VM unit harnesses may verify error, retry, and storage-fault edge cases, but MUST NEVER replace live browser E2E proof for runnable user journeys (completion, refresh deduplication, and repeat/retake actions).
- **CLI Tools & Automation Scripts**:
  - Exact command executed, exit code (`0` vs non-zero for negative tests), and verbatim stdout/stderr snippet.
- **Core Libraries & Refactoring**:
  - Test runner command + summary output (`npm test`, `vitest`, `pytest`, `phpunit`) and confirmation of preserved public interface signatures.
- **Dynamic, Negative & Performance Evidence**:
  - Static screenshots only prove a single instant; proving loading lifecycles, duplicate-request suppression, or retry mechanics requires network/console traces or test assertions.
  - Performance criteria require a measured baseline, profiler/tool output (e.g. LCP trace), and stakeholder-approved threshold (never invent arbitrary timing targets).
- **Evidence Hygiene & Redaction**:
  - Always mask/redact API keys, passwords, bearer tokens, customer emails/phones, and financial PII in screenshots and logs before saving to `evidence/`.

---

## 5. Field Reality Protocols & Pragmatic Code Hygiene

### Protocol A (External Blocker Escalation)
On 3rd-party/token/outage/approval blockers, NEVER mock data to fake-pass. Set status to `BLOCKED` in `01` & `03` and complete the 4-part Blocker Log in Section 1.4 of `03`:
1. *Blocker Source*: Vendor, missing client permission, or external outage.
2. *Technical Evidence*: cURL error, HTTP status code, or machine logs.
3. *Action Required by*: Designated party (Client, Lead, 3rd-party support).
4. *Parallel Workaround*: Specific decoupled tasks that can proceed in the interim.

### Protocol B (Test Data Hygiene & Client Preconditions)
- **Dev Test Data Cleanup**: Delete or archive/draft all dev test data (accounts, test orders, variants, vouchers) on Staging/Preview post-test.
- **Client Configuration Handover**: Clearly document required merchant/admin setup (exact steps, Admin URL, sample input, rationale) in Section 1.3 & 5 of `03` (`Action Required from Client`).

### Protocol C (Pre-existing Defect Isolation)
- Never fix unrelated legacy bugs on touched screens.
- Prove pre-existence on `HEAD~1` or Production baseline.
- Log in `Pre-existing / Out-of-Scope Defects` in `02` & `03`, and advise PM/Client to open a separate ticket to preserve the current task's blast radius.

### Protocol D (Common-Sense Guardrails & Pragmatic Code Hygiene)
1. **Defensive Guardrails**: Enforce input validation, 4 UI states (Loading skeleton, Empty, Error retry, Success), and zero hardcoded secrets/PII logs ("Ticket didn't mention it" is strictly rejected).
2. **Greenfield vs Brownfield**:
   - *Greenfield (New features/modules built from scratch)*: 100% data-driven architecture. Never hardcode content, promotional thresholds, configuration, or business values; source dynamically from schemas, settings, translation files, or backend contracts.
   - *Brownfield (Legacy/existing codebases)*: Prioritize pragmatic consistency. When modifying existing files following hardcoded patterns, maintain existing local conventions to keep diffs surgical and prevent regression, unless explicitly tasked with refactoring.
3. **Zero Fabricated Defaults**: Never invent artificial default fallback values (such as fake variant sizes, mockup copy, or placeholder badges) when backend/API data is absent. Adapt or omit the UI element gracefully instead.
4. **Broken Spec / Figma Escalation**: If Spec or Figma is broken or contradictory (ADR Delta), STOP coding, cite machine proof, propose an alternative, and obtain user sign-off.
5. **End-to-End Fallback Autonomy**: When implementing a fallback data source (e.g. DOM/alt text when metadata is absent), the entire execution chain must honor the fallback path. Outer visibility gates (`show_*`), containers, and downstream label generators must never retain hard dependencies on primary or legacy sources.

### Protocol E (Holistic Delta Fix & Anti-Whack-A-Mole Law)
When addressing UAT/client feedback or defect reports, never apply narrow single-property patches in isolation. Declaring a delta fix complete mandates evaluating the **4-Quadrant Permutation Matrix**:
1. *Viewport Spectrum*: Mobile (360px–430px) ↔ Tablet (768px–1024px) ↔ Desktop (1280px+).
2. *Cardinality & Volume*: Single-item (1 element) vs Multi-item (N elements) vs Empty state (0 elements).
3. *Content Boundaries*: Minimal/short content vs Maximum length / multiline content vs Null/missing optional data.
4. *Interaction & Sibling Impact*: Idle mount state vs Active/hover/toggled state vs Surrounding sibling elements.

### Protocol F (Discerning Stakeholder & Consumer Sanity Gate)
Before signing off any task as `VERDICT: READY / PASS` or generating QA/Client handover comments:
The agent must critically evaluate the rendered UI through the eyes of a discerning client or designer:
- Does the component feel visually native to the surrounding product, or does it look bolted on?
- Are there jarring whitespace voids or suffocating margins?
- Would a paying stakeholder opening this on their mobile device spot a visual flaw within 5 seconds?
If any visual friction exists, it must be resolved before sign-off.

