# Autonomous Task Lifecycle & Verification Engine (`process-task` v2.2.0)

> **Hệ Điều Hành Thực Thi Task Kỹ Thuật (Senior Engineering Workflow & Adversarial QA Gate)**  
> Chuẩn hóa toàn bộ vòng đời xử lý một Sprint Task / Bug Fix / Epic: từ tiếp nhận & phân tích yêu cầu theo **3 Lăng Kính (BA – Adversarial QA – End-User)**, kiểm soát thay đổi qua **Two-Gate Review**, tự động hóa kiểm chứng DOM/CSS/CDP qua **`pt.py` + `repo-browser-session`**, đến nghiệm thu không fake-pass và xuất comment bàn giao chuẩn khách hàng.

---

## 1. Giới Thiệu Tổng Quan

`process-task` giải quyết triệt để các lỗi thường gặp khi AI làm task thực tế: bỏ sót edge case, sửa lan sang code chung (`blast radius`), tự viết script lẻ rời rạc, báo `PASS` khi code chưa lên remote hoặc dựa trên cookie preview cũ (`ghost theme`), và viết comment bàn giao chứa log kỹ thuật nội bộ.

- **3 Lăng Kính Yêu Cầu (`01_requirement.md`)**: Tách biệt rành mạch góc nhìn **BA** (giá trị thương mại, logic biên, state machine), **Adversarial QA** (viewport 360px–430px, đa store, rage-click, intermediate states, sibling DOM), và **End-User** (loading/error feedback, touch target ≥ 44px, tỷ lệ ảnh, zero layout shift).
- **2 Cổng Thẩm Định & 6 Hồ Sơ Rủi Ro**: `INVESTIGATE / ET-ONLY`, `FAST`, `BUILD`, `DEEP`, `CRITICAL` (bắt buộc Subagent độc lập ở Gate 1 & Gate 2), và `EPIC` (tự rã thành sub-tasks ≤ 24h trong `subtasks/<slug>/`).
- **Trình Điều Phối Thống Nhất (`scripts/pt.py`)**: Gom các lệnh điều phối & kiểm thử thành 12 subcommands (`init`, `preflight`, `feedback`, `check-local`, `check-ui`, `check-perf`, `check-api`, `check-db`, `handover`, `restore`, `stats`, `doctor`), hỗ trợ **Docker-first & stack-agnostic** (Web, API, DB, Worker/App), tự nhận diện subrepo trên dự án multi-repo, mirror 1 chiều sang `~/.gemini/task-archive/`, bám session `.browser/bin/chrome.sh` (tự động cô lập `BROWSER_TMP_PROFILE=1` trên `--mode live` & **Auto Live Baseline Diff** để bảo toàn cookie đăng nhập trên `.browser/profile`), chạy **Dual-Fresh** (375px + 1440px).
- **Khép Kín Với `task-sync`**: `task-sync` đồng bộ ticket (`00_*_ticket.md`), tạo cây `evidence/` và cập nhật `feedback_ledger.json`; `process-task` điều phối xử lý delta nhiều vòng (`Feedback Delta Mode`) và kiểm định chất lượng comment trước khi đẩy lên tracker.

> [!NOTE]
> - **Phạm vi tác nghiệp**: Dùng cho sprint task, bug fix, feature implementation, điều tra kỹ thuật / báo ET ticket, và multi-repo Epic.
> - **Ranh giới Skill**: Với **Task Sale / Presales BID / WBS dự án mới từ đầu (>40h)**, chuyển sang skill `project-et`.

---

## 2. Vòng Đời Thực Thi & Cơ Chế Cổng Duyệt (`01` ➔ `02` ➔ `03`)

