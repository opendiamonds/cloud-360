# 程式產生計畫

單元 `email-mfa-auth`。核准前只寫計畫與測試指示，不改應用程式碼。

## Summary

- Builds: 信箱註冊、Google／密碼登入、TOTP 與恢復碼、舊帳號綁定、密碼重設，完成第二因子後才發 Cloud-360 JWT
- Touches: `backend/services/auth.py`、`backend/services/user_router.py`、`backend/database.py`、`schema_rbac.sql`、`frontend/src/pages/LoginPage.tsx`、環境範本與 `openapi.json`
- Tests: 約 35 個後端 unittest／TestClient，加上 1 支登入 Playwright e2e，寄信在 CI stub

## Testing Contract

```json
{
  "version": 1,
  "methodology": "custom",
  "source": "team",
  "ordering": "變更範圍內的測試義務（含已核可的 A／B／C、本輪 Q5 的寄信 stub、本輪 Q6 的登入 e2e，以及 ADR-0006 點名核心若被本 intent 改到）必須與實作同一 PR 齊備，合併前測試套件須維持綠燈，不得把測試留到後續 PR。",
  "scope": "classic",
  "test_strategy": "standard",
  "project_type": "brownfield",
  "applicable_notes": [
    {
      "layer": "org",
      "text": "We treat tests as a first-class deliverable in every Bolt. Specific\nmethodology — TDD, BDD, ATDD, or classic test-after — is captured by the\ntesting-strategy stage when it ships.\n\nUntil then, our default per scope is:\n- `mvp`, `enterprise`, `feature`, `infra` → tests written alongside\n  code; minimum 80% line coverage; tests run in CI before merge.\n- `bugfix`, `security-patch` → regression test for the specific\n  bug/vulnerability; existing test suite must remain green.\n- `poc`, `refactor`, `workshop` → existing test suite remains green;\n  no new test floor required.\n\nAffirm a stricter posture in `team.md` if the team commits to one."
    },
    {
      "layer": "team",
      "text": "- **Methodology**: custom\n- **Methodology evidence**: 本輪 Q2 定案 A，維持 `custom`。Inception 的 `phases/inception.md` 要求 user stories 的 acceptance criteria 使用 Given/When/Then（BDD 形狀）；Construction 不強制先寫失敗測試再寫實作（非 TDD）。Backend 以 `unittest`＋`hypothesis` 覆蓋純函式與部分 HTTP；Frontend 唯一自動化層是 Playwright e2e。已核可的 A／B／C 底線要求變更與測試同一輪落地。驗收條件用 BDD 形狀、Construction 不走 TDD 閘門，兩種節奏並存，故 token 為 `custom`。\n- **Ordering**: 變更範圍內的測試義務（含已核可的 A／B／C、本輪 Q5 的寄信 stub、本輪 Q6 的登入 e2e，以及 ADR-0006 點名核心若被本 intent 改到）必須與實作同一 PR 齊備，合併前測試套件須維持綠燈，不得把測試留到後續 PR。\n\n### 既成事實（HEAD `7a9da75` 覆核）\n\n- **Backend 測試框架**為 Python 內建 `unittest` + `hypothesis` + `unittest.mock`，**未使用 pytest**（`backend/requirements.txt` 無 pytest；全庫無 `.coveragerc`／`ruff.toml`／`pyproject.toml`）。CI backend job 以 `python -m unittest discover -s tests -v` 執行。測試 DB 策略見 `backend/tests/helpers.py`：**只在真的沒裝 `psycopg`（v3）時才 stub**；改走 in-memory SQLite；多執行緒路徑另用暫存檔 SQLite；每 session `ensure_role_permissions_seeded(db, force=True)`。規模：`backend/tests/` **154** 個 `*.py`，其中 **148** 個 `test_*.py`。\n- **真實 PostgreSQL**：CI `memory-schema` 與 `concurrency` job 使用 `pgvector/pgvector:pg18`；`backend/tests_pg/` 有 **7** 個 `test_*.py`，由 `python -m unittest discover -s tests_pg -v` 執行。`ci.yml` 該步驟註解仍寫「六支檔」，與磁碟上 7 支不一致——註解過期，檔數以實算為準。\n- **Redis 測試**：`backend/tests_redis/` 有 **1** 個 `test_*.py`（`test_work_item_lua.py`）＋ `__init__.py`。`.github/workflows/` 對 `tests_redis` **0** 命中。**本輪 Q7 定案（A）**：本 intent 不重開此落差；`tests_redis` 維持不在 CI。若本 intent 用到 Redis，以既有 unit／TestClient 覆蓋應用層。\n- **Frontend e2e** 為 Playwright（chromium 單一 project），`retries: process.env.CI ? 1 : 0`。`ui-regression` gh-aw workflow 每 PR 對短生命週期 stack 執行並回報 Kiwi TCMS。**這是真閘門**：讀 `pw-report.json` 的 `.stats.unexpected`，非 0 即 `exit 1`；容忍 `stats.flaky`。現有 e2e **15** 支 `*.spec.ts`。登入頁有自動化碰到（例如 `entry-page.spec.ts` mock `POST /api/auth/login`）；`estimate-workspace.spec.ts` 已存在。主 CI 的 `ci.yml` **不跑** Playwright。\n- **Frontend 完全沒有 unit／component 測試框架**：`frontend/package.json` 的 `devDependencies` 無 vitest、無 jest、無 `@testing-library/*`；`scripts` 的測試指令只有 `test:e2e`（另有 `lint`、`build`、型別契約檢查）。前端的唯一自動化驗證層就是 Playwright e2e。已核可決定 D（不引入前端 unit 框架）本輪未重開。\n- **Property-based testing**：`backend/tests/` 內 **30** 個測試檔 import hypothesis，合計 **92** 處 `@given(`。其中 `test_work_orchestrator_model.py` import hypothesis 但 `@given(` 為 0（改走 `RuleBasedStateMachine`）。`project.md` ADR-0006 點名的三個 hard-constraint 落點（IaC generator、cost calculator、agent routing）維持原清單。**本輪 Q4 定案（A）**：不擴大 ADR-0006 清單；信箱正規化、OTP／TOTP 驗證沿用一般 unittest，有純函式再視情況加 Hypothesis，不升格為同級 PBT 核心。\n- **HTTP 層 TestClient 現況**：`backend/tests/` 有 **42** 個 `test_*.py` 含 `TestClient`。`test_auth.py` 同時有 hypothesis 與 TestClient（`def test_` **14** 處）。`test_me_endpoint.py` 存在。全庫 `backend/**/*.py` 對 `mfa`／`totp`／`otpauth` **0** 命中——MFA 測試不存在，因為功能不存在。\n- **完全沒有覆蓋率量測機制**（無 `.coveragerc`、CI `ci.yml` 對 `coverage` **0** 命中）。`org.md` 宣告的「最低 80% line coverage」目前**既無法量測也無法強制，是宣告而非閘門**。本檔不弱化 `org.md` 原文。\n- **既有授權測試**：除 service 層（`test_rbac.py` 等）外，已有多支 HTTP／TestClient 授權測試。\n\n### 已核可測試底線（Q4 定案：A + B + C，D 不採）— 持續有效\n\n- **A — 授權矩陣變更需 allow/deny 雙向測試**：任何 `role_permissions` 預設值變更，必須有測試同時驗證「該角色能做到」與「其他角色做不到」。\n- **B — 新增或修改 HTTP 端點需 `TestClient` 測試**：斷言其 status code 與 `response_model` 的欄位集合。`get_db` 與 `get_current_user` 為穩定的模組層函式，可用 `app.dependency_overrides` 覆寫。新測試檔放進 `backend/tests/` 即被 `python -m unittest discover -s tests` 撿到。CI 的 OpenAPI drift 檢查會要求同步更新 `openapi.json`（本輪實算 **73** 條 path）。\n- **C — 前端資料形狀變更需 e2e 斷言**：用既有 Playwright。\n- **D（不採用）— 引入前端 unit／component 測試框架**。\n\n- **Q3 定案（A）— C1 HTTP 消費者的最小授權測試義務**：即使 `role_permissions` seed 未改，第一個 C1 HTTP 端點落地時仍須 allow/deny 雙向 TestClient。此條鎖定 C1／`/api/cost*`，不自動套到本 intent 的認證端點。\n\n### 本輪定案（intent `261225-email-mfa-auth`，訪談 Q2–Q8）\n\n- **Q2 定案（A）**：Methodology 維持 `custom`（見節首）。\n- **Q3 定案（A）**：新的登入／註冊／雙因子 HTTP 端點**只套用既有 B**——每個新／改端點測 status 與 `response_model` 欄位集合即可。不比照 C1 追增多向認證案例，也不把「未登入／因子未完成／成功」寫成額外 ALWAYS。\n- **Q4 定案（A）**：不擴大 ADR-0006 PBT 核心清單。\n- **Q5 定案（A）**：CI 與單元測試一律 stub／mock 寄信埠；真實寄信只走手動＋TCMS。`TESTING.md` 把 CI 無法保證的外部服務列入手動桶，本條與該契約一致。\n- **Q6 定案（A）**：本 intent 的 Playwright e2e 最少斷言登入頁出現信箱欄、送出後能進入已登入狀態；若第二因子存在，在同一案走完。不另強制三態挑戰失敗案或註冊／驗證信流程案（那些若存在，仍受既有 C 規則與 B 規則約束，但不因本題升格）。\n- **Q7 定案（A）**：本 intent 不把 `tests_redis` 納入 CI。\n- **Q8 定案（A）**：`project.md` 的 `tcms-test-cases` Mandated 優先於 classic 計畫的 Skip。本 intent 的 construction 仍須跑完該 stage 四項產出與驗證（覆蓋盤點、手動測案、自動化腳本含突變驗證、`/tcms-verify`）。真實寄信落在「只能手動」桶時，依 Q5 寫入手動測案並同步 TCMS。\n\n### 80% 覆蓋率門檻的定位\n\n**維持 `org.md` 原文，不在本檔弱化或改寫其宣稱。** 如實記載目前無法量測、無法強制的現況，並以 A／B／C 作為現階段變更範圍內、二元可判、零工具成本的實際門檻。導入 `coverage.py` 仍列為待補承載機制，本輪未重開。\n\n---"
    },
    {
      "layer": "project",
      "text": "**Property-based testing 為 hard constraint**（ADR-0006）。下列核心模組的測試必須包含 property-based 測試，不得只有 example-based：IaC generator、cost calculator、agent routing。其餘模組沿用 `org.md` 的預設門檻。"
    }
  ],
  "obligations": {
    "strategy": "standard",
    "strategy_volume": [
      "Five to eight tests per component.",
      "Unit tests plus integration tests for key boundaries.",
      "Add E2E, performance, or security tests when requirements demand them."
    ],
    "scope_floor": [
      "Keep the existing test suite green.",
      "This scope adds no extra new-test floor beyond the selected test strategy."
    ],
    "combination_rule": "Apply every selected-strategy obligation and every scope-floor obligation; neither replaces the other, and a targeted scope regression may add the narrowest necessary test type beyond the strategy default."
  },
  "plan_profile": {
    "methodology": "custom",
    "runner_step": "Verify the existing test runner/configuration and record the exact unit-scoped command.",
    "runner_ready_before_first_test": true,
    "testable_layers": [
      "Data model / database behavior",
      "Repository / data access",
      "Business logic",
      "API / endpoint",
      "Frontend behavior"
    ],
    "steps": [
      "Project structure and production configuration skeleton.",
      "Verify the existing test runner/configuration and record the exact unit-scoped command.",
      "Custom ordering - 變更範圍內的測試義務（含已核可的 A／B／C、本輪 Q5 的寄信 stub、本輪 Q6 的登入 e2e，以及 ADR-0006 點名核心若被本 intent 改到）必須與實作同一 PR 齊備，合併前測試套件須維持綠燈，不得把測試留到後續 PR。",
      "Implementation and tests - preserve that exact ordering; do not convert it to layer-local TDD.",
      "Environment/build configuration.",
      "Documentation and traceability."
    ]
  },
  "input_sha256": "sha256:69ae76131de3de863879905f5a7b518cf4bb32ebc0979452d6c026174a5752b3",
  "contract_sha256": "sha256:4b979aed08ecc0eaf0179387d4d719b0797371c6daf245305fc3bfdaf4c3874d"
}
```

