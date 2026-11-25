# Client & QA Handover Comment (Option B)

> **Mandatory Usage**: Use this block exclusively when the feature is deployed to the preview/staging environment and 100% of applicable acceptance criteria have passed with fresh visual proof (`VERDICT: READY / PASS`).
> **Quality Standard**: Zero emojis, non-technical steps, specific test links, single root cause, validated via `scripts/governance/lint_handover.py`.

---

Hi team,

The updates for `<TASK_ID>` are now available on the preview environment for testing.

### Summary of Changes
- Implemented `<Feature name / concise user benefit>`.
- Root cause (for bug fixes): `<Single root cause in plain English — no internal technical jargon>`.

### Test URLs & Preconditions
- Preview URL: `<Exact preview URL with theme ID / bypass token>`
- Sample Test Products / Scenarios:
  - `<Product A URL>` (Meets precondition: has multiple variants and active inventory)
  - `<Product B URL>` (Edge case: single variant, sale badge)

### Step-by-Step Testing Guide
- Step 1: Open `<Preview URL>` in your browser (tested across Mobile and Desktop).
- Step 2: Navigate to `<Target page / product>`.
- Step 3: `<Observable user action, e.g. click 'Add to Cart', select variant, or toggle filter>`.
- Step 4: Verify that `<Expected visual outcome, e.g. drawer opens smoothly displaying updated pricing>`.
- For Telemetry / Tracking Tasks (if applicable):
  - Open the **Dataslayer** or **Omnibug** browser extension tab in DevTools.
  - Trigger the user action and verify the event `<event_name>` is recorded with parameter `<param_name>: <expected_value>` without page errors.

### Action Required from Client (if applicable)
- Admin / Metafield Configuration: `<Exact step-by-step instructions for Merchant/Admin in Shopify/CMS admin>`.
- Third-Party App / Tag Activation: `<External configuration needed outside dev scope to activate in live environment>`.

Please review and let us know if any further adjustments are required.

Thanks!