```mermaid
flowchart TD
    Sync["task-sync (--task / --update)"] --> Init["pt.py init <TASK_ID>\nScaffold + Toolchain + Feedback Ledger"]
    Init --> Intake["01_requirement.md\n3 Lăng Kính: BA / Adversarial QA / UX"]
    Intake --> Plan["02_analysis_and_estimation.md\nPreconditions First + Red Probe + DNA + ET"]
    Plan --> G1{{"HARD-GATE: User Duyệt Plan\n(+ Subagent Gate 1 nếu CRITICAL)"}}

    G1 -->|"ET-ONLY / Investigate"| ETOut["evidence/changelog/et.md\n(Miễn tạo 03)"]
    G1 -->|"Approved Code"| PreFlight["git_preflight.sh + Checkpoint cp_<N>"]
    PreFlight --> Code["Surgical Implementation\n(Context Containment + Circuit Breaker)"]
    Code --> Local["pt.py check-local\nTier 1 + Liquid/Stencil Lint + Blast Radius + Diff Hash"]
    Local --> G2{{"Gate 2 & Deploy Archetype\n(Archetype B dừng tại PR / Option A)"}}
    G2 -->|"Remote Deployed"| UI["pt.py check-ui\nRemote Receipt + Sanitize Session + Viewports + UI/Geometry Audit"]
    UI --> Matrix["03_verification_and_handover.md\nLiving Matrix + Symmetric Verdict"]
    Matrix --> HO["pt.py handover\naudit_task_health + Export Option A/B + lint_handover"]
```

### 2.1. Giới Hạn 3 File Chuẩn (Hard Cap)
Mỗi task chỉ được phép tồn tại đúng 3 tài liệu sống ở thư mục gốc của task (cộng thêm `00_*_ticket.md` do `task-sync` tải về):

| Tài liệu | Vai trò | Quy tắc cập nhật |
| :--- | :--- | :--- |
| `01_requirement.md` | Scope chuẩn, tiêu chí 3 lăng kính, trạng thái sống | Cập nhật khi khởi tạo và khi có feedback/scope change được duyệt. |
| `02_analysis_and_estimation.md` | Điều tra gốc rễ, kiến trúc, blast radius, ET | Baseline tĩnh sau Gate 1; chỉ append `## 6. Changelog` hoặc `## 7. Delta Plan`. |
| `03_verification_and_handover.md` | Runbook, Gate 2, Tier 1/2, matrix bằng chứng, handover | Cập nhật liên tục qua từng vòng verify/retest. |

Mọi bản nháp comment, báo giá ET hoặc giải trình bắt buộc lưu trong `evidence/changelog/*.md`; mọi ảnh chụp nằm ở `evidence/screenshots/`; mọi log/JSON machine receipt & `ux_flow_*.js` tái sử dụng nằm ở thư mục ẩn `evidence/.probes/` (tự ẩn khỏi search/linter); script scratch 1 lần đặt ở `brain/<conversation-id>/scratch/`; bản backup checkpoint `cp_<N>/` đặt ngoài workspace tại `~/.gemini/task-archive/<repo>/<TASK_ID>/attempts/`.

