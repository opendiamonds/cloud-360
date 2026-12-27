# CI/CD 管線

單元 `email-mfa-auth`。本檔是本站複核所針對的交付管線說明。

## 來源

承接 `performance-design`、`security-design`、`scalability-design`、`reliability-design`、`observability-design`、`logical-components`、`components`、`functional-spec`、`contract-summary`。

作答：Q4＝A、Q5＝A。沿用現行 `ci.yml` 與 `deploy.yml`。CI 與單元測試 stub 寄信。秘密只走既有範本與 `render-env.sh`。

## 既有 CI

| 階段 | 既有 job | 本單元義務 |
|---|---|---|
| 儲存庫契約 | `repo-contract` | 新環境變數必須通過 `validate_env_contract.py`。record 文件維持繁體中文。不得出現禁止路徑或憑證字串 |
| 前端 | `frontend` | 登入卡變更需通過 lint、型別與建置。`openapi.json` 與路由若改到，drift 檢查會紅 |
| 後端 | `backend` | 新／改 HTTP 端點用 TestClient 斷言 status 與欄位集合（NFR1.1）。寄信埠 stub（NFR2.1）。驗證指令沿用已核可的 unittest discover |
| 結構 | `memory-schema` | 新表、欄、唯一約束必須能在真實 PostgreSQL 建起來，並與 `schema_rbac.sql` 同步（NFR10.1） |
| 並行 | `concurrency` | 同一正規化信箱同時註冊只留一筆（NFR8.7）。同一帳號新挑戰作廢舊挑戰（NFR8.8）。同一枚恢復碼只成功一次（NFR8.9） |
| 映像 | `docker-build` | 後端映像必須仍能建起。不把金鑰打進映像 |

本單元不新增 CI job。`tests_redis` 維持不在 CI。主 CI 不跑 Playwright；登入 e2e 最少斷言信箱欄與完成第二因子後已登入，走既有 UI 回歸層（NFR3.1）。

## 建置與測試順序

1. 契約與環境契約先過，避免缺鍵仍部署。
2. 前端與後端各自建置與測試。
3. 真實 PostgreSQL 檢查新結構與並行約束。
4. 映像建置確認後端仍可容器化。
5. 合併進 `ut` 後走既有 `deploy.yml` 部署到 staging。
6. 既有健康檢查失敗則走既有 rollback。
7. 真實寄信只在 staging 與本機手動驗證，並寫入測試案例管理；CI 不得對真實供應商發信。

## 部署策略

沿用既有 recreate／重建堆疊，不做 canary 或 blue-green。登入契約這次改變 `login`／`register` 成功形狀，前後端同一輪合入，避免畫面先上、門檻未擋。

切換當下寫入最早可接受簽發時間。部署完成後，切換前發出的完整 JWT 不得再打業務、大腦或協作連線。

## 回滾

沿用 `deploy.yml` 的既有 rollback job 與 `render-env.sh`。回滾程式碼不會自動清掉已寫入的最早可接受簽發時間；回滾後仍拒絕舊完整憑證，使用者需重新完成第二因子。這比讓切換前憑證復活更安全。結構回滾依 `DEPLOY.md` 與可重跑的 `schema_rbac.sql`；不得把秘密寫進回滾腳本。

## 環境晉升

本機 → CI 測試 → staging。沒有雲端供應商正式環境可晉升。三環境設定分離：CI 內嵌 stub；部署值只由 `render-env.sh` 產生。

## CI/CD 秘密

外部網址與金鑰只從 GitHub 部署秘密與執行環境讀取（NFR7.1）。`render-env.sh` 是部署設定唯一產生點。範本不得寫本機來源。前端不得持有管理金鑰（NFR7.4）。日誌與 CI 輸出不得印出秘密或完整驗證連結。

## 付費方案

本站不開通付費方案。若 staging 真實寄信或 Google／託管身分需要付費才能運作，先問過再決定，不得在管線裡默默升級。