## 來源

承接 `functional-spec`、`rules`、`entities`、`contract-summary`、`performance-design`、`security-design`、`infrastructure-specification`、`unit-of-work`、`requirements`。畫面步驟以 `frontend-components` 為準。

## 步驟

### Step 1. 結構與設定骨架

- [x] 在 `users` 補 `email`、`supabase_user_id`、`email_verified`、`mfa_enabled`；`password_hash` 改為可空，只給未綁定舊帳號。
- [x] 新增 PendingSignup、AuthChallenge、RecoveryCode、次數窗、最早可接受簽發時間設定列。
- [x] 新增後端轉接：瀏覽器不直連 Supabase。CI 與單元測試 stub 寄信與身分埠。
- [x] 新環境變數骨架先列鍵名，值不進版控。不開通付費方案。

對應故事：US1.1、US2.1、US3.1、US4.1、US5.1。

### Step 2. 確認既有測試跑得動

- [x] 確認後端 `unittest` 與前端 Playwright 仍可用。
- [x] 把本單元指令寫進 `unit-test-instructions.md`。第一個測試步驟前，這些指令必須可執行。

### Step 3. 自訂順序

- [x] 變更範圍內的測試與實作同一輪齊備。不改成逐層先寫失敗測試。
- [x] 新或改的認證 HTTP 端點用 TestClient 斷言 status 與欄位集合。
- [x] CI stub 寄信。登入 e2e 斷言信箱欄，並走完第二因子後已登入。

