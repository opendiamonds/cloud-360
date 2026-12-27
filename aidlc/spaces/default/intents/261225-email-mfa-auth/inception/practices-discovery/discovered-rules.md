# 發現規則（Discovered Rules）

> practices-discovery 產物｜intent `261225-email-mfa-auth`｜HEAD `7a9da75`｜整合 2026-12-25T17:38:32Z
>
> 訪談 Q1–Q8 皆為 A。本檔只收錄已核可 hard constraint，以及本輪人工定案且構成硬約束的 Q5／Q6／Q8。
> Q3＝A：認證端點只適用既有 B（status＋`response_model` 欄位），**不**另增 C1 式多向認證 ALWAYS。
> Q1／Q2／Q4／Q7 記入 `team-practices.md`，不另造與答案相反的 Mandated。

---

## Mandated

- **ALWAYS** 在 commit 前執行 `python3 scripts/validate_repo_contract.py`。違反 repo contract = CI 紅燈。
- **ALWAYS** 在 commit 前執行 `python3 scripts/validate_env_contract.py`；三個環境設定分離且各自完整；部署 `.env` 唯一產生點為 `deploy/render-env.sh`。
- **ALWAYS** 在變更資料庫結構或部署必知的 schema／seed 行為時同步更新 `schema_rbac.sql` 與 `DEPLOY.md`（blocking）。
- **ALWAYS** 在異動 `backend/database.py` 的 schema 補丁、`deploy/nginx.conf`、任一 `.env.example` 或 `render-env.sh` 時同步更新 `LOCAL-DEV.md`。
- **ALWAYS** 在任何 high-risk action（production write、IaC apply、IAM 變更）前先給 plan + impact + rollback，並通過 human approval gate。
- **ALWAYS** 對每一項變更檢查 ADR-0006 security baseline 四面向（IAM、encryption、network exposure、audit logging），並在該 stage 產出明列影響與處置。
- **ALWAYS** 讓 ADR-0006 點名的核心模組測試包含 property-based testing：IaC generator、cost calculator、agent routing。模組已存在則 blocking；不得只有 example-based。本輪 Q4＝A：不把信箱正規化或 OTP／TOTP 驗證加入此清單。
- **ALWAYS** 授權矩陣變更需 allow／deny 雙向測試（`team.md` Testing Posture A）。
- **ALWAYS** 新增或修改 HTTP 端點需 `TestClient` 測試，斷言 status code 與 `response_model` 欄位集合（`team.md` Testing Posture B）。本輪 Q3＝A：本 intent 的登入／註冊／雙因子端點適用本條，不另加多向認證義務。
- **ALWAYS** 前端資料形狀變更需 Playwright e2e 斷言（`team.md` Testing Posture C）。
- **ALWAYS**（本輪 Q6＝A）本 intent 的登入 e2e 斷言登入頁出現信箱欄，且送出後進入已登入狀態；若第二因子存在，在同一案走完。
- **ALWAYS**（本輪 Q5＝A）CI 與單元測試對寄信埠一律 stub／mock；真實寄信只走手動測案＋TCMS。
- **ALWAYS** 第一個 C1 HTTP 端點落地時，即使 `role_permissions` seed 未改，也須有 allow／deny 雙向 TestClient（有 C1 權限 → 2xx，無 C1 權限 → 403）。此條鎖定 C1，不套成認證端點的額外 ALWAYS。
- **ALWAYS** cost 功能域採已核可三層形狀；純函式層（ADR-0017 後錨至估價表解析器）禁止 `httpx`、DB session、`HTTPException`。
- **ALWAYS** 新模組／新業務邏輯走三層形狀，純運算下沉到不讀 DB 的函式；不得在 `user_router.py`／`collab_router.py` 之外新建「router 直寫商業邏輯」的模組。
- **ALWAYS** 新模組 logger 使用 `"cloud360.<module>"` 形式。
- **ALWAYS**（本輪 Q8＝A）即使本 classic 計畫把 `3.8 tcms-test-cases` 列為 Skip，本 intent 的 construction 仍須執行 `tcms-test-cases` 並完成四項產出與驗證（覆蓋盤點、手動測案、自動化腳本含突變驗證、`/tcms-verify`）。`project.md` Mandated 優先於 scope Skip。自動化與手動案例遵守 [`TESTING.md`](../../../../../../TESTING.md)。
- **ALWAYS** 文件語言為繁體中文（ADR-0009）；程式碼、指令、識別字維持原文。
- **ALWAYS** 使用者明確要求時才把決議追加到 `<record>/decisions-log.md`（append-only）。
- **ALWAYS** 每個 stage 完成後產出 stage-completion summary 並等使用者確認再進下一階段；提問使用 A/B/C/D/E 與 `[Answer]:`。
- **ALWAYS** 新增憑證型 secret 後實地查證它落在 Actions secrets 而非 variables。
- **ALWAYS** 把可能重疊的既有 ADR 納入 intent 唯讀查證範圍。
- **ALWAYS** 在 Cursor harness 每次用檔案工具寫出 record artifact 後，立即對該絕對路徑執行 write-audit hook。
- **ALWAYS** 新建分支前確認名稱符合 `<uploader>/<type>/<slug>`；commit message 與 PR 標題使用中文 type（ADR-0010）。

