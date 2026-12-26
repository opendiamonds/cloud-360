# ADR 0026：以 Supabase Auth 承擔身分與 TOTP，Cloud-360 仍簽發自有 JWT

- Status: Accepted
- Date: 2026-12-26
- 編號依據：全 repo 各 intent 的 `inception/decisions/` 最大號為 `0025`（`261122-brain-routing-followup/inception/decisions/0025-decisions-routing-carries-conversation-history.md`）。
- 需求來源：本 intent `inception/requirements-analysis/requirements.md` 的 FR1–FR10、NFR7、OQ1、OQ2。領域設計站的局部編號 ADR-001～ADR-009（`inception/domain-design/decisions.md`）是本檔的設計草稿，**不是**全域 ADR；架構決策以本檔為準。
- 相關：ADR-0006（security baseline 四面向）、ADR-0007（staging 部署）、ADR-0009（文件語言）。

## Context

現行登入是 `username` 加密碼，成功即由 Cloud-360 簽發 JWT，沒有信箱驗證、沒有第二因子、也沒有外部身分服務。本 intent 要把登入改成：

1. 以信箱註冊並寄驗證信；
2. 可走 Google 登入；
3. 一般帳號每次登入都要完成驗證器 App 的 TOTP；
4. 忘記密碼時寄重設信；
5. 綁定時產生一次性恢復碼。

若密碼、Google 與 TOTP 全部由本系統自管，等於在 Cloud-360 內新建一套身分供應商。訪談定案改走 **Supabase Auth（含 Google OAuth 與 SMTP 寄信）**，本系統仍擁有 `users`、RBAC 與完整登入後的工作階段。

這項變更同時引入：

- 新的外部服務依賴（Supabase Auth、Google OAuth、SMTP）；
- 部署必要 secrets（`SUPABASE_URL`、`SUPABASE_SERVICE_ROLE_KEY`，可選 `SUPABASE_ANON_KEY`）；
- 切換後舊的、只通過密碼就發出的 JWT 必須失效。

領域設計站把決策寫在 `inception/domain-design/decisions.md`，沒有開 `<record>/inception/decisions/` 的全域編號 ADR。依 `project.md`「架構級決策開 ADR 於 `<record>/inception/decisions/NNNN-*.md`」，本檔補上。

## Decision

| 代號 | 決定 |
|---|---|
| D-1 | 密碼核對、Google OAuth、驗證信／重設信、TOTP 種子與 TOTP 核對，由 **Supabase Auth** 承擔。Cloud-360 仍擁有 `users`、核准流、RBAC 與業務工作階段。一個本系統使用者對一個 Supabase 使用者；`users.id` 仍是業務外鍵。 |
| D-2 | **瀏覽器不直連 Supabase**，也不持有可管理使用者的 Supabase 金鑰。註冊、登入、Google 開始與回呼、驗證信、重設、TOTP 綁定與挑戰，一律經 Cloud-360 後端轉送。Google 開始是 `GET /api/auth/google/start`，由後端 302 到 Google 或託管授權頁。 |
| D-3 | 第二因子完成後，**仍由 Cloud-360 簽發現行格式的 JWT**。`sub` 維持 `username`。業務 HTTP、大腦與協作連線繼續只認這顆 JWT，不改認 Supabase access token。只有 `next=session` 才發這顆 JWT；挑戰識別不得當業務 Bearer。 |
| D-4 | **恢復碼由 Cloud-360 自管**：產生、雜湊保存、登入時核對、用過即失效。這是對「TOTP 由 Supabase 承擔」的明示例外——TOTP 核對仍走 Supabase，恢復碼走本系統。託管專案的恢復碼不可當作本系統的恢復路徑。 |
| D-5 | 本機／`test`／`ci` 且 `SUPABASE_URL` 留空時，身分與寄信走行程內 stub，不連外。staging 部署必須有 `SUPABASE_URL` 與 `SUPABASE_SERVICE_ROLE_KEY`；缺鍵時 `deploy/render-env.sh` 中止。金鑰只進 GitHub Actions Secrets，不進版控、不進 Variables。 |
| D-6 | 切換門檻寫在 PostgreSQL `auth_settings.min_acceptable_iat`。缺 `iat`、或 `iat` 早於門檻的 JWT，業務 HTTP 與連線一律拒絕。合併進 `ut` 並部署後，切換前發出的完整登入狀態失效，使用者須重新登入並完成第二因子。 |
| D-7 | 驗證信與重設信的連結原點是 `AUTH_CALLBACK_ORIGIN`。本機預設 `http://localhost:5173`；staging 由 `deploy/render-env.sh` 寫成 `https://cloud360.danniel.cc`。回呼 URL 必須列入 Google／Supabase 允許清單。 |
| D-8 | CI 與單元測試不得對真實郵件供應商、真實 Google 或真實 TOTP 時窗發請求；這些路徑走 stub。真實寄信、真實 Google 登入、真實驗證器 TOTP 與 NFR9.1 的時窗前後各 1 步，屬 `tcms-test-cases` 的「只能手動」桶。 |

