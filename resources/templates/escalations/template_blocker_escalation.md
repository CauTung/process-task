# Protocol A: External Blocker Escalation Report

> **Mandatory Usage**: Triggered whenever development or verification is halted by third-party outages, invalid API credentials, missing client admin access, or upstream contract breaches.
> **Iron Law**: STRICTLY FORBIDDEN to invent mock data or alter tests to fake-pass when blocked. Set status to `BLOCKED` in `01_requirement.md` and `03_verification_and_handover.md`.

---

## Blocker Details

- **Task ID**: `<TASK_ID>`
- **Escalation Date**: `YYYY-MM-DD HH:mm`
- **Blocker Status**: `ACTIVE / BLOCKED`
- **Impacted Criteria**: `[Criteria IDs from 01/03, e.g. AC-1, AC-3]`

---

## 4-Part Blocker Analysis

### 1. Blocker Source
- **Category**: `Third-Party API Outage` / `Credential or Token Expiry` / `Missing Admin Metafield Definition` / `Cloudflare / Network Gate`
- **Entity**: `<Provider name, e.g. Klaviyo, Searchspring, Shopify Admin, Payment Gateway>`
- **Description**: `<Concise factual description of what is unavailable or failing>`

### 2. Verbatim Machine Evidence
```text
<Paste raw HTTP response headers, status code (e.g. 401 Unauthorized, 403 Forbidden, 502 Bad Gateway), or CLI error output here. Redact API keys, tokens, and PII.>
```

### 3. Exact Action Required By
- **Responsible Party**: `Project Manager (PM)` / `Client Store Admin` / `DevOps Team` / `External Vendor Support`
- **Required Action**: `<Unambiguous instruction of what must be provisioned, refreshed, or configured>`
- **Sample URL / Portal**: `<Admin portal link or documentation reference>`

### 4. Parallel Workaround & Local Execution
- **Parallel Work**: `<Sub-tasks, local mock harnesses, or adjacent components that can proceed without unblocking>`
- **Local Mock Strategy**: Local mock harness via `resources/data/edge_cases/` utilized for Tier 1 logic pre-check.
- **Estimated Unblocking Impact**: `<ET delay or schedule adjustment if not resolved within 24h>`
