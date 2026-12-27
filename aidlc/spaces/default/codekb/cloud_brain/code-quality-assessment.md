# 程式品質評估

評分依 code-analysis-guide 的三點量表（good／fair／poor）。本輪 Standard 深度，大檔未逐行評。

## 分項

| 項目 | 評分 | 依據 |
|---|---|---|
| 命名清晰 | good | 模組與端點名稱對得上 story／契約 |
| 函式大小 | fair | 多支 router／page 遠超 30 行；user_router 把刪帳號預檢寫在同一檔 |
| 錯誤處理 | good | 登入失敗不區分帳號是否存在；刪帳號 409 有預檢與保底；部分 `_ensure_*` 吞例外只記 warning |
| 測試存在 | good | backend/tests 154 支；auth 有 hypothesis；e2e 覆蓋登入頁換帳；PG／Redis 另目錄 |
| 重複 | fair | schema_rbac 與啟動補丁、H) 遷移兩處 DDL |
| 死碼 | fair | STORY_FEATURE_LABELS 含尚未做畫面的 B–H；aidlc-docs 殘檔 |

## 測試

- 單元：`python -m unittest discover -s tests`（CI backend job）
- 屬性測試：hypothesis（auth 密碼雜湊、activity 等）
- 真實 PostgreSQL：CI memory-schema、concurrency、`tests_pg/`
- Redis：`tests_redis/`
- e2e：Playwright 15 支 spec；主 CI 不跑，另有 ui-regression workflow
- 前端無獨立 unit 測試框架
- 未見 coverage 門檻

登入相關自動化：`test_auth.py`、`test_me_endpoint.py`、e2e 以 mock `/api/auth/login` 與 `/me`。沒有 MFA 或信箱驗證測試，因為功能不存在。

LLM、n8n icons、本機 `.env` 殘值是已知自動化盲區（TESTING.md）。

## Lint 與 CI

- 前端：eslint＋tsc＋vite build＋契約型別漂移
- 後端：import smoke、openapi／ws／mcp dump --check、unittest
- repo-contract＋env-contract＋成本／embedding 邊界腳本
- Docker build 不 push
- 註解明寫 ut 無 required checks，紅燈不一定擋合併

## 文件

README、LOCAL-DEV、DEPLOY、TESTING、schema 註解完整。程式內契約註解密度高。DEPLOY.md 體積大。

## 技術債（與本 intent 相關者優先）

1. 身分模型只有 username＋password，與「信箱註冊＋MFA」目標之間是整段缺口，不是缺一個欄位。
2. `schema_rbac.sql` users DDL 落後 ORM（authorization_status 靠啟動補丁）。新 MFA／email 欄若只改一邊，空庫與既有庫會分叉。
3. 登入成功即發 8 小時 JWT，無撤銷清單；改 MFA 時要決定半登入狀態如何表達。
4. JWT `sub` 綁 username；若信箱可改，token 會失效或對不上。
5. LoginPage 在開發模式露出 persona 明文密碼。
6. collab WS query token 可能進 access log。
7. 大檔：brain_gateway 2602、diagram_builder 2474、AssessmentPage 1934、user_router 1459。
8. `_ensure_j5_schema` 失敗只 warning，缺欄時後續查詢才爆。
9. 系統保留帳號、bootstrap admin、demo persona 都走同一 username 登入，信箱化時要排除或改 seed。

## 安全基線觀察（ADR-0006 相關、僅陳述現況）

- 密碼 bcrypt；非 local 強制 JWT_SECRET。
- pending 帳號可持有 JWT，但 `can()` 全 false，ProtectedRoute 趕到等待頁。
- 停用帳號 403。
- 權限稽核走應用 logger，不是不可竄改儲存。
- 無 MFA、無登入鎖定、無密碼重設流程（程式內未見 forgot-password 端點）。
