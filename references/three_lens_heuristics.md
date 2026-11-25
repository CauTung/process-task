# Three-Lens Requirement Synthesis Heuristics

This reference details the heuristics, boundary conditions, and invariant derivations for Section 3 of [`SKILL.md`](../SKILL.md).

---

## 1. Core Synthesis Framework

Requirements must be synthesized through **three senior lenses** using the formula:
$$\text{Condition} \longrightarrow \text{Action} \longrightarrow \text{Observable Outcome}$$

Formulate **only task-relevant criteria** (`AC 1..N`, `BA 1..N`, `QA 1..N`, `UX 1..N`) that genuinely apply to the feature/bug surface. NEVER generate fixed-slot boilerplate just to mark items `N/A`, and NEVER draft only developer happy-path criteria.

### ⚠️ Anti-Cargo-Cult Law (Mindset & Substance Over Mechanical Markup)
Dividing criteria into `BA`, `QA`, and `UX` headers filled with mechanical developer syntax (`element.exists = true`, `count === 4`, `topA < topB`) is **STRICTLY FORBIDDEN**. The 3 lenses do not represent template formatting sections—they represent fundamentally distinct, non-technical stakeholder mindsets:
1. **The Business Analyst (BA) Mindset (Commercial Purpose & Domain Integrity)**:
   - Evaluates *Outcome & Coherence*. Does the feature fulfill the ticket's underlying commercial goal (e.g. conversion, clear shopping pathway, revenue protection)?
   - Does data logic hold across business extremes (e.g. 0 items, 1 item, 20 items, single variant vs multiple variants)?
   - Are commercial values (prices, promotions, stock levels, currencies) accurate and tamper-resistant?
2. **The Adversarial QA Mindset (Destructive Skepticism & Boundary Hunting)**:
   - Evaluates *Fragility & Side-Effects*. Assumes the implementation is broken until proven resilient under stress.
   - Actively hunts for breaking points: irregular mobile viewports (360px–430px), tablet dimensions (768px–1024px), extreme text lengths (3-line titles), dynamic layout shifts during touch scrolling, rapid multi-click rage interactions.
   - Prohibits superficial happy-path sign-offs on 1–2 pristine sample links.
3. **The End-User Mindset (Visual Polish, Proportions & Frictionless Empathy)**:
   - Evaluates *Aesthetic Fidelity & Human Perception*. An end-user perceives zero DOM trees or JSON payloads; they evaluate with their eyes and thumbs.
   - Zero media distortion (squished, cropped, or blurry images).
   - Zero awkward button/pill wrapping (no orphaned single pills on a second line).
   - Proportional typography and whitespace harmonious with the rest of the application (never looking like an alien or bolted-on widget).

---

## 2. Tier 2.1 — Business Analyst (BA) & Business Logic Lens (`AC 1..N`, `BA 1..N`)

### 🛡️ QA Checklist Immutability Law (Report, Do Not Mutate)
- Inherit all QA/Client test cases and checklist items **verbatim** (`AC 1..N`) into `01_requirement.md`.
- **STRICTLY FORBIDDEN** to alter, soften, or delete client test cases.
- If an item is technically unfeasible or blocked by platform limits during development, retain it as-is in `01` and `02`, mark `[FAILED]` or `[BLOCKED (with concrete technical rationale)]` in `03`, and report transparently.

### BA Thinking Heuristics (Deriving `BA 1..N`)
1. **Data Combinatorics & Boundaries**:
   - Empty collections (0 items), exactly 1 item, large collections / volume thresholds.
   - Pagination boundaries (first, middle, last, past end).
   - Partial, null, undefined, or missing optional fields.
2. **State Machine Lifecycles**:
   - Guest vs authenticated user state transitions.
   - Status transitions (e.g. Draft -> Pending -> Approved -> Cancelled).
   - Cart, session, or checkout preservation across login/logout or page reloads.
3. **Security & Data Privacy**:
   - Anti-enumeration (e.g. login/reset password error messages do not reveal user existence).
   - Authorization scopes and role-based access control (RBAC).
   - Rate limiting and mutation protection.
4. **Actionable Error Recovery**:
   - Clear, user-actionable error messages (zero silent dead-ends).

---

## 3. Tier 2.2 — Adversarial QA & Destructive Lens (`QA 1..N`)