### 2.2. Các Chế Độ Tác Chiến & Sub-Commands
- **`INVESTIGATE / ET-ONLY`** (`pt.py init <ID> --et-only`): Dành cho ticket điều tra lỗi hoặc báo ET (không sửa code). Tạo `01` gọn + `02` + `evidence/changelog/et.md` (nhãn `Dev Self-Test`, `[Blocking]`/`[Non-blocking]`), miễn tạo `03`.
- **`FAST`** (Compact Mode): `01` & `02` ≤ 1 màn hình, `03` ≤ 60 dòng, tối đa 3–5 tiêu chí cốt lõi.
- **`BUILD` / `DEEP` / `CRITICAL`** *(phân loại theo **cơ chế & hậu quả lỗi thực tế**, KHÔNG chỉ theo tên folder/trang Checkout hay Payment)*: `BUILD` cho task có phạm vi rõ ràng (kể cả UI, form, opt-in/CRM contact sync `accepts_marketing`, tracking trên trang Checkout/Cart miễn không đụng tính tiền, giao dịch thanh toán, phân quyền hay trạng thái đơn/kho); `DEEP` cho async race, XHR/fetch hooks, refactor state đa module, perf, hoặc shared layout có side-effect (chạy Machine Self-Audit, 0 gọi Subagent); `CRITICAL` CHỈ dùng khi sửa trực tiếp logic tính giá/thuế/discount, xử lý giao dịch/webhook thanh toán, AuthN/AuthZ/RBAC/secrets, mutation đơn hàng/tồn kho, DB migration có rủi ro khóa/mất dữ liệu, hoặc phá vỡ public API contract (bắt buộc Subagent độc lập ở Gate 1 và Gate 2 nhận kèm `00_*_ticket.md` + khóa allowlist file).
- **`EPIC`** (≥ 2/5 tiêu chí: ≥2 repo, bảng DB mới, tích hợp bên thứ 3 mới, ≥3 màn hình mới, ET > 40h): Rã thành 3–7 sub-tasks độc lập (≤ 24h) trong `subtasks/<slug>/`.
- **`BATCH-VERIFY`** (`/process-task verify ID1 ID2 ...`): Đọc context dự án + mở `.browser/` 1 lần, kiểm tra gộp nhiều ticket trên cùng store/staging.
- **`Feedback Delta Mode`**: Đọc các mục `pending` từ `evidence/sync/feedback_ledger.json`, phân loại 5 nhóm (*Defect in Scope*, *Scope Change*, *Precondition Mismatch*, *Question*, *Duplicate*), kiểm tra 4-Quadrant Matrix trước khi sửa để tránh vòng lặp vá triệu chứng.

---

## 3. Bảo Chứng Chất Lượng Thực Chiến (Field Reality & Anti-Fake-Pass)

1. **Preconditions First & Zero-Ghost-Theme**: Luôn kiểm tra (1) remote build/theme đã nhận code (`probe_remote_receipt.py`), (2) dữ liệu/quyền/inventory thỏa mãn, rồi mới kết luận lỗi code. Khi test Live (hoặc chạy Auto Live Baseline Diff), `check_ui_bundle.js` và `sanitize_browser_session.js` tự động mở phiên tạm `BROWSER_TMP_PROFILE=1` trên port riêng (không xóa cookie trên `.browser/profile` bền vững) và assert `Shopify.theme.role === "main"`.
2. **Nối Thẳng Vào `.browser/` (`repo-browser-session`)**: Toàn bộ `scripts/visual/*` dùng chung [`_cdp_helper.js`](scripts/visual/_cdp_helper.js) để gắn vào Chrome profile riêng của repo qua CDP — không bị kẹt ở storefront password hay màn hình login B2B, không cướp focus desktop.
3. **Vượt Qua Boolean Assertion**: Chụp ảnh đa viewport (`360–430px`, `768px`, `1440px`) kèm kiểm tra tỷ lệ ảnh, touch target ≥ 44px, horizontal overflow (`audit_ui_page.js`) và hình học không gian (`assert_runtime_geometry.js`: `--order`, `--nowrap --count N`, `--single-line`, `--dual-context`).
4. **5 Archetypes Triển Khai**: Hỗ trợ từ Direct Preview Push (Shopify/Stencil), PR-Gated CI/CD (Next.js/React — dừng ở `PRE-CHECK PASS` + Option A), Serverless (SST/Lambda), Magento Cloud, đến CLI/Automation.
5. **6 Field Protocols**: Leo thang blocker (`template_blocker_escalation.md`), dọn test data sau verify, cô lập pre-existing defects, code hygiene (Greenfield data-driven / Brownfield surgical), 4-Quadrant delta sweep, và Consumer Sanity Gate.

---

## 4. Cài Đặt Như Portable Agent Skill & Cách Sử Dụng

