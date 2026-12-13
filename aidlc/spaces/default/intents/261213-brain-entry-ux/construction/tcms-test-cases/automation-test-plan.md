# 自動化測試計畫 — 261213-brain-entry-ux

> 與 `manual-test-cases.md` 覆蓋盤點對齊。本 stage **未新寫**腳本（待自動化桶＝0）；下列皆已在 code-generation 落地並於 build-and-test 重跑綠燈。

## 1. 分層

| 層 | 位置 | 本 intent |
|---|---|---|
| Backend unit／PBT | `backend/tests/test_brain_entry_recommend.py`、`test_hierarchy_shared_project.py` | 推薦純函式、Hypothesis、閘道 stub、共享 hierarchy |
| Backend 契約 | `test_ws_contract.py`、`test_dump_ws_contract.py` | `capability`／`path`／`kind=recommend` |
| Frontend e2e | `frontend/tests/e2e/brain-entry-ux.spec.ts`（及更新的 entry-page／object-picker／project-access／a11y） | FR1–FR4 UI |

無新 HTTP REST 端點 → 無新增 TestClient 檔（team B 規則 N/A）。

## 2. 已自動化項目與斷言

| ID | 測試 | 失敗時代表什麼 |
|---|---|---|
| A-1 | `261213 brain entry ux` › `入口只列有權限的大功能並展開子服務` | 入口又變回範例句卡或點了不展開 |
| A-2 | `…` › `子服務清單只含有權限的項目` | 無權限項仍顯示 |
| A-3 | `…` › `點可交辦子服務送出結構化 capability` | 又改回只填字／猜意圖 |
| A-4 | `…` › `基礎建設子服務導向對應頁面` | IaC 未導頁或誤送 WS |
| A-5 | `…` › `回絕或開始輸入都會收起子服務清單` | pending 清單卡住 |
| A-6 | `…` › `自行輸入得到最多三個推薦並可選定` | recommend 契約／≤3 壞掉 |
| A-7 | `…` › `推薦的導頁項直接前往該頁` | 導頁項卡住 picking |
| A-8 | `…` › `被分享專案與系統可選為作業對象` | 共享專案又被鎖 |
| A-9 | `RecommendPureTest`／`RecommendPropertyTest` | 推薦集合／長度／排除組不變量破 |
| A-10 | `GatewayRecommendTest.*` | 閘道 recommend／delegate／navigate／entry 路徑退回歸 |
| A-11 | `SharedProjectTest.*` | 共享 list_systems／deny 退回歸 |
| A-12 | `NavDriftTest` | 前後端目錄漂移 |

完整指令見 `construction/code-generation/unit-test-instructions.md`。

## 3. 突變驗證（本 stage）

| 突變 | 預期 | 實際 |
|---|---|---|
| 將 `brain_entry_services.MAX_RECOMMENDATIONS` 改為 `99` | `RecommendPureTest.test_limit_is_clamped_to_three` 紅 | **FAIL**：`AssertionError: 6 != 3`（`/tmp/bt_mutation.log`） |
| 還原為 `3` 後重跑同一測試 | 綠 | **OK** |

結論：該測試能抓到「最多三個」被放寬的回歸。

## 4. Open items

無。真實 LLM／staging 路徑見手動 M-1、M-2。

## 5. TCMS 可見性說明

- Playwright 規格註解齊全；CI `ui-regression` junit 可回寫 Kiwi（既有管線）。
- 後端 `unittest` 結果目前不進 TCMS（工具鏈邊界，同 261122 觀察項）；規格仍寫在 code 旁。
