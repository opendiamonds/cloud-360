# 程式品質評估

評分：good／fair／poor。依據是讀到的結構與本次聚焦程式。

| 項目 | 評分 | 依據 |
|---|---|---|
| 命名 | good | story id、test id、capability id 與註解規則編號對得上 |
| 函式大小 | fair | `brain_gateway.py`、`ObjectPicker.tsx` 仍大；純函式區（decisions／rules）較短 |
| 錯誤處理 | good | 分享拒絕 `ProjectAccessRejected`；不可見與不存在共用 404 |
| 測試存在 | good | `test_project_access_http.py`、`test_intent_routing_decisions.py`、e2e clarify／picker |
| 重複 | fair | 空狀態 agent 卡與側欄功能組、可路由能力與 UI 卡三套清單 |
| 死碼與註解漂移 | fair | 部分 router／membership 檔頭仍寫「成員可見性」，實作已轉 `project_access`；先前 CodeKB 寫「分享未實作」已過期 |

## 測試

- `backend/tests`：unittest；分享 HTTP、意圖路由 hypothesis。
- `backend/tests_pg`／`tests_redis`：schema／session。
- `frontend/tests/e2e`：Playwright（含 brain clarify）；CI frontend job 不含 e2e，e2e 在 `ui-regression`。
- 契約：`validate_repo_contract.py`、`validate_env_contract.py`、OpenAPI／WS 漂移閘。

## 靜態檢查與 CI

frontend：`npm run lint`、`tsc`、vite build。backend：import `main`、unittest。Jobs：gate、repo-contract、frontend、backend、memory-schema、concurrency、docker-build；另有 deploy。

## 技術債（含 261213 相關）

- 入口空狀態硬編碼 agent 範例，未對齊側欄頂層功能組。
- `ROUTABLE_CAPABILITIES` 僅三個；IaC 等能力無法交辦，亦無導頁回應。
- ObjectPicker 資料含共享、選取鎖擁有者；大腦 catalog `list_systems` 仍擁有者斷言。
- 權限矩陣 B／E／F／G／H 與 C2／C3 仍超前於路由。
- 大型檔：閘道、圖產生、使用者 router。