Tag technical safety invariants as `[Derived]`. Tag dev-suggested scope/behavior additions (e.g. retry UI) as `[Proposed]` (requires explicit user approval during plan review; never add retries to non-idempotent mutations/payments without verified idempotency).

### Adversarial QA Heuristics (Deriving `QA 1..N`)
1. **Negative & Malformed Inputs**:
   - Boundary overflows, SQL/XSS injections, special characters, non-ASCII/Unicode.
   - System rejects gracefully with standard error responses; zero 500s or uncaught exceptions.
2. **Concurrency & Interaction Stress**:
   - Rage clicks and rapid multi-taps debounced or disabled during in-flight requests.
   - Race conditions handled (latest response wins; stale requests ignored).
   - Duplicate form/order submissions strictly prevented via idempotency or submission locks.
3. **Platform, Viewport & Multi-Store Realities**:
   - Responsive verification: Core Anchors at Mobile 375px and Desktop 1440px, with boundary sweep across the 360px–430px mobile spectrum.
   - iOS Safari WebKit quirks: `100dvh` instead of `100vh` for drawers/modals; input `font-size >= 16px` to prevent auto-zoom.
   - Multi-Store / Multi-Region: When codebases serve multiple stores/themes (e.g. AU/NZ/SG/US), verify each target store individually — never extrapolate 1 store's pass to others as 3rd-party app embeds, market metafields, and theme settings differ per region.
4. **Intermediate State Transition Verification (Anti-Terminal Blindspot)**:
   - For interactive UI (modals, option/swatch selectors, dropdowns, multi-step wizards, accordions), actively verify intermediate clicks and active/disabled transitions — never test only initial mount and final submit.
5. **Contextual Siblings & Side-Effect Inspection**:
   - When an interaction updates state or DOM, inspect adjacent sibling elements (price labels, stock badges, SKUs, CTA buttons) to confirm zero layout corruption or leaked raw template tags/HTML (e.g. `<span class=money>`).
6. **Clean-Slate Fallback Autonomy (Anti-Residual Trap)**:
   - When testing fallback mechanisms (e.g. alt text or DOM fallback when metafields/APIs are absent), verify under a 100% clean slate where all primary and legacy metadata are completely stripped. Residual legacy fields mask broken fallback gates.

---

## 4. Tier 2.3 — Real End-User & Consumer Ergonomics Lens (`UX 1..N`)

### UX Thinking Heuristics (Deriving `UX 1..N`)
1. **Observable Feedback & State Indicators**:
   - Loading skeletons or spinners during network requests.
   - Disabled states on buttons to prevent duplicate actions.
   - Clear feedback on success (toast, checkmark, transition).
2. **Input Ergonomics**:
   - Proper `inputmode` (e.g. `numeric`, `email`, `tel`) and `autocomplete` attributes.
   - Clipboard paste handling without corruption.
   - Focus management on modal open/close and form validation errors.
3. **State Resilience**:
   - F5 page reload or back/forward navigation preserves entered form data on validation error.
   - Deep-linking and URL state synchronization where expected.
4. **Touch & Layout Ergonomics**:
   - Mobile tap targets $\ge 44 \times 44\text{px}$.
   - Zero horizontal overflow (`document.documentElement.scrollWidth <= window.innerWidth`).
5. **Aesthetic Fidelity & Visual Harmony**:
   - *Media Aspect Ratio Integrity*: Zero distorted, stretched, or squished media (`object-fit: cover/contain` with strict aspect ratio preservation matching canonical designs).
   - *Flow & Grid Resilience (Zero Orphan Wraps)*: Button rows, size pills, tag lists, and chips must maintain balanced flow across realistic mobile viewports (360px–430px) without jagged, single-item orphan lines.
   - *Typographic Hierarchy & Truncation*: Heading and body font sizes must align with established design system scales; multi-line labels must be resiliently constrained (e.g. `line-clamp`, `text-overflow: ellipsis`) to prevent card boundary blowouts.
   - *Proportional Spacing & Rhythm*: Vertical whitespace and horizontal padding must be proportionate to surrounding components, avoiding barren voids or cramped boundaries.
6. **Thresholds & Applicability**:
   - Use numeric timing/sizing thresholds only when stakeholder-approved.
   - If the entire UX lens is inapplicable (e.g. headless backend, CLI, data migration), state `N/A` with a 1-line technical rationale.