CLI (`scripts/pt.py`) và cấu trúc thư mục tuân thủ chuẩn **Agent Skills** (`SKILL.md` + `scripts/`, `references/`, `resources/`, cấu hình đường dẫn linh hoạt qua `config/local.json` / env vars), dùng được trên **Antigravity, Gemini CLI, Claude Code, OpenAI Codex CLI, Cursor** *(lưu ý: một số gợi ý tối ưu trong prompt như `agy-fast`, `/boost`, và Gemini cache hygiene là tùy chọn dành riêng cho Antigravity/Gemini — các harness khác tự bỏ qua hoặc dùng tool tìm kiếm tương đương)*:

```bash
# Cài đặt cho Gemini CLI / Antigravity / Agent Skills chuẩn chung:
git clone git@github.com:CauTung/process-task.git ~/.gemini/config/skills/process-task
# Hoặc cho Claude Code / Codex:
# git clone git@github.com:CauTung/process-task.git ~/.claude/skills/process-task
```

### 4.0. Yêu Cầu Môi Trường, Cấu Hình Local & Công Cụ Khuyến Nghị (Setup Máy Mới)

- **Bắt buộc cho `scripts/pt.py` & kiểm thử UI**: `python3` (≥ 3.10), `git`, `bash`, `curl`, `node` (≥ 18), và `google-chrome` / `chromium` (dùng kèm skill `repo-browser-session`).
- **Cấu hình theo máy (tùy chọn — Zero-Config mặc định)**:
  - Mặc định `pt.py` tự tìm task theo thư mục hiện tại (`cwd`) và thư mục cha. Nếu bạn để nhiều repo chung 1 gốc cố định (vd `/var/www/html` hoặc `~/projects`), chỉ cần set `export PT_WORKSPACES_ROOT="/var/www/html"` hoặc copy [`config/local.example.json`](config/local.example.json) thành `config/local.json` (đã gitignore).
- **Khuyến nghị mạnh cho tốc độ & Search Hygiene**:
  - **`ripgrep` (`rg`)**: Bắt buộc để `agy-fast` (`batch_search`) chạy tốc độ native (`< 70ms`) và **tôn trọng `.gitignore` / `.ignore` / `.git/info/exclude`** (nơi `pt.py init` tự động loại trừ `tasks/*/evidence/` và `tasks/*/raw_data*.json` khỏi kết quả search).
  - **Plugin `agy-fast`** (trên Antigravity) cho `batch_search`, `apply_edits`, `quick_outline` (có thể tạo `rules/AGENTS.local.md` để tắt `run_checks` nếu muốn giữ Safe Execution Policy).
- **Tùy chọn cho ticket có file đính kèm / visual diff**: `markitdown` (đọc PDF/DOCX trong `attachments/`) và `Pillow` (cho `diff_visual_snapshots.py`).

```bash
# Ubuntu / Debian (1 lệnh cho máy mới):
sudo apt update && sudo apt install -y ripgrep python3 git curl
# macOS:
# brew install ripgrep

# Tùy chọn Python (đọc PDF/DOCX & so sánh ảnh tri-panel):
pip install --user markitdown pillow

# Kiểm tra nhanh sau khi cài:
rg --version && python3 --version && node --version
```

### 4.1. Bộ Lệnh Điều Phối 1 Bước (`scripts/pt.py`)

