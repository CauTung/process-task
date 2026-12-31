# Contextual Code Hygiene & Anti-Hardcoding Standard

This guide defines the pragmatic engineering balance between **clean, maintainable code**, **eliminating hardcoded business/config values**, and **mirroring the project's established conventions**.

---

## 1. The Core Duality: Greenfield vs Brownfield

| Dimension | Greenfield (New Modules / Features) | Brownfield (Existing / Legacy Files) |
| :--- | :--- | :--- |
| **Architecture** | **Data-Driven**: Backed by schemas, configs, localization dictionaries, and structured API contracts. | **Pragmatic Consistency**: Match the surrounding local pattern so the git diff stays surgical with zero unintended side-effects. |
| **Web Standards** | **Native Platform First**: Consult `modern-web-guidance` (`<dialog>`, Popover API, native `<details>`, CSS Grid/Container Queries) before adding libraries. | **Preserve Local Paradigm**: Match the file's existing paradigm (e.g., BEM/SCSS, CJS/ESM, framework idioms) instead of mixing incompatible styles. |
| **Hardcoding Rule** | **Zero Hardcoding**: No inline business copy, thresholds, environment URLs, or arbitrary styling overrides. | **Surgical Delta**: Externalize newly added settings/strings where the module supports it without triggering unrelated refactors. |

---

## 2. Principle 1: Convention Mirroring

Before editing, inspect 2–3 sibling files in the same module to match the codebase's native dialect:

1. **Syntax & Module System**: Match CJS vs ESM, function style, and TypeScript strictness (never introduce `any` unless mirroring untyped legacy code).
2. **Naming & Styling Architecture**: Match file casing (`kebab-case`, `PascalCase`, `snake_case`), identifier style, and CSS system (BEM, utility classes, CSS Modules, or scoped styles).
3. **No Hybrid Style Frankencodes**: Never inject foreign styling frameworks or rewrite an existing component's state management out of personal preference.

---

## 3. Principle 2: Externalize Volatile Values (Zero-Hardcoding)

### A. User-Facing Copy & Labels
- Source visible strings from the project's existing localization, CMS, or schema settings layer (i18n dictionaries, theme/CMS settings, structured props) instead of embedding raw literals in templates or components.
- Keeps multi-locale support, non-dev copy edits, and automated translation checks intact.

### B. Business Rules, Thresholds & Environment Values
- Keep mutable domain values — pricing/shipping thresholds, feature toggles, rate limits, API endpoints, account/store IDs — in configuration, settings, or backend contracts rather than inline constants inside branching logic.
- Avoids code deploys whenever marketing, operations, or environment settings change.

### C. Design-System Alignment
- Reuse the project's established styling tokens (CSS custom properties, preprocessor variables, typography/spacing scales, or shared utility classes) instead of inventing arbitrary one-off colors, radii, or spacing that drift from adjacent components.
- For UI work matching existing surfaces, inspect computed tokens with [`scripts/visual/extract_reference_styles.js`](../scripts/visual/extract_reference_styles.js).

### D. Zero Fabricated Defaults
- When upstream data (API fields, metafields, CMS entries) is absent, omit the element or render a verified empty state.
- Never invent placeholder strings or synthetic fallback values unless explicitly required by a ticket AC.

### E. Permitted Exceptions (Declare Before Suppressing)
Only 2 exceptions justify keeping a hardcoded value in source code:
1. **Mandatory / Platform-Forced**: Fixed vendor/protocol requirement or literal constant explicitly mandated by an AC.
2. **Brownfield Legacy Parity**: Existing file already uses hardcoded values and refactoring it is out of scope for the current ticket.

Document the exception in `02` (`Config / i18n / Token Sources`) and annotate flagged lines with `pt-ignore: <reason>` (never suppress silently).

---

## 4. Principle 3: Modern Web Standards (`modern-web-guidance`)

For new UI components and browser features, consult `modern-web-guidance` before adding custom JS or npm packages. Prefer native baseline capabilities (`<dialog>`, Popover API, `<details>`/`<summary>`, CSS Anchor Positioning, View Transitions, semantic HTML + ARIA) for lower bundle weight and built-in accessibility.

---

## 5. Pre-Completion Diff Audit Checklist

Before marking code complete or entering Gate 2:
1. Run `pt.py check-local <TASK_ID>` (runs `audit_blast_radius.py` + `audit_diff_quality.py`, including anti-hardcoding `WARN` checks) to confirm 0 undeclared files, 0 secret leaks, and every anti-hardcoding `WARN` resolved or justified with `pt-ignore: <reason>`.
2. Audit `git diff`:
   - [ ] New user-facing strings, business thresholds, and environment values are externalized per project conventions.
   - [ ] Styling uses existing design tokens/variables rather than arbitrary overrides.
   - [ ] New code blends cleanly with surrounding sibling files.
   - [ ] All temporary logs, debug probes, and commented-out code are removed.
