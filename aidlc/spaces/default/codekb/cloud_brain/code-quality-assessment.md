# 程式品質評估

評分沿用三檔：good、fair、poor。依據是這次讀到的結構、CI 與 intent 相關程式，不是覆蓋率數字。

| 項目 | 評分 | 依據 |
|---|---|---|
| 命名 | good | story id、facade 方法與前端 test id 跟註解裡的規則編號對得上 |
| 函式大小 | fair | 權限與可見性函式短；`diagram_builder.py` 2474 行、`brain_gateway.py` 2010 行、`user_router.py` 1455 行、`WorkspacePage.tsx` 1359 行 |
| 錯誤處理 | good | 專案與成員把領域例外收成固定的 403／404／409，不可見與不存在共用訊息 |
| 測試存在 | good | `backend/tests` 以 unittest 覆蓋 RBAC、成員、階層、大腦；`tests_pg` 做並行與 schema；hypothesis 用在改選等純函式。CI 沒有覆蓋率門檻 |
| 重複 | fair | 前端 `can()` 與後端 `user_can` 各有一份 A1／A2／A4 收斂與 view 語意，註解要求兩邊對齊，沒有共用模組 |
| 死碼與註解漂移 | fair | `MembersListPage` 仍寫自動改選升任沒有 K3.edit 過濾；服務層已經用 `is_qualified_successor`。矩陣頁標籤缺少 K1–K4，目錄 API 有 |

## 測試

- `backend/tests`：CI `python -m unittest discover -s tests -v`，timeout 15 分。
- `backend/tests_pg`：CI memory-schema／concurrency 路徑會 `discover -s tests_pg`。SQLite 的 `create_all` 與 PostgreSQL DDL 的差異被測試點名（外鍵 CASCADE、COMMENT）。
- `backend/tests_redis`：session store。
- `frontend/tests/e2e`：Playwright。讀到的 ci.yml frontend job 是 lint、型別漂移、`tsc` 與 vite build，沒有 e2e 步驟。e2e 在 `ui-regression` workflow。
- 契約：`scripts/validate_repo_contract.py`、`scripts/validate_env_contract.py` 在 repo-contract job。OpenAPI 與 WS 契約各有 dump 與前端型別兩道漂移閘。

## 靜態檢查與 CI

frontend job 跑 `npm run lint`（ESLint 10）。backend job 沒有 Python linter 步驟；它做的是 import `main`、規格漂移與 unittest。

ci.yml 的 job：gate（略過同步回寫）、repo-contract、frontend、backend、memory-schema、concurrency、docker-build。push 分支含 `main`、`ut`、`danniel/**`。另有 `deploy.yml` 部署到 staging。

## 文件

模組檔頭把交易邊界、404 與 403 的差別、以及「哪一層不擁有 DDL」寫在程式旁邊。README 描述的是產品願景，包含 MCP／Skill 治理與跨雲維運；那些 B、E、F、G、H story 在權限矩陣有列，在 router 沒有閘門。部署程序在 `DEPLOY.md`，本機前置在 `LOCAL-DEV.md`。本次掃描沒有把這兩份當規格重寫，只確認 compose 與 CI 和它們描述的是同一套服務。

## 技術債

- 權限矩陣超前於路由：B1–B3、E1–E3、F1–F3、G1–G3、H1–H3、以及 C2、C3 有 seed，應用程式的 `require_story_action` 沒有這些 id。改矩陣不會讓一個尚未存在的端點出現。
- 專案分享的 UI 入口先於資料模型。空頁會讓有 K2 view 的人以為分享已經存在。
- 可見性與 `Platform_Admin` 的 K2.edit 疊在一起：管理員能建、能改自己是 `project_admin` 的專案，不能因為全域角色看到別人的專案。
- 大型檔集中在圖產生、大腦閘道與使用者 router。大腦閘道用測試鎖住時間與 I/O 的寫法，但檔案本身仍是單一 2010 行模組。
- 多數 Python 依賴未釘版本。檔頭說明 fastapi 與 pydantic 釘死是為了 OpenAPI 位元穩定；其餘套件每次 CI `pip install` 會重新解析。
- `diagram_change_records` 註解寫明不是完整歷史：只有 `brain_orchestration`、圖刪除會 CASCADE、90 天清除不在這個 repo。
