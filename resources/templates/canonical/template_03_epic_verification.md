# Verification & Handover: [<EPIC_ID>] <Epic Title> (Epic Aggregated)
<!-- Used for Parent Epic task (03_verification_and_handover.md). Granular test evidence resides in subtasks/<slug>/03_verification_and_handover.md. -->

- **Overall Epic Verdict**: [VERDICT: READY / PASS (All Sub-Tasks PASS & E2E Verified) | VERDICT: IN PROGRESS (X/N Sub-Tasks PASS) | VERDICT: PRE-CHECK PASS — LOCAL VERIFIED; AWAITING CI/CD DEPLOY | VERDICT: BLOCKED]
- **Sub-Tasks Completion**: `X/N Sub-Tasks Done`
- **Verification Environment**: [Multi-Repo Preview / Staging URLs]
- **Target Repositories**: <List affected repos and their branches>

---

## 1. Multi-Repo Environment & Deployment Status
- **Repository 1 (`<repo_1>`)**: Branch `<branch>` | Deploy Status: `[Local Clean | Deployed to Staging | Preview Active]`
- **Repository 2 (`<repo_2>`)**: Branch `<branch>` | Deploy Status: `[Local Clean | Deployed to Staging | Preview Active]`
- **Repository 3 (`<repo_3>`)**: Branch `<branch>` | Deploy Status: `[Local Clean | Deployed to Staging | Preview Active]`

---

## 2. Aggregated Quality & Review Gates
<!-- All gates use AND logic. Parent passes ONLY when all applicable sub-tasks pass. -->
- [ ] **Gate 2: Sub-Task Independent Code Reviews**: [PASS (N/N sub-tasks passed Gate 2) | IN PROGRESS | BLOCKED]
- [ ] **Tier 1: Multi-Repo Local Quality Gates**: [PASS (All repos build, typecheck, lint, test clean) | FAILED | NOT RUN]
- [ ] **Tier 2: Multi-Repo Staging / Remote Gates**: [PASS (All components deployed and active on staging) | BLOCKED | WAIVED]

---

## 3. Sub-Tasks Progress & Verification Matrix
<!-- Single Source of Truth for Sub-Task statuses. Detailed evidence is tracked in each sub-task's 03 file. -->
| Sub-Task Slug | Target Repo | Inherited Profile | Status | Sub-Task 03 Link | Key Verified Capability |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `<slug-1>` | `<repo_1>` | `DEEP` | `[PASS | IN PROGRESS | NOT RUN]` | [03](subtasks/<slug-1>/03_verification_and_handover.md) | `<Capability description>` |
| `<slug-2>` | `<repo_2>` | `CRITICAL` | `[PASS | IN PROGRESS | NOT RUN]` | [03](subtasks/<slug-2>/03_verification_and_handover.md) | `<Capability description>` |
| `<slug-3>` | `<repo_3>` | `BUILD` | `[PASS | IN PROGRESS | NOT RUN]` | [03](subtasks/<slug-3>/03_verification_and_handover.md) | `<Capability description>` |

---

## 4. End-to-End Cross-System Integration Suite
<!-- Only cross-repo, end-to-end user journeys are verified here. Unit/component checks live in sub-tasks. -->
- [ ] **E2E 1 [<Core Cross-Repo User Journey>]**: [PASS | FAILED | NOT RUN]  
  - *Flow*: `<e.g. Login as child company -> Masquerade token sent to ERP -> Checkout displays correct payment options>`
  - *Evidence*: `[e2e_journey_1](evidence/screenshots/e2e_journey_1.png)` or `<E2E automation script output>`
  - *Observation*: Full end-to-end flow verified across all repos with zero regression.
- [ ] **E2E 2 [<Negative / Fallback / Error Recovery Journey>]**: [PASS | FAILED | NOT RUN]  
  - *Flow*: `<e.g. ERP API timeout -> Frontend shows graceful notification -> Checkout fallback active>`
  - *Evidence*: `<cURL trace / screenshot>`
  - *Observation*: Graceful degradation confirmed.

---

## 5. Consolidated QA & Client Handover Comment
<!-- Aggregated handover comment combining test URLs, test accounts, and preconditions across all sub-tasks. -->
```markdown
- **Epic**: <EPIC_ID> · <Epic Title>
- **Trạng thái**: Hoàn thành toàn diện, N/N sub-tasks và E2E Integration đã kiểm chứng trên Staging.
- **Các thành phần đã triển khai**:
  - <Repo 1 / Subtask 1>: <Mô tả ngắn gọn kết quả>
  - <Repo 2 / Subtask 2>: <Mô tả ngắn gọn kết quả>
  - <Repo 3 / Subtask 3>: <Mô tả ngắn gọn kết quả>
- **Link kiểm thử & Dữ liệu mẫu (Preconditions)**:
  - Test Account / URL: <URL_TEST>
  - Luồng kiểm thử chính: <Các bước test E2E từ góc nhìn QA>
- **Vệ sinh dữ liệu**: Dữ liệu test nội bộ trên Staging đã được dọn sạch / chuyển về Draft.
- **Action Required from Client** (nếu có):
  - <Nội dung cấu hình khách hàng cần làm>
  - Link Admin: <ADMIN_URL>
```

---

## 6. Epic Test Data Cleanup & Preconditions Handover
- [ ] **Dev Test Data Cleaned**: All dev accounts, orders, temporary records cleaned or drafted across all systems.
- [ ] **Client Action Items Logged**: Action items verified and communicated in Section 5.
