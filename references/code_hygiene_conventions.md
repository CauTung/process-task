# Contextual Code Hygiene & Anti-Hardcoding Standard

This guide codifies the pragmatic senior engineering balance between **writing clean, maintainable code**, **strictly eliminating hardcoded values**, and **faithfully mirroring the existing patterns and conventions of the project/module**.

---

## 1. The Core Duality: Greenfield vs Brownfield

| Dimension | Greenfield (New Modules / Features from Scratch) | Brownfield (Existing Legacy Modules / Files) |
| :--- | :--- | :--- |
| **Architecture** | **100% Data-Driven**: Driven by schemas, configs, localization dictionaries, and structured API contracts. | **Pragmatic Consistency**: Maintain the established local pattern to keep the git diff surgical and eliminate side-effects. |
| **Web Standards** | **Modern Web Platform First**: Consult `modern-web-guidance` (`<dialog>`, Popover API, CSS Grid/Container Queries) rather than heavy npm packages. | **Preserve Surrounding Paradigms**: If the module uses jQuery/BEM/CJS, write clean jQuery/BEM/CJS. Do not force modern ES6/TS paradigms into a single legacy file. |
| **Hardcoding Rule** | **Zero Hardcoding**: Zero business copy, zero promotional thresholds, zero magic hex/pixel numbers. | **Delta Sourcing**: If surrounding file hardcodes, isolate your delta to settings/variables where possible without broad refactoring. |

---

## 2. Principle 1: Convention Mirroring (Writing Code in the Project's Native Accent)

Before writing or editing code in any file, inspect 2–3 sibling files in the same directory/module to identify the local "dialect":

1. **Syntax & Module System**:
   - CommonJS (`require` / `module.exports`) vs ESM (`import` / `export`).
   - Function declarations (`function handleEvent()`) vs Arrow functions (`const handleEvent = () =>`).
   - TypeScript strictness (explicit interfaces vs inference; never use `any` unless mirroring legacy untyped files).
2. **Naming Conventions**:
   - Files: `kebab-case.js`, `camelCase.ts`, `PascalCase.tsx`, or `snake_case.php`.
   - Variables & Methods: Match local project style (`camelCase` vs `snake_case`).
   - CSS Selectors: Follow local architecture (BEM `.block__element--modifier`, Tailwind utility classes, CSS Modules, or vanilla data attributes).
3. **No Hybrid Style Frankencodes**:
   - Strictly FORBIDDEN to introduce Tailwind classes into a codebase whose architecture is pure SCSS/BEM.
   - Strictly FORBIDDEN to rewrite an existing component's internal state management just because you prefer another syntax.

---

## 3. Principle 2: Zero-Hardcoding Mandate

### A. Business Copy & Display Labels
- **Never hardcode user-facing strings**:
  - Shopify/Liquid: Use `{{ 'section.key.label' | t }}` and register in `locales/en.default.json`.
  - Magento/PHP: Use `__('Text to display %1', $var)`.
  - React/Frontend: Use i18n hooks (`t('namespace.key')`) or data-driven props.
- **Why**: Hardcoded strings break multi-language stores, break client CMS edits, and fail automated localization tests.

### B. Promotional Thresholds, Prices & Business Logic
- **Never hardcode business constants**:
  - ❌ `if (cartTotal > 100) { showFreeShipping(); }`
  - ✅ `if (cartTotal >= freeShippingThreshold) { showFreeShipping(); }` (where threshold is sourced from theme settings, CMS block, or backend configuration).
- **Why**: Business rules change weekly; hardcoded numbers require emergency code deploys for simple marketing changes.

### C. Design Tokens & Styling Constants
- **Never invent magic values**:
  - ❌ `color: #2b3d4f; padding: 13.5px;`
  - ✅ `color: var(--color-primary-text); padding: var(--spacing-sm);`
  - Reference existing tokens via [`scripts/visual/extract_reference_styles.js`](../scripts/visual/extract_reference_styles.js) to guarantee visual alignment.

### D. Zero Fabricated Defaults
- Never invent placeholder text (`"Default Title"`, `"Coming Soon"`, `"N/A"`) when backend data or metafields are missing, unless explicitly mandated by ticket AC.
- If data is absent, gracefully omit the element or render a verified empty state. Fabricated defaults create ghost UI elements that mislead shoppers and clients.

---

## 4. Principle 3: Modern Web Standards via `modern-web-guidance`

For new features, UI components, and modern architecture:
- Run `npx -y modern-web-guidance@latest search "<query>"` before writing custom JavaScript or installing npm libraries.
- Standard capabilities now natively built into browsers:
  - Modals & Light-dismiss: `<dialog>` element and `showModal()`.
  - Tooltips & Dropdowns: Native Popover API (`popover="auto"`).
  - Floating UI: CSS Anchor Positioning.
  - Smooth UI state transitions: Native View Transitions API.
  - Accessibility: Semantic HTML (`<nav>`, `<main>`, `<button>`) with proper ARIA attributes.
- Benefit: 0kb extra JavaScript bundle weight, native mobile accessibility, and adherence to Google Chrome Baseline standards.

---

## 5. Pre-Completion Diff Audit Checklist

Before declaring any code complete or presenting it at Gate 2:
1. Run `python3 scripts/security/audit_blast_radius.py <TASK_DIR> <REPO_DIR>` to confirm 0 undeclared files.
2. Review `git diff`:
   - [ ] Are all display strings sourced from localization files or schema settings?
   - [ ] Are pricing, shipping, or business thresholds sourced dynamically?
   - [ ] Does the new code blend indistinguishably with surrounding sibling code?
   - [ ] Are all temporary console logs, debug dumps, and commented-out code removed?