### Step 4. 實作與測試（同一輪）

- [x] 資料層：`schema_rbac.sql` 與 `backend/database.py` 啟動補丁可重跑；正規化信箱唯一；恢復碼使用時間原子寫入。
- [x] 業務層：註冊驗證後才建 pending；第一因子後建 5 分鐘挑戰；TOTP 或未使用恢復碼通過才發完整 JWT；切換門檻拒絕舊憑證；本機豁免只在允許的 local 開關。
- [x] API 層：保留 `login`／`register`，成功改回 `next`；新增驗證、Google、挑戰、綁定、舊帳號綁定、忘記／重設路徑；`/me` 加 `email` 與 `mfa_enabled`，仍回 `username`。
- [x] 連線門檻：業務 HTTP、大腦與協作連線只接受完整 JWT。
- [x] 畫面：`/login` 依 `next` 切步驟；互動元件加 `data-testid`；側欄、分享、成員、管理仍顯示 username。
- [x] 同步寫本單元測試檔，見 `unit-test-instructions.md`。

對應故事：US1.1、US1.2、US2.1、US2.2、US2.3、US2.4、US3.1、US3.2、US3.3、US4.1、US5.1、US5.2、US6.1。

### Step 5. 環境與建置設定

- [x] 更新 `backend/.env.example`、`deploy/.env.example`、`deploy/render-env.sh`、`deploy/docker-compose.deploy.yml`、`deploy/docker-compose.test.yml`。
- [x] 非 local 缺必要鍵時啟動失敗並指出鍵名。部署範本不寫本機來源。
- [x] 更新 `openapi.json` 與前端型別。跑 `python3 scripts/validate_env_contract.py`。

### Step 6. 文件與追溯

- [x] 同步 `DEPLOY.md`；本機前置若變，同步 `LOCAL-DEV.md`。
- [x] 寫 `code-summary.md`、`source-manifest.json`、`traceability.json`。
- [x] 真實寄信留給手動與後續測試案例管理，不放進 CI。

## 不做

不新增獨立登入服務。挑戰不放 Redis。不引入前端單元測試框架。不擴大 PBT 清單。不開通付費方案；若免費額度不夠寄信，先問再決定。
