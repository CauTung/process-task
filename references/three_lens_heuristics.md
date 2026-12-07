# Requirement Synthesis Heuristics (QA Core + Opt-In BA & End-User Lenses)

This reference defines how to derive concise, non-overlapping acceptance criteria in `01_requirement.md` for Section 3 of [`SKILL.md`](../SKILL.md).

---

## 1. Core Principle: QA Is Always Required; BA & End-User Are Opt-In

Every criterion uses the observable format:
$$\text{Condition} \longrightarrow \text{Action} \longrightarrow \text{Observable Outcome}$$

**Never force all 3 sections on every ticket.** Generating artificial BA or End-User items for routine bugs, CSS tweaks, SEO tags, or backend/config fixes wastes tokens and duplicates QA checks.

| Lens | When to Include | Core Question Answered |
| :--- | :--- | :--- |
| **Ticket ACs (`AC 1..N`) + QA (`QA 1..N`)** | **ALWAYS (Mandatory Core)** | *"Does every function, UI/UX technical requirement, edge case, and adjacent area work without breaking?"* |
| **BA (`BA 1..N`)** | **OPT-IN** — Only when the task introduces or changes business rules, calculations, pricing/promotions, RBAC/permissions, entity state machines, or ambiguous commercial requirements. **Omit completely** for routine bugfixes / pure styling / clear technical specs. | *"Does the behavior satisfy the business rules, domain boundaries, and commercial intent?"* |
| **Real End-User (`UX 1..N`)** | **OPT-IN** — Only when the task creates or meaningfully changes a **human-facing interaction or product journey** (e.g., new screen/flow, search/filter UX, checkout/cart UX, interactive widget/form, legibility/hierarchy overhaul). **Omit completely** for technical/SEO/schema/config/API/minor-bug tasks. | *"As a real person holding this product, is it immediately clear, effortless, trustworthy, and aligned with what I expect?"* |

### Anti-Cargo-Cult Law
- Never write mechanical developer assertions (`element.exists = true`, `count === 4`, `topA < topB`) as requirements in `01_requirement.md` (put technical selectors/probes in `02` Section 5).
- Never duplicate a QA technical check under the End-User section. If a check is about `44px` tap targets, `overflow-x`, `inputmode`, `F5` reload, or broken aspect ratios, it belongs strictly in **QA**.

### QA Checklist Immutability Law (Report, Do Not Mutate)
- Inherit all client/QA checklist items **verbatim** as `AC 1..N` in `01_requirement.md`.
- **FORBIDDEN** to alter, soften, or delete client ACs. If an AC is blocked or unfeasible due to platform limits, keep it verbatim in `01`, mark `FAILED` or `BLOCKED` (with technical proof) in `03`, and report transparently.

---

## 2. Core Lens — QA: Functional, Technical UI/UX, Edge Cases & Regression (`QA 1..N`)

*Always required.* QA owns **verifying that functionality, technical UI/UX, edge cases, and surrounding components all behave correctly under real and adversarial conditions.**

Tag technical safety invariants as `[Derived]`. Tag dev-suggested scope additions (e.g., retry UI) as `[Proposed]` (requires explicit user approval before implementation; never add retries to non-idempotent mutations/payments without verified idempotency).

**Scope Containment Rule for `[Derived]` QA**: `[Derived]` criteria cover edge cases, failure guards, and regressions **strictly within the ticket's requested component/flow**. If investigation uncovers a pre-existing defect in a neighboring component or separate journey (e.g., an earlier checkout step when the ticket only targets order confirmation), log it under `Out of Scope / Pre-existing Defects (Protocol C)` — **never** pull it into `QA 1..N` or `In Scope` without explicit user approval.

### QA Heuristics (`QA-00`..`QA-06` in [`evaluation_criteria.yaml`](../resources/rubrics/evaluation_criteria.yaml) — select what applies; N/A requires 1-line reason tied to `task_types`)
0. **Requirement Testability (`QA-00`, runs first)**: Confirm ACs are unambiguous, scope (in/out) is fixed, and assumptions are logged explicitly before coding/testing.
1. **Functional & Input Boundaries (`QA-01`)**:
   - Empty (0), single (1), large/extreme per task type (`api/data/cli/library`: define threshold before testing, default 1,000 & 10,000 records; `ui`: pagination last page, max page size, extreme multi-line text overflow).
   - Invalid/malformed inputs, missing fields, special characters/Unicode — rejected gracefully with zero 500s or uncaught exceptions.
2. **Technical UI/UX, Accessibility & Multi-Device (`QA-02`)**:
   - Responsive anchors (`375px` mobile + `1440px` desktop, plus `360px–430px` when layout-sensitive), zero horizontal overflow, tap targets `>= 44x44px`, keyboard + visible focus, `inputmode`/`autocomplete`, mobile WebKit quirks (`100dvh`, `>= 16px` input font-size), intact media. (Non-UI tasks: `N/A` with 1-line reason.)
3. **Intermediate States, Stress & Zero Regression (`QA-03`)**:
   - Loading/error/partial states, rapid clicks / double submits guarded via disable/debounce/idempotency, race safety, `F5` reload, intermediate transitions (never test only mount + submit), sibling DOM integrity, multi-store parity, and 100% clean-slate fallbacks.
