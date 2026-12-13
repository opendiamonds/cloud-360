# Code Summary — 261213-brain-entry-ux

## 結果

FR1–FR4 與測試皆已實作並通過。`code-generation-plan.md` 的步驟已勾選（唯一例外：architecture-reviewer 的 advisory 檢視，需由 orchestrator 另行指派）。

驗證結果：

| 項目 | 結果 |
|---|---|
| 後端全量 `unittest discover` | 1771 個測試，全數通過 |
| `tsc -b`、`npm run lint` | 無錯誤（3 個既有 warning 與本次無關） |
| `check:ws-types`、`check:types` | 通過 |
| `validate_repo_contract.py`、`validate_env_contract.py` | 通過 |
| Playwright（`vite preview` 正式建置） | `brain-entry-ux`（8）、`entry-page`、`object-picker`、`project-access`、`brain-assistant`、`sidebar-landmarks`、`diagram-drafts`、`a11y`、`project-pages` 全數通過 |

`iac-workspace.spec.ts` 與 `regression.spec.ts` 需要真實後端登入（`admin／admin123`），在攔截層環境無法執行，與本次變更無關。

## 設計決議與實作取捨

- **大功能與子服務共用一個來源**：`frontend/src/nav/featureGroups.ts`。側欄的架構／成本／基礎建設三組與入口卡片都用同一個 `canSeeService`（內部走既有 `can`／`canArch`），NFR4 成立。專案管理與系統管理只以 `EXCLUDED_BRAIN_ENTRY_GROUPS`（`excludeFromBrainEntry: true`）標記，沒有服務項目，入口不會出現。基礎建設三項直接取自 `IAC_NAV_ITEMS`。
- **FR2 子服務清單是本地覆蓋層**，不經伺服器往返（計畫允許）。可交辦項以結構化 `capability` 送出 `user_message`，閘道跳過意圖猜測；IaC 導向對應頁面；回絕後焦點回輸入列；使用者開始輸入即收起（FR4.1）。
- **FR4 推薦**：`below_threshold`／不明確的自由文由閘道呼叫純函式 `brain_entry_services.recommend`，最多 3 項、依權限過濾、相關度為 0 的不湊數、永不含專案／系統管理。相關度＝路由分數（缺值取中性分 0.3，低於 0.2 不算）加關鍵字命中（每個 0.5，上限 1.0）。沒有推薦時回一句固定說明。
- **契約新增（皆為可選欄位）**：`UserMessagePayload.capability`（封閉三值）、`ClarifyCandidate.path`、`ClarifyPayload.kind="recommend"`。已重產 `ws-contract.json` 與 `ws-contract.d.ts`；客戶端欄位白名單（NFR5.7）刻意放行 `capability`。一般輸入不帶 `capability`，既有訊框形狀不變。
- **日誌（NFR5）**：`routing_action` 以 `action=delegate|navigate|recommend` 區分；`_ALLOWED` 加入 `action`，仍不含使用者原文（測試以標記字串驗證）。
- **導頁項選定**：伺服器只記錄並靜默結束該輪；前端以 `selectCandidate(..., { resolveLocally: true })` 把該組直接標為已處理再導頁，不會卡在 picking。
- **FR3**：後端 `HierarchyFacade.list_systems`、`resolve_work_target`、`describe_work_target` 改用 `assert_project_in_scope`（擁有者 ∪ 明確分享；不存在與不可見回同一句 not-found）。平台管理員在大腦範圍內**沒有**全庫權限（FR3.4）。前端 `ObjectPicker` 恆傳 `selectable`，`canCreateSystem` 只看 K2 edit（與伺服器 `caller_may_edit` 同一判定）。

## 修改與新增的檔案

### 後端

- 新增：`backend/services/brain_entry_services.py`、`backend/tests/test_brain_entry_recommend.py`、`backend/tests/test_hierarchy_shared_project.py`
- 修改：`backend/services/brain_gateway.py`、`backend/services/brain_ws_contract.py`、`backend/services/hierarchy_facade.py`、`backend/services/hierarchy_service.py`、`backend/scripts/dump_ws_contract.py`、`backend/tests/test_brain_gateway_turn.py`
- 契約產物：`ws-contract.json`、`frontend/src/types/ws-contract.d.ts`

### 前端

- 新增：`frontend/src/nav/featureGroups.ts`、`frontend/tests/e2e/brain-entry-ux.spec.ts`
- 修改：`Sidebar.tsx`、`EntryPage.tsx`、`EntryEmptyState.tsx`、`ClarifyCandidates.tsx`、`ObjectPicker.tsx`、`ObjectPickerGroup.tsx`、`brain/brainSession.ts`、`brain/useBrainConnection.ts`、`brain/testing/wsFrames.ts`
- 既有 e2e 更新：`entry-page.spec.ts`、`object-picker.spec.ts`、`project-access.spec.ts`、`a11y.spec.ts`

## Constraint compliance

| 約束 | 狀態 | 說明 |
|---|---|---|
| Security baseline（ADR-0006） | compliant | 權限在伺服器端再檢查一次（`_permitted_stories`）；`capability` 為封閉集合；日誌不含使用者原文；共享範圍不擴大到管理員全庫 |
| Property-based testing（ADR-0006） | compliant | `RecommendPropertyTest` 4 個 Hypothesis 性質：輸出 ⊆ 允許集合、長度 ≤ 3、無重複、無被排除組、每項相關、決定性、無關則為空 |
| 文件語言（ADR-0009） | compliant | 本檔與 record 內 md 為繁體中文 |
| TCMS 測試案例 | N/A | 本次未新增 TCMS 手動案例文件；自動化案例的描述寫在 code 旁的 `@purpose／@step／@pass` 註解 |
| Schema ↔ deploy 同步 | N/A | 無 schema／seed 變更，`schema_rbac.sql` 與 `DEPLOY.md` 不需更新 |
| `LOCAL-DEV.md` 同步 | N/A | 未動 `database.py` 補丁、`nginx.conf`、`.env.example`、`render-env.sh` |
| `openapi.json` | N/A | 無 REST 變更（只動 WS 契約） |

## 剩餘缺口與後續建議

1. **專案頁的「把作業對象設為這個專案」與「在工作區建立架構圖」仍以 `isOwnedByMe` 鎖住共享專案**（`ProjectTargetNotice.tsx`、`SystemDiagrams.tsx`，`project-pages.spec.ts` 仍斷言該說明）。FR3 範圍只涵蓋「切換對象選單」，故未動；若要一致，需另開變更並改該 spec。
2. 後端推薦目錄（`brain_entry_services.py`）與前端 `featureGroups.ts` 是兩份**手動對照**的資料；`NavDriftTest` 會在路徑、story id、大腦慣用名、capability 任一不一致時擋下，但新增大功能時兩邊都要改。
3. 關鍵字表是啟發式。真實 LLM 路徑沒有自動化覆蓋（本專案既有的結構性盲區）；上線後建議以 `action=recommend` 的日誌觀察命中率。
4. architecture-reviewer 的 advisory 檢視尚未執行。
