# 基礎設施規格

單元 `email-mfa-auth`。本檔說明需要什麼基礎設施與為什麼，不是 IaC 實作。

## 來源

本規格承接 `performance-design`、`security-design`、`scalability-design`、`reliability-design`、`observability-design`、`logical-components`、`components`、`functional-spec`、`contract-summary`。

作答：Q1–Q6 皆為 A。沿用單一自有主機 Docker Compose；不新增容器；挑戰與次數窗留在既有 PostgreSQL；外部身分與流程郵件由後端轉送；不在本站開通付費方案。

NFR 設計複核留下的「最早可接受簽發時間」持久化缺口，本站把它落到既有 PostgreSQL 的單一設定列，行程重啟後仍讀同一列。這不改已寫的 NFR 設計文件。

## 部署

| Facet | Choice | Rationale |
|---|---|---|
| 計算模型 | 容器（Docker Compose），單一自有主機 `192.168.10.10` | 沿用 ADR-0007。本單元不引入新的計算模型（Q1＝A） |
| 網路拓撲 | 對外只經 Cloudflare Tunnel 到 frontend nginx；backend、db、redis、ollama、mcp-bridge 不 publish | 瀏覽器只打本系統 HTTP 與連線。外連只從 IdentityAndSession 出站到託管身分與 Google。不新增對外面 |
| 儲存策略 | 使用者、挑戰、恢復碼、次數窗、稽核、最早可接受簽發時間都寫既有 PostgreSQL volume | `logical-components` 明文挑戰不放 Redis。切換門檻必須跨重啟仍在 |
| 環境 | 本機 dev、CI 測試、staging 三個；無雲端供應商正式環境 | 三環境設定不得互相混用。CI 寄信 stub；staging 才真實寄信 |
| IaC 作法 | Docker Compose 加 `render-env.sh`，無 CDK／Terraform／CloudFormation | 本專案 production 不在範圍。變更走既有 compose 與環境契約 |
| 資源大小 | 不改既有容器上限 | 同時登入不超過 20、使用者列不超過 2000（NFR8.6）。不加讀取複本、不加 CDN |

## 基礎設施服務

| Service | Role | Configuration | Notes |
|---|---|---|---|
| PostgreSQL（`pgvector/pgvector:pg18`） | database | 沿用既有 volume 與連線。新增使用者信箱與外部身分欄、挑戰表、恢復碼表、次數窗表、最早可接受簽發時間設定列。正規化信箱唯一約束 | 結構變更必須同步 `schema_rbac.sql` 與 `DEPLOY.md`（NFR10.1）。CI 的 `memory-schema` 與 `concurrency` 會碰到真實 PostgreSQL |
| Redis 8 | cache（大腦工作階段） | 本單元不讀寫登入挑戰 | `tests_redis` 維持不在 CI（NFR5.1） |
| 既有 backend 行程 | 應用 | 讀新環境變數。非 local 缺必要鍵時啟動失敗並指出鍵名（NFR7.2）。外部呼叫 5 秒逾時、不自動重試（NFR8.14） | 不另開獨立登入服務 |
| 託管身分與流程郵件 | third-party-api | 後端轉送註冊、驗證、Google、密碼、TOTP、寄信。TOTP 時窗在該服務設為前後各 1 步（NFR9.1） | 瀏覽器不持有管理金鑰（NFR7.4）。本站不開通付費方案 |
| Google OAuth | third-party-api | 作為託管身分的 Google 來源。回呼列入允許清單，staging 走 HTTPS（NFR7.5） | 取消則明示未完成 |
| frontend nginx | load-balancer／入口 | 次數上限的來源取反向代理後的可信客戶端位址（NFR8.5） | 不新增獨立負載平衡器 |

## 共用基礎設施

本 intent 只有一個單元，但登入與既有產品共用同一套部署資源。

| Shared Resource | Owner Unit | Consumer Units | Access Boundary |
|---|---|---|---|
| PostgreSQL | 既有應用 | `email-mfa-auth` 與既有業務 | 登入挑戰、恢復碼與切換門檻只由 IdentityAndSession 寫。其他元件不拿挑戰當業務憑證 |
| JWT 簽發金鑰 | 既有應用 | 完整登入後的業務與連線 | 未完成第二因子不發完整 JWT。切換後早於門檻的舊憑證一律拒絕 |
| 反向代理與公開網址 | 既有 staging | 登入卡與回呼 | 回呼允許清單與 HTTPS。本機來源不得寫進部署範本 |
| Redis | 大腦工作階段 | 大腦 | 登入挑戰不得寫入 |

## 環境變數增量

新鍵必須同時出現在 `backend/.env.example`、`deploy/.env.example`、`deploy/render-env.sh`、`deploy/docker-compose.deploy.yml`（無 fallback 的鍵），以及 `deploy/docker-compose.test.yml` 的內嵌預設。本機值不得滲進部署範本（NFR11.1）。

| 用途 | 本機 | CI 測試 | staging |
|---|---|---|---|
| 託管身分網址與後端轉送金鑰 | `backend/.env` | compose 內嵌測試值 | `render-env.sh` 從部署秘密寫入 |
| Google 與回呼允許清單 | 本機來源 | 測試來源 | `PUBLIC_URL` 與 HTTPS 回呼 |
| 寄信 | 可走供應商開發收件 | stub，不得對真實供應商發信（NFR2.1） | 真實寄信，失敗可再試（NFR2.2、NFR8.12） |
| 單因子豁免 | 僅 local 且不安全預設開關允許 | 測試依案例開關 | 不得豁免 |

本站不寫出真實金鑰。若免費額度不夠寄信或提高配額，先問過再決定。

## 切換門檻的保存

部署新門檻當下，把最早可接受簽發時間寫進 PostgreSQL 單一設定列。之後每次驗證完整 JWT 都讀這一列。行程重啟不得讓切換前發出的完整憑證重新通過。缺列或讀不到時拒絕完整登入，不退回「全部接受」。