4. **Fresh Evidence, Non-Functional & Build Health (`QA-04`, `QA-05`, `QA-06`)**:
   - Every `PASS` backed by fresh machine receipts generated **after** the last code change (tagged with commit/fingerprint or timestamp).
   - Non-functional checks as applicable: security (XSS/injection/authz/no secrets), performance (CLS, slow network, no N+1), accessibility (contrast/alt/labels/SR semantics), data/encoding (Unicode/diacritics, timezone, number/date/currency formats).
   - Build, lint, typecheck, existing tests (`pt.py check-local`), and tested rollback/recovery path for migrations/data changes.
   - Tag any `FAIL` with severity (`blocker` / `major` / `minor`). `WAIVED` and `NEEDS_HUMAN_CHECK` never count as `DONE` without explicit approver/rationale or human confirmation.

### Backend, API, Data & Integration Adversarial Checklist (Stack-Agnostic — Select What Applies)
1. **Input Shape & Type Confusion**: Test unexpected scalar/array/object/null/empty/whitespace/overflow/duplicate-key/oversized inputs across query, headers, body, and CLI args — reject cleanly (`400`/`403`/`422`/non-zero exit), never `500` or unhandled crash.
2. **Auth, Transport & Caching Boundaries**: Authenticated, tokenized, or user-scoped responses must never emit shared-cache headers (`Cache-Control: public`) or unintended session cookies (`Set-Cookie`) on stateless endpoints; inspect real framework/library wrapper defaults (streaming, response builders, middleware, serialization) so passed headers/flags aren't silently overridden; use constant-time secret comparison and verify HTTP verb semantics (`GET`/`HEAD`/`OPTIONS`) and status separation (`401` vs `403` vs `404`).
3. **Cross-Layer Normalization, Encoding & Uniqueness**: Keep normalization (trim, case-folding, Unicode, null/default coercion, timezone/UTC) consistent across storage (`GROUP BY`/unique keys/indexes), app logic, and serializers so near-duplicates cannot bypass deduplication; scrub/handle malformed UTF-8, control characters, and format-reserved characters (`XML`/`JSON`/`CSV`/`HTML`/`SQL`/`URL`) without silently dropping valid records or breaking output well-formedness.
4. **Concurrency, Atomicity & Resource Bounds**: Bound memory/time on large datasets (streaming/cursor/chunking + buffer flush); write generated files/artifacts atomically (unique temp path -> rename, unlink on failure); guard private artifacts from direct static/public URL bypass; enforce idempotency and overlap/race protection on mutations and scheduled jobs.
5. **Runtime Infrastructure & Routing Parity**: Verify reverse proxies, web servers, CDNs, edge rules (e.g., static extension routing for `.xml`/`.json`, body/timeout limits), and cross-user filesystem permissions (cron/worker vs web server) match production rather than assuming local routing/runtime equals live.

---

## 3. Opt-In Lens — BA: Business Rules & Domain Integrity (`BA 1..N`)

*Include ONLY when the task involves business logic, domain calculations, state workflows, permissions, or commercial trade-offs. Omit this section for standard technical/UI tasks.*

### BA Heuristics
1. **Commercial & Operational Accuracy**:
   - Prices, discounts, tax/shipping thresholds, inventory visibility, and currency rules match business policy without rounding or tampering loopholes.
2. **State Machine & Lifecycle Rules**:
   - Valid vs invalid status transitions (e.g., Draft -> Pending -> Approved -> Cancelled), guest vs authenticated transitions, and cross-session cart/account continuity.
3. **Authorization & Privacy Rules**:
   - Role-based access boundaries (RBAC), ownership isolation, anti-enumeration on auth/recovery flows, and PII exposure rules.
4. **Business Exception Policy**:
   - Explicit business handling when preconditions fail (block vs degrade vs hide vs actionable customer guidance — zero silent dead-ends).

---

## 4. Opt-In Lens — Real End-User: Product Perspective & Human Expectation (`UX 1..N`)

*Include ONLY when the task builds or meaningfully reshapes a user-facing feature or journey. Omit completely for SEO/schema/config/API/minor bugfix tasks.*

**Mindset**: Step completely out of developer/QA mode. Imagine a real person holding their phone or laptop trying to get something done — **no DOM, no CSS, no pixel measurements**. Evidence for `EU-*` criteria is **screenshot/recording + a structured note** *(what was seen, what a real user would expect, gap if any)*. Evaluate:

1. **Immediate Clarity (Mental Model)**:
   - Within 3–5 seconds of looking at the screen, does a first-time user understand what this is, what happens if they interact with it, and what to do next — without guessing or reading instructions?
2. **Effortless Flow & Continuity**:
   - Can they accomplish their real goal smoothly with minimal friction — no unnecessary extra steps, no jarring context loss (losing scroll position, obstructive popups), and no ambiguous waiting where they wonder if their tap registered?
3. **Trust & Perceived Product Craft**:
   - Does it feel natural, cohesive, and trustworthy as part of the product (not bolted-on, cluttered, hard to read, or inconsistent), with clear language that never makes users afraid of clicking the wrong thing?
4. **Real-World Context & Empathy**:
   - Under real usage conditions (one-handed mobile browsing, slow connection, changing their mind and going back, or encountering zero data like an unreviewed item), is the experience polite, sensible, and aligned with human expectations?