```bash
# 1. Khởi tạo task, kiểm tra nhánh git & triage feedback
python3 scripts/pt.py init TASK-1024
python3 scripts/pt.py init TASK-1024 --et-only     # Chỉ tạo 01 + 02 cho task báo ET / điều tra
python3 scripts/pt.py init EPIC-100 --epic         # Khởi tạo Epic
python3 scripts/pt.py preflight TASK-1024          # Kiểm tra nhánh & working tree trên subrepo mục tiêu
python3 scripts/pt.py feedback TASK-1024 --resolve all --bucket "Defect in Scope" --round 2

# 2. Kiểm tra cục bộ trước khi đẩy code (Tier 1 + Diff Quality + Docker Health + Blast Radius + Diff Hash)
python3 scripts/pt.py check-local TASK-1024 --repo /path/to/repo
python3 scripts/pt.py check-local TASK-1024 --repo /path/to/repo --docker-service api

# 3. Kiểm tra giao diện & hình học trên Remote Preview / Staging / Local
python3 scripts/pt.py check-ui TASK-1024 "https://store.example.com/products/demo" \
  --repo /path/to/repo --mode preview --theme-id 139045732455 \
  --selector ".product-form" --order ".copy above .video" --dual-context

# 4. Kiểm tra hiệu năng, rò rỉ bộ nhớ, API contract & an toàn DB (Docker-first, stack-agnostic)
python3 scripts/pt.py check-perf TASK-1024 --url "http://localhost:3000" --runs 3 --leak-cycles 3 --docker-stats
python3 scripts/pt.py check-api TASK-1024 "http://localhost:8080/api/items" --expect-field "items.length>0" --probe-auth-guard --runs 20 --concurrency 5
python3 scripts/pt.py check-db TASK-1024 --repo /path/to/repo --explain "SELECT id FROM orders LIMIT 5" --db-health

# 5. Tự đồng bộ 01 Status, kiểm toán hồ sơ & xuất comment bàn giao chuẩn QA (--dry-run để chỉ kiểm tra)
python3 scripts/pt.py handover TASK-1024
python3 scripts/pt.py handover TASK-1024 --dry-run

# 6. Đo telemetry ROI & tự kiểm tra môi trường, config/local.json, đồng bộ version
python3 scripts/pt.py stats --days 14
python3 scripts/pt.py doctor
```

### 4.2. Chạy Kiểm Thử Nội Bộ Bộ Skill (`< 1s`)

```bash
python3 -m unittest -v tests/test_skill_scripts.py
```

---

## 5. Cấu Trúc Thư Mục Skill

