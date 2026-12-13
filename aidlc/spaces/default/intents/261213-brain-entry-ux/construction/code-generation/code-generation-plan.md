# Code Generation Plan — 261213-brain-entry-ux

## Summary

- Builds: 入口大功能卡（與側欄同源）、子服務反問交辦／導頁、自行輸入最多三個推薦提示、切換對象可用共享專案
- Touches: `frontend/src/components/brain/*`、`Sidebar` 共用導覽模組、`objectPicker*`、`backend/services/intent_routing*`、`brain_gateway`、`HierarchyFacade`
- Tests: 後端 unittest + Hypothesis（routing／推薦純函式）約 8–12；Playwright e2e 回歸約 3–4（入口大功能、推薦提示、共享專案可選）

## Testing Contract

```json
{
  "version": 1,
  "methodology": "test-after",
  "source": "fallback",
  "ordering": "Implement each testable layer, then write and run that layer's tests.",
  "scope": "bugfix",
  "test_strategy": "minimal",
  "project_type": "brownfield",
  "applicable_notes": [
    {
      "layer": "org",
      "text": "We treat tests as a first-class deliverable in every Bolt. Specific\nmethodology — TDD, BDD, ATDD, or classic test-after — is captured by the\ntesting-strategy stage when it ships.\n\nUntil then, our default per scope is:\n- `mvp`, `enterprise`, `feature`, `infra` → tests written alongside\n  code; minimum 80% line coverage; tests run in CI before merge.\n- `bugfix`, `security-patch` → regression test for the specific\n  bug/vulnerability; existing test suite must remain green.\n- `poc`, `refactor`, `workshop` → existing test suite remains green;\n  no new test floor required.\n\nAffirm a stricter posture in `team.md` if the team commits to one."
    },
    {
      "layer": "team",
      "text": "### 既成事實\n\n- **Backend 測試框架**為 Python 內建 `unittest` + `hypothesis` + `unittest.mock`，**未使用 pytest**。CI 以 `python -m unittest discover -s tests -v` 執行（`ci.yml`）。測試 DB 策略見 `backend/tests/helpers.py`：在任何 DB import 前 `sys.modules.setdefault(\"psycopg2\", MagicMock())`，改走 in-memory SQLite，每 session `ensure_role_permissions_seeded(db, force=True)`。規模：`backend/tests/` 21 個測試檔（HEAD `c3de2c8`；2026-08-06 版「14 個」已過時）。\n- **Frontend e2e** 為 Playwright（chromium 單一 project），涵蓋登入與 RBAC 可視性；`ui-regression` gh-aw workflow 每 PR 對短生命週期 stack 執行並回報 Kiwi TCMS。**這是真閘門**：`post-steps` 讀 `pw-report.json` 的 `.stats.unexpected`，非 0 即 `exit 1`；容忍 `stats.flaky`，`retries: 1`。HEAD 現有 e2e 涵蓋 Admin 最後活動與分頁，**無成本頁 e2e**。\n- **Frontend 完全沒有 unit／component 測試框架**：`frontend/package.json` 的 `devDependencies` 只有 `@playwright/test`，無 vitest、無 jest、無 `@testing-library/*`；`scripts` 只有 `test:e2e`。前端的唯一自動化驗證層就是 Playwright e2e。\n- **Property-based testing**：7 個檔共 13 個 `@given`（HEAD `c3de2c8`；覆蓋 `test_design_agent`、`test_wa_rule_engine`、`test_diagram_builder`、`test_diagram_icons`、`test_collab`、`test_auth`、`test_activity`），皆落在純函式模組，屬自發良好實踐。`project.md` ADR-0006 點名的三個 hard-constraint 落點（IaC generator、cost calculator、agent routing）中，**cost calculator 在本 repo 尚無對應實作模組**，故該約束目前對 repo 現況為 N/A（非豁免、非違反）。本 intent 若新建 calculator 模組，ADR-0006 PBT 約束隨即由 N/A 轉為 blocking。\n- **HTTP 層 TestClient 現況**：`backend/tests/test_user_list_endpoint.py` 用 `starlette.testclient.TestClient` 測 `/api/auth/list` 分頁欄位（樣板在 `tests/helpers.py`）。此為現行唯一 TestClient 使用例；**無 cost router 可測**。\n- **C1 / pricing 測試完全缺席**：無 `test_cost*`；`'C1'`／`\"C1\"` 在 `backend/tests/` 0 命中；`test_rbac.py` 不覆蓋 C1／C2／C3。WA `COST-*` findings 連 example-based 測試都沒有。\n- **完全沒有覆蓋率量測機制**（無 `.coveragerc`、無 `coverage`／`pytest-cov`、CI 無 coverage step）。`org.md` 宣告的「最低 80% line coverage」目前**既無法量測也無法強制，是宣告而非閘門**。\n- **既有授權測試皆在 service 層**：`test_rbac.py`、`test_j5_authz.py`、`test_review_authz.py` 皆非 HTTP 層測試。\n\n### 本輪新增規則（Q4 定案：A + B + C，D 不採）\n\n依據：本 intent 的六道現有 CI 閘門（`repo-contract`、frontend lint、`tsc -b`、backend import smoke、backend `unittest`、`ui-regression`）逐一查證後，**對「後端漏欄位、序列化成 null、前端渲染成空白」這條失敗路徑全部無效**——不是覆蓋率不足的程度問題，是這條變更路徑上沒有任何自動化斷言存在的有無問題。三項零新依賴的測試底線本輪起生效：\n\n- **A — 授權矩陣變更需 allow/deny 雙向測試**：任何 `role_permissions` 預設值變更，必須有測試同時驗證「該角色能做到」與「其他角色做不到」。零新依賴，直接擴充既有 `test_rbac.py`／`test_j5_authz.py` 形狀。C1 的 RBAC seed 種子已存在（`FinOps_Analyst` 與 C1 相關欄位）；若本 intent 改動 C1 預設值（例如讓架構師 edit 時數），屬 seed 變更，須 A 規則測試。\n- **B — 新增或修改 HTTP 端點需 `TestClient` 測試**：斷言其 status code 與 `response_model` 的欄位集合。採用成本為零——`backend/requirements.txt` 已含 `fastapi[standard]` 與 `httpx`，`starlette.testclient.TestClient` 前置條件已滿足；新測試檔放進 `backend/tests/` 即被現有 `python -m unittest discover -s tests` 撿到；`get_db`（`database.py:31`）與 `get_current_user`（`services/auth.py:39`）為穩定的模組層函式，可用 `app.dependency_overrides` 覆寫；以 `TestClient(app)` 直接使用不觸發 `@app.on_event(\"startup\")` 的 `init_db()`，不需要真實 DB。C1 若新增 `/api/cost*` 端點，須依 B 規則補 TestClient 測試，且 CI 的 OpenAPI drift 檢查會要求同步更新 `openapi.json`。\n- **C — 前端資料形狀變更需 e2e 斷言**：例如本次 Admin 表格加欄，須新增至少一個 Playwright case 斷言表頭出現該欄位、且至少一列顯示值或既定的「從未」佔位。用既有 Playwright，不需新依賴，且是目前**唯一**能碰到前端頁面的自動化層。C1 若新建 Cost 頁，資料形狀為全新，須 C 規則 e2e 斷言。\n- **D（不採用）— 引入前端 unit／component 測試框架**：需新增依賴（Vitest 或類似），成本明顯較高，且屬獨立的工具鏈決策，不由本次加欄 feature 夾帶。C 項的 e2e 斷言已覆蓋本 intent 的加欄驗證需求。\n\n- **Q3 定案（A）— C1 HTTP 消費者的最小授權測試義務**：即使 `role_permissions` seed 資料未修改（C1 種子已存在於 `rbac_seed_data.py`），第一個 C1 HTTP 端點落地時仍須補 allow/deny 雙向 TestClient 測試——「具 C1 權限的角色應收到 2xx」與「無 C1 權限的角色應收到 403」兩個案例缺一不可。此為 A 規則與 B 規則的交叉要求，適用於本 intent 新增的任何 `/api/cost*` 端點。\n\n### 80% 覆蓋率門檻的定位\n\n**維持 `org.md` 原文，不在本檔弱化或改寫其宣稱**（把「80% 是目標不是閘門」寫進 `team.md` 會構成 `team.md` 弱化 `org.md` 的矛盾，屬 §13 learning admission 應擋下的形狀）。如實記載目前無法量測、無法強制的現況（見上），並以上述 A/B/C 三項變更範圍內、二元可判、零工具成本的規則作為現階段的實際門檻。導入 `coverage.py` 量測工具列為待補承載機制（見 `discovered-rules.md`）。\n\n---"
    },
    {
      "layer": "project",
      "text": "**Property-based testing 為 hard constraint**（ADR-0006）。下列核心模組的測試必須包含 property-based 測試，不得只有 example-based：IaC generator、cost calculator、agent routing。其餘模組沿用 `org.md` 的預設門檻。"
    }
  ],
  "obligations": {
    "strategy": "minimal",
    "strategy_volume": [
      "One verifiable test per requirement at the narrowest effective level.",
      "At least one happy-path unit test per component.",
      "Unit tests are the default; a bugfix/security scope floor may require an integration or E2E regression when that is the narrowest level that reproduces the defect."
    ],
    "scope_floor": [
      "Include a targeted regression for the bug or vulnerability.",
      "Keep the existing test suite green."
    ],
    "combination_rule": "Apply every selected-strategy obligation and every scope-floor obligation; neither replaces the other, and a targeted scope regression may add the narrowest necessary test type beyond the strategy default."
  },
  "plan_profile": {
    "methodology": "test-after",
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
      "Data model / database behavior - implement.",
      "Data model / database behavior - write and run its tests after implementation.",
      "Repository / data access - implement.",
      "Repository / data access - write and run its tests after implementation.",
      "Business logic - implement.",
      "Business logic - write and run its tests after implementation.",
      "API / endpoint - implement.",
      "API / endpoint - write and run its tests after implementation.",
      "Frontend behavior - implement.",
      "Frontend behavior - write and run its tests after implementation.",
      "Environment/build configuration.",
      "Documentation and traceability."
    ]
  },
  "input_sha256": "sha256:0cfe03b3920a74d39caf73bc92dc5f3c52dde61e81bef29409667dfcc9bc61e2",
  "contract_sha256": "sha256:476925f8baa90e7a9103d7f608b8e4f81223e3ef87cfac3a9a2cce4b3a16ce31"
}
```


## Traceability（需求 → 步驟）

| FR / NFR | Plan steps |
|---|---|
| FR1 | Step 3–4, 11–12 |
| FR2 | Step 5–8, 11–12 |
| FR3 | Step 9–10, 12 |
| FR4 | Step 6–8, 11–12 |
| NFR1–5 / ADR-0006 PBT | Step 2, 7–8, 12–14 |

## Implementation steps

### Step 1 — Project structure（略）

- [x] 確認零 Unit bugfix：產出於 `<record>/construction/code-generation/`；應用程式碼改 workspace 根目錄既有檔，不複製檔案。
- [x] Data model / DB migration：**N/A**（不改 schema／seed；`schema_rbac.sql`／`DEPLOY.md` 無需同步）。

### Step 2 — Verify test runners

- [x] 確認後端：`cd backend && python -m unittest discover -s tests -v` 可跑（本機／既有 CI）。
- [x] 確認前端 e2e：`cd frontend && npx playwright test`（或專案慣用 script）；紀錄單位指令於 `unit-test-instructions.md`。
- [x] 不新增 vitest／jest（team Testing Posture D 不採）。

### Step 3 — Shared nav feature-group source（Business logic / Frontend）

- [x] 抽出側欄頂層功能組定義為單一模組（例如 `frontend/src/nav/featureGroups.ts`），欄位至少：`id`、`label`、`excludeFromBrainEntry`、子服務列表（`path`、`story`／權限鍵、`brainName`、`capability?`、`dispatchable`）。
- [x] `Sidebar.tsx` 改為消費同一來源；**行為不變**（仍排除邏輯由既有 `can`／`canArch`）。
- [x] 入口排除組：`專案管理`、`系統管理／使用者管理`（`excludeFromBrainEntry: true`）；之後新增大功能只要加進此來源且未排除，入口自動出現（FR1.2）。
- [x] NFR4：入口與側欄呼叫**同一** `can`／`canArch`（設計定稿：禁止「或同等」別名）。

### Step 4 — FR1 EntryEmptyState

- [x] 改寫 `EntryEmptyState.tsx`：卡片＝有權限可展開的頂層組（架構／成本／基礎建設…），不再用六張硬編碼 agent 範例句。
- [x] 空清單時一句說明 + 保留直接輸入（FR1.3）；加 `data-testid`。
- [x] 點選大功能：**立刻**觸發 FR2 反問路徑（送出結構化意圖／本地開啟 clarify），不得只填輸入框結束（FR1.4）。實作：本地展開子服務清單（`brain-subservices`），不經伺服器往返。

### Step 5 — FR2 子服務反問與交辦／導頁

- [x] 後端／前端協定：大功能選定後回 `CLARIFY`（或同等）列出該組有 view 權限的子服務；顯示大腦慣用名、路徑對齊側欄（FR2.1；OQ1 文案可在實作定稿）。
- [x] 擴充可交辦集合：既有三能力維持；IaC 等無法交辦者走導頁按鈕（FR2.2／FR2.3；OQ2：能交辦就交辦，否則導頁）。
- [x] 選定／回絕沿用既有反問狀態機（FR2.4）；點選路徑**不得**再落到「我不確定你指的是哪一件事」自由文猜測。
- [x] NFR5：routing／turn 日誌可區分 `delegate`／`navigate`／`recommend`（設計定稿欄位）。

### Step 6 — FR4 自行輸入推薦（≤3）

- [x] 自由文送出：分析意圖 → 最多三個有權限相關子服務提示；可少於三、不湊無關項（FR4.1／FR4.2）。
- [x] 若 FR2 pending 未結束又自行輸入：取消 FR2 pending，改走 FR4（FR4.1）。
- [x] 點選後同 FR2.2／FR2.3；回絕對齊 FR2.4 結束態（FR4.3）。
- [x] 無可推薦：一句說明 + 保留輸入；不推薦專案／系統管理（FR4.4）。
- [x] 排序規則依 OQ3（設計定稿：相關度優先，同大功能可多子服務）。

### Step 7 — Routing／推薦純函式（Business logic）+ tests

- [x] 將推薦候選篩選、權限過濾、≤3 截斷做成可測純函式（backend 或 shared 規則模組）。
- [x] **Implement then test**（test-after）：example-based unittest 覆蓋 FR4 邊界。
- [x] **Hypothesis PBT**（NFR3／ADR-0006）：對 routing／推薦純函式補性質（例如：輸出 ⊆ 有權限集合、長度 ≤ 3、不含 exclude 組）。
- [x] Repository／API 新 HTTP 端點：本輪**未**新增 REST（僅 WS 契約加欄位），API TestClient 步驟 **N/A**；WS 契約由 `ws-contract.json`／`check:ws-types` 與閘道整合測試把關。

### Step 8 — brain_gateway／orchestrator 整合

- [x] `below_threshold`／自行輸入路徑改為 FR4 推薦（可含導頁候選），取代僅三 ROUTABLE 的糊塗反問為唯一出口。
- [x] 結構化「選大功能／選子服務」路徑短路交辦或導頁。
- [x] 日誌 action 可區分（NFR5）。

### Step 9 — FR3 切換對象（Repository／Frontend）

- [x] 移除 ObjectPicker 對非擁有者的選取鎖（`isOwnedByMe` 不再擋 `selectable`）；`canCreateSystem` 仍依權限（FR3.1／FR3.3）。
- [x] `HierarchyFacade.list_systems`（及相關 catalog／解析）改為 `can_see_project` 可見即可，不再 `assert_project_owned_by` 擋共享專案（FR3.2）。
- [x] 平台管理員大腦選單仍＝自建∪被分享，不帶全庫（FR3.4）。
- [x] allow／deny 雙向單元測試（NFR2／team A 形狀，針對共享可見 vs 不可見）。

### Step 10 — FR3 tests after implement

- [x] `backend/tests/`：共享專案可 list systems；非可見仍 404／不可見。
- [x] Playwright：切換對象可選共享專案並展開可見產物（或最小可斷言選取成功）。

### Step 11 — Frontend FR1／FR2／FR4 implement

- [x] 接線 EntryEmptyState、ClarifyCandidates（或新 RecommendTips UI）、導頁按鈕、`data-testid`。
- [x] a11y／e2e mock：新 API／WS 形狀一併 mock（NFR1；避免 unexpected `/api`）。

### Step 12 — Frontend behavior tests（Playwright）

- [x] e2e：有權限使用者入口看到大功能組、看不到專案／系統管理組。
- [x] e2e：點大功能出現子服務反問；點可交辦項有交辦態或 mock 成功；不可交辦項出現導頁按鈕。
- [x] e2e：自行輸入後最多三個推薦提示；回絕後焦點可繼續輸入。
- [x] e2e：共享專案在切換對象可選。

### Step 13 — Environment／build

- [x] 不改 deploy／`.env` 除非必要；若動 openapi 契約同步 `openapi.json`。
- [x] `tsc -b`、frontend lint、backend unittest 綠燈。

### Step 14 — Documentation and traceability

- [x] 撰寫 `code-summary.md`、`traceability.json`（FR→檔案→測試）。
- [ ] 完成後由 architecture-reviewer 檢視 `code-generation-plan`（advisory）。（由 orchestrator 另行指派，本次未執行）

## Out of scope in this plan

- 側欄資訊架構重做、RBAC seed 新增 story、記憶頁當入口大功能、管理員全庫專案、新 LLM 供應商。