領域設計草稿與本檔的對應：草稿 ADR-001／005／006／007／008／009 的模組邊界、users 欄位、挑戰狀態、過渡期密碼、username 顯示仍有效；ADR-009 的豁免範圍已改為 bootstrap `admin` 任何環境單因子，細節見該檔。本檔鎖定的是會跨 intent 生效的外部依賴與認證邊界（D-1～D-8）。

## Consequences

- Cloud-360 不再保存新註冊與已綁定帳號的可登入密碼；既有未綁定帳號在完成綁定前仍用現行密碼雜湊。
- 後端成為唯一外連點，便於稽核與隱藏金鑰；代價是後端必須轉送 Google 導向、回呼與寄信。
- 既有業務與大腦不必改認另一種通行證。切換當下所有舊 JWT 失效，這是已接受的營運影響。
- 遺失驗證器且恢復碼用盡時，本輪仍沒有自助或管理員重設第二因子的路（FR7.3）。
- staging 與本機可共用同一個 Supabase Free 專案；配額與方案變更不在本 ADR 擴大。付費方案須另經使用者同意。
- `schema_rbac.sql`、`DEPLOY.md`、`LOCAL-DEV.md`、三個環境範本與 `render-env.sh` 必須同步記載新欄位與新 secrets。

## Security（ADR-0006 四面向）

| 面向 | 判定 | 理由與處置 |
|---|---|---|
| IAM／授權 | **適用** | 登入改為信箱或 Google 加 TOTP。完整工作階段仍受 `pending`、停用、RBAC 約束。未完成第二因子不得呼叫業務 HTTP 或升級大腦／collab WS。本輪不做管理員重設他人 MFA。service 金鑰只存在後端與 Actions Secrets。 |
| Encryption | **適用** | 密碼、TOTP 種子由 Supabase 保管；Cloud-360 的恢復碼只存雜湊。JWT 仍由本系統密鑰簽發。staging 傳輸走 HTTPS。金鑰、TOTP、恢復碼、重設憑證不得明文入庫或入日誌。 |
| Network exposure | **適用（新增）** | 新增後端對 Supabase Auth 與 Google OAuth 的外連。瀏覽器不直連這些服務。回呼與信件連結原點必須是允許清單內的 `AUTH_CALLBACK_ORIGIN`：本機 `http://localhost:5173`、staging `https://cloud360.danniel.cc`。不把 Supabase service 金鑰暴露給瀏覽器。 |
| Audit logging | **適用** | 註冊、驗證信、登入成功／失敗、MFA 成功／失敗、密碼重設、恢復碼使用、既有帳號綁定信箱，須留可區分事件。日誌不含密碼、TOTP、恢復碼、重設密鑰；信箱須遮罩。 |

**PBT**：本 intent **不**把信箱正規化或 TOTP 驗證加入 ADR-0006 的 hard-constraint 清單（IaC generator、cost calculator、agent routing）。這兩項沿用一般 `unittest`。未另開訪談擴大清單前，不得自行升格。

## Alternatives Rejected

| 方案 | 否決理由 |
|---|---|
| 密碼、Google、TOTP、寄信全部由 Cloud-360 自管 | 等於在本系統新建身分供應商，超出本輪核准範圍，也把 TOTP 種子與寄信信譽留在本 repo。 |
| 業務與大腦改認 Supabase access token | 既有 HTTP／WS 握手都認 Cloud-360 JWT；改認會讓「未完成第二因子」與現行閘門脫鉤。 |
| 瀏覽器直連 Supabase 做登入與第二因子 | service／可管理金鑰的邊界變模糊，失敗事件後端看不見，違反「瀏覽器不持有管理金鑰」。 |
| 恢復碼整套交給 Supabase | 託管專案的恢復碼可能不可用；需求分析審查已指出此點，核准時接受為風險。 |
| 把本 intent 的訪談定案寫進 `memory/project.md` 與 `team.md` 當全專案 ALWAYS／NEVER | memory 是跨 intent 常設規則。本輪 Q3／Q5／Q6／Q8 只對本次有效，應留在 record 與本 ADR。 |