```text
process-task/
├── SKILL.md                              # Hướng dẫn điều phối lõi (~11 KB / 69 dòng, đọc gọn 1 lần)
├── README.md                             # Tài liệu tổng quan kiến trúc & CLI
├── skill.json                            # Manifest chuẩn môi trường & entrypoint các tools
├── .gitignore                            # Loại cache python, .browser/, node_modules, scratch
├── presets/
│   └── responsive_viewports.json         # Preset viewport chuẩn (375px, 430px, 768px, 1440px)
├── config/
│   ├── default_thresholds.json           # Ngưỡng audit UI (distortion, touch target, overflow, timeout)
│   ├── security_rules.json               # Regex rà soát rò rỉ secret & core files
│   └── task_lifecycle.yaml               # Đặc tả state machine các pha & cổng duyệt
├── schemas/                              # 5 JSON Schemas chuẩn hóa machine receipts
│   ├── api_receipt.schema.json
│   ├── audit_receipt.schema.json
│   ├── blast_radius_receipt.schema.json
│   ├── feedback_ledger.schema.json
│   └── visual_diff_receipt.schema.json
├── scripts/
│   ├── README.md                         # Danh mục chi tiết script
│   ├── pt.py                             # CLI điều phối thống nhất (init, check-local, check-ui, check-perf, check-api, check-db, handover, restore)
│   ├── syntax/
│   │   └── lint_template_syntax.py       # Linter Shopify Liquid & BigCommerce Stencil Handlebars
│   ├── visual/
│   │   ├── _cdp_helper.js                # Bộ kết nối CDP & UX action runner dùng chung
│   │   ├── check_ui_bundle.js            # Engine Dual-Fresh + UX + Auto Live Baseline Diff + Batch Sweep
│   │   ├── audit_web_vitals.js           # Profiler Core Web Vitals (p50/p95/CV%), waterfall & GC memory leak
│   │   ├── assert_runtime_geometry.js    # Kiểm tra thứ tự không gian, row-packing, single-line, dual-context
│   │   ├── audit_ui_page.js              # Quét overflow, ảnh vỡ/méo, touch target, console errors
│   │   ├── capture_responsive_viewports.sh # Chụp ảnh đa màn hình qua CDP hoặc headless Chrome
│   │   ├── diff_visual_snapshots.py      # So sánh ảnh Before/After & xuất tri-panel proof
│   │   ├── extract_reference_styles.js   # Trích xuất CSS DNA từ UI chuẩn trên live
│   │   └── sanitize_browser_session.js   # Xóa preview cookies, assert live theme, ẩn popup chắn màn hình
│   ├── perf/
│   │   └── audit_performance.py          # Profiler Web Vitals + CLI/Docker benchmark + bundle/image size + container burst
│   ├── data/
│   │   └── audit_db_safety.py            # Kiểm tra lock migration zero-downtime + EXPLAIN ANALYZE read-only + DB pool/locks
│   ├── security/
│   │   ├── audit_blast_radius.py         # Kiểm tra rò rỉ secret & file sửa ngoài phạm vi 02
│   │   └── audit_diff_quality.py         # Quét rủi ro diff (+ lines) & anti-hardcoding (WARN): SQLi, shell, N+1, URLs/fallbacks/IDs/hex/i18n
│   ├── network/
│   │   ├── audit_api_contract.py         # Kiểm tra REST/GraphQL contract, breaking-change diff, auth guard & burst p95/p99
│   │   └── probe_remote_receipt.py       # Gatekeeper chờ remote preview/CDN nhận asset mới (max 30s)
│   ├── governance/
│   │   ├── audit_docker_health.py        # Kiểm tra read-only Docker container (OOMKilled, unhealthy, restart loop, crash log)
│   │   ├── audit_shopify_fleet.py        # Quét toolchain & git base đa dự án Shopify
│   │   ├── audit_task_health.py          # Kiểm toán hygiene, khớp Status 01 <-> Verdict 03 & file evidence
│   │   ├── detect_toolchain.py           # Nhận diện framework, package manager & archetype (< 15ms)
│   │   ├── lint_handover.py              # Kiểm tra comment Option B (cấm emoji, jargon, link chung chung)
│   │   ├── scaffold_task.sh              # Khởi tạo thư mục task (--epic / --et-only)
│   │   └── triage_feedback.py            # Đọc feedback_ledger.json & tạo khung Delta Plan
│   ├── git/
│   │   ├── diff_fingerprint.sh           # Sinh SHA-256 deterministic của commit + working diff
│   │   └── git_preflight.sh              # Kiểm tra branch & working tree trước khi sửa code
│   └── runners/
│       └── verify_tier1.sh               # Chạy trọn bộ Tier 1 đa ngôn ngữ/Docker (build, lint, test, diff quality, docker health)
├── references/                           # Tài liệu chuyên sâu nạp theo nhu cầu (lazy-load)
│   ├── code_hygiene_conventions.md
│   ├── epic_decomposition.md
│   ├── three_lens_heuristics.md
│   ├── two_gate_review.md              # Index → gate1_plan_review / gate2_code_review / debug_protocol
│   ├── gate1_plan_review.md
│   ├── gate2_code_review.md
│   ├── debug_protocol.md
│   └── verification_matrix.md
├── resources/
│   ├── README.md
│   ├── data/edge_cases/                  # Bộ vector stress test biên & empty state
│   │   ├── boundary_test_vectors.json
│   │   └── empty_states_fixtures.json
│   ├── rubrics/                          # Rubric đánh giá cho BA/QA/UX, thẩm mỹ & security
│   │   ├── aesthetic_inspection_rubric.yaml
│   │   ├── blast_radius_security_rubric.yaml
│   │   └── evaluation_criteria.yaml
│   └── templates/                        # Biểu mẫu chuẩn (canonical, delta, handovers, escalations)
│       ├── canonical/
│       ├── delta/
│       ├── escalations/
│       └── handovers/
└── tests/
    └── test_skill_scripts.py             # Bộ test tự động (< 1s) kiểm tra toàn bộ contract của skill
```