## Forbidden

- **NEVER** 讓版控中存在 path parts 含 `prod`、`production`、`secrets` 的檔案（`git ls-files` 全域掃描、path-part 精確比對）。
- **NEVER** commit 私鑰或 AWS／Azure／GCP credential 字串；不要把 `FORBIDDEN_CONTENT_PATTERNS` 的樣式照字面複製進 contract 檔。
- **NEVER** 在未取得 human approval 的情況下執行 production write、IaC apply 或 IAM 變更。
- **NEVER** 直接編輯 `.claude/` 下的 upstream 框架檔來表達專案規則。
- **NEVER** 把敏感資料寫進任何 log 或決議紀錄；token、API key、production credential 遮罩為 `[REDACTED]`。真實寄信內容若含驗證碼或重設連結，同樣不得寫進 log。
- **NEVER** 產生雙語分段（`## English Version` 等）。
- **NEVER** 在使用者未明確要求時自動寫 `<record>/decisions-log.md`；不得重建已移除的 `.ailog/`。
- **NEVER** 手動編輯 `<record>/audit/` 的 per-clone shard。
- **NEVER** 以 repo 內新增的實作程式承載無人值守的流程自動化與外部系統同步；人在迴圈內的 stage／slash 工具不在此限。
- **NEVER** 把雲端供應商 production、environment-specific secrets、direct production IaC、destructive cloud operations、native iOS／Android app 納入本 repo 範圍（除非新 ADR）。
- **NEVER** 呼叫帳單與用量類需憑證 API（Cost Explorer、Cost and Usage Report、Cost Management、Billing Export）作為價目或估價來源；目錄價類解禁範圍以 ADR-0018 已核可文字為準。
- **NEVER** 在既有 n8n／PNG 呼叫點用 httpx 直接打雲端 Pricing API；計價呼叫走獨立 `pricing_client`。
- **NEVER** 把 WA `COST-*` 啟發式 findings 當成已實作的 TCO／成本計算能力。
- **NEVER** 引入前端 unit／component 測試框架來取代已核可的 Playwright e2e 底線（`team.md` Q4-D 不採用）。
- **NEVER** 弱化 `org.md` 的 80% line coverage 宣稱；現況是無法量測，不是已把 80% 改成非目標。
- **NEVER**（本輪 Q5＝A）讓 CI 或單元測試對真實郵件供應商發信。
- **NEVER**（本輪 Q8＝A）因 classic 計畫把 `tcms-test-cases` 列 Skip，就省略該 stage 的四項產出與驗證。
- **NEVER**（本輪 Q3＝A）把 C1 的 allow／deny 多向義務自行套成認證端點的額外硬約束；認證端點以既有 B 規則為準。
- **NEVER**（本輪 Q4＝A）在未另經訪談擴大 ADR-0006 清單前，把信箱正規化或第二因子驗證寫成 PBT hard constraint。
