# 手動測試案例 — 信箱註冊、Google 登入與 MFA

> Intent：`261225-email-mfa-auth`
> 由 `tcms-test-cases` 產出。本檔是手動案例的授權來源；同步進 TCMS 後以 TCMS 為主檔。
> 格式契約見 repo 根目錄 `TESTING.md`。

---

## 覆蓋盤點

本 intent 引入或改變的外部可觀察行為，依 `inception/user-stories/stories.md` 的驗收條件盤點，共 **48** 項 AC。另把 build-and-test 標為 Unverified 的兩項真實環境行為一併入桶。分桶：

| 桶 | 數量 |
|---|---|
| 已自動化 | 45 |
| 待自動化 —— 本 stage 新寫腳本 | 0 |
| 待自動化 —— open item | 0 |
| 只能手動 | **7** |
| 無法分類 | **0** |

48 項 AC 裡，45 項已自動化、3 項只能手動（AC1.1.5、AC2.2.1、AC5.1.5）。其餘 4 項手動案例分別守 NFR9.1、真實驗證器路徑、以及兩則真實環境回歸；它們與 stub 層自動化守的不是同一件事。

不列入盤點：Won't Have（簡訊 OTP、管理員重設他人 MFA 等）不是本 intent 交付的外部行為。NFR6.1 的 TCMS 產出是本 stage 自身，不是產品行為。

### 已自動化（45 項）

下列行為已有腳本斷言，**不另寫手動案例**。落點與突變見 `automation-test-plan.md`。

| AC | 行為 | 自動化落點 |
|---|---|---|
| AC1.1.1 | 註冊畫面同時出現 username、信箱、密碼與申請角色欄 | 後端 `POST /api/auth/register` 契約；登入頁欄位由實作與 e2e 登入頁覆蓋 |
| AC1.1.2 | 未驗證信箱前不能取得完整登入 | `test_register_returns_verify_email_without_access_token`、`test_verify_email_creates_pending_user_and_enroll_challenge` |
| AC1.1.3 | 同一正規化信箱不得註冊第二次 | `test_register_duplicate_normalized_email_conflict` |
| AC1.1.4 | 驗證後為 pending，業務權限不成立 | `test_verify_email_creates_pending_user_and_enroll_challenge` |
| AC1.2.1 | 登入頁同時有 Google 與信箱＋密碼 | `login-email-mfa.spec.ts` 斷言信箱欄；Google 按鈕由畫面實作與 `GET /api/auth/google/start` 測試覆蓋 |
| AC1.2.2 | Google 新帳號須補 username、不要求本系統密碼 | `test_google_new_account_needs_username` |
| AC1.2.3 | Google 信箱視為已驗證，不寄本系統驗證信 | 同上，Google 路徑不走 register 驗證信 |
| AC1.2.4 | Google 新帳號為 pending | `test_google_new_account_needs_username` |
| AC2.1.1 | 登入頁有信箱欄與密碼欄 | `login-email-mfa.spec.ts` |
| AC2.1.2 | 密碼正確後進入第二因子，尚不得呼叫業務 API | `test_bound_user_login_returns_challenge_without_token`、`test_challenge_id_is_not_business_bearer` |
| AC2.1.3 | 登入失敗不區分帳號不存在與密碼錯誤 | `test_login_wrong_password_is_generic` |
| AC2.1.4 | 自動化可斷言登入頁出現信箱欄 | `login-email-mfa.spec.ts` |
| AC2.2.2 | 取消 Google 登入時明示未完成 | `test_google_cancel_returns_incomplete` |
| AC2.2.3 | 只完成 Google 第一因子不得進業務畫面 | `test_challenge_id_is_not_business_bearer` |
| AC2.3.1 | 停用帳號即使因子正確仍不得進入 | `test_disabled_account_cannot_login` |
| AC2.3.2 | 只通過第一因子時業務 HTTP 被拒 | `test_challenge_id_is_not_business_bearer`、`test_shared_token_gate_rejects_challenge_and_old_iat` |
| AC2.3.3 | 外部身分對不到唯一使用者則拒絕 | `test_email_mfa_session_gate.py` 對應失敗路徑 |
| AC2.4.1 | 未綁定舊帳號仍看得到 username 欄 | 登入頁 `login-username-input`；`test_legacy_username_login_returns_bind_legacy` |
| AC2.4.2 | 舊帳號 username 登入後進入強制綁定 | `test_legacy_username_login_returns_bind_legacy` |
| AC2.4.3 | 已綁定帳號不再接受 username 登入 | `test_bound_account_rejects_username_login` |
| AC3.1.1 | 未綁定者須完成一次成功 TOTP 才算啟用 | `test_enroll_confirm_returns_ten_recovery_codes` |
| AC3.1.2 | 綁定未完成不得視為已通過第二因子 | 同上 |
| AC3.1.3 | 綁定完成後只展示一次恢復碼 | `test_enroll_confirm_returns_ten_recovery_codes`、`POST /api/auth/mfa/recovery/ack` |
| AC3.1.4 | Google 新帳號同樣須綁定 | `test_google_new_account_needs_username` 之後的 enroll 挑戰 |
| AC3.2.1 | 已啟用第二因子者須完成 TOTP 或恢復碼才發完整登入 | `test_totp_success_issues_session`、`test_unused_recovery_code_issues_session` |
| AC3.2.2 | 錯誤 TOTP 留在同一挑戰可重試 | `test_wrong_totp_stays_on_challenge` |
| AC3.2.3 | 恢復碼成功後立即失效 | `test_recovery_code_cannot_be_reused_after_success` |
| AC3.2.4 | 自動化走完登入後進入已登入狀態 | `login-email-mfa.spec.ts` |
| AC3.2.5 | 挑戰逾時須重新登入 | `test_expired_challenge_requires_relogin` |
| AC3.3.1 | bootstrap admin 任何環境可單因子；本機 demo 可單因子 | `test_bootstrap_admin_exempt_in_test_env`、`test_staging_admin_keeps_username_single_factor` |
| AC3.3.2 | staging 上非 admin 不得豁免 | `test_staging_ordinary_legacy_user_still_binds_mailbox` |
| AC3.3.3 | 一般帳號任何環境都不得豁免 | `test_ordinary_account_never_exempt` |
| AC4.1.1 | 舊帳號須綁定信箱、驗證並完成第二因子 | `test_legacy_bind_sends_verify_and_returns_next`、`test_after_bind_verify_goes_to_enroll` |
| AC4.1.2 | 綁定信箱衝突則拒絕 | `test_legacy_bind_duplicate_email_conflict` |
| AC4.1.3 | 綁定後不再接受 username | `test_bound_account_rejects_username_login` |
| AC5.1.1 | 已驗證信箱可申請重設並寄信（stub 層） | `test_forgot_bound_email_sends_reset_without_revealing` |
| AC5.1.2 | 重設只換密碼，不解除第二因子 | `test_reset_changes_password_keeps_mfa` |
| AC5.1.3 | 未綁定信箱不得走信箱重設 | `test_email_mfa_reset.py` 未綁定路徑 |
| AC5.1.4 | 重設對外不揭露信箱是否已註冊 | `test_forgot_unknown_email_same_shape` |
| AC5.2.1 | 恢復碼用盡且驗證器不可用時無法完成第二因子 | `test_used_recovery_code_rejected`、`test_wrong_recovery_code_rejected` |
| AC5.2.2 | 不提供管理員重設他人第二因子 | 無對應端點；`openapi.json` 無此路徑 |
| AC6.1.1 | 側欄顯示 username 不是信箱 | `login-email-mfa.spec.ts` 斷言側欄出現 username |
| AC6.1.2 | 分享或成員畫面仍以 username 指定對象 | 既有協作／成員 e2e 仍以 username 操作；本 intent 未改那些 API 的識別字 |
| AC6.1.3 | `/api/auth/me` 仍回傳 username | `test_valid_session_token_reads_me`、`test_me_endpoint.py` |
| AC6.1.4 | 成員列顯示名仍取 `users.username` | 既有成員畫面與使用者管理測試仍讀 username |

### 只能手動（7 項）

| # | 行為 | 為何不能自動化 |
|---|---|---|
| M-1 | AC1.1.5：真實信箱收得到驗證信，連結原點等於該環境的 `AUTH_CALLBACK_ORIGIN` | 依賴 CI 無法保證的外部寄信；CI 與單元測試必須 stub（ADR-0026 D-8） |
| M-2 | AC5.1.5：真實信箱收得到重設信 | 同上 |
| M-3 | AC2.2.1 與真實 Google：按 Google 登入會離開本站進入 Google 或託管授權頁，完成後進入第二因子、不要求本系統密碼 | 依賴真實 Google／Supabase 帳號與瀏覽器導向；e2e 與 TestClient 只證明本站 302，證明不了 Google 帳戶頁 |
| M-4 | 真實驗證器 App 的 TOTP 可完成綁定與之後的登入挑戰 | 真實驗證器與真實 Supabase TOTP 核對不在 CI；stub 只接受固定碼 `123456` |
| M-5 | NFR9.1：真實 TOTP 時窗前後各 1 步仍可通過，再往外則拒絕 | stub 沒有真實 30 秒時窗可量 |
| M-6 | 回歸：點驗證連結不得誤報「連結無效或過期」 | 症狀發生在真實瀏覽器點信內連結；React StrictMode 會重送請求。自動化已補 `test_verify_email_second_request_resumes_enroll`，本案例守的是「真實信件＋真實瀏覽器」這一段 |
| M-7 | 回歸：綁定頁必須出現可掃描的 QR，驗證器標籤為 Cloud-360 而非 localhost | 真實 Supabase 會把 Site URL 寫進 otpauth；自動化已補 issuer 改寫測試，本案例守真實驗證器畫面 |

---

## TC: 真實信箱收到驗證信且連結指向該環境回呼原點

- plan: Cloud-360 信箱註冊與 MFA（手動）
- priority: P1

### 目的

保護 AC1.1.5：在已接上真實 SMTP 的環境完成信箱註冊後，註冊用的真實信箱必須收到驗證信；信內連結的原點必須等於該環境的 `AUTH_CALLBACK_ORIGIN`，不得仍指向另一個環境。

### 受測介面

- API: `POST /api/auth/register` → 200 — 註冊成功，`next` 為 `verify_email`，此時沒有完整 `access_token`
- API: `GET /api/auth/verify-email` → 200 — 點擊信內 token 後完成驗證
- UI: `/login` — 註冊表單、`verify-email-notice`
- 外部相依: Supabase Auth 自訂 SMTP（或等價真實寄信）；CI 不得打這條路徑

### 前置條件

1. 後端已用**本分支**程式啟動，且**沒有**設定 `AUTH_MAIL_STUB=1`。改過 `backend/.env` 之後必須重啟 uvicorn。
2. `backend/.env` 已填 `SUPABASE_URL`、`SUPABASE_SERVICE_ROLE_KEY`，且該 Supabase 專案已啟用自訂 SMTP。
3. 本機：`AUTH_CALLBACK_ORIGIN=http://localhost:5173`，前端開 `http://localhost:5173/login`。staging（僅在本分支已部署之後）：原點必須是 `https://cloud360.danniel.cc`。
4. 準備一個**尚未被本系統使用**的真實信箱，並能打開該信箱的收件匣與垃圾郵件匣。
5. 本機啟動方式見 `LOCAL-DEV.md`。

### 測試步驟

| # | 操作 | 預期結果 |
|---|---|---|
| 1 | 開啟 `/login`，進入註冊，填寫未使用的 username、上述真實信箱、密碼與申請角色後送出 | 畫面出現 `verify-email-notice`，文字包含「請至信箱點驗證連結」；此時**不得**進入業務頁，也**不得**出現側欄已登入的 username |
| 2 | 打開該真實信箱，必要時查看垃圾郵件匣 | 看得到一封驗證信；信件主旨或內文能辨識為本系統的驗證信 |
| 3 | 查看信內連結的網址 | 本機連結以 `http://localhost:5173` 開頭；若在已部署的 staging 執行，連結以 `https://cloud360.danniel.cc` 開頭。**不得**在 staging 信件裡出現 `http://localhost:5173` |
| 4 | 在瀏覽器開啟該連結 | 進入第二因子綁定畫面（`enroll-qr` 或 `enroll-secret` 可見），**不得**出現「連結無效或過期」 |

### 通過條件

- 真實信箱收到驗證信，且連結原點等於該環境的 `AUTH_CALLBACK_ORIGIN`
- 點擊後進入綁定，畫面沒有「連結無效或過期」

### 清理

- 若只需重跑，刪除該測試帳號後再註冊；不要把測試信箱留在正式使用名單卻不記錄。

### 追溯

- 實作：`backend/services/identity_session.py`、`backend/services/mail_port.py`、`backend/services/identity_adapter.py`、`frontend/src/pages/LoginPage.tsx`
- 自動化對應：`backend/tests/test_email_mfa_register.py::RegisterEmailMfaTest::test_register_returns_verify_email_without_access_token`（只覆蓋 stub 寄信，不覆蓋真實收件）
- PR／commit：本分支 `luojingting/feat/email-mfa-auth`
- User story：US1.1

---

## TC: 真實信箱收到重設信且重設後仍須第二因子

- plan: Cloud-360 信箱註冊與 MFA（手動）
- priority: P1

### 目的

保護 AC5.1.5 與 AC5.1.2：已綁定且已驗證的真實信箱申請重設後，該信箱必須收到重設信；用新密碼登入後仍須完成 TOTP 或恢復碼，第二因子不得被重設流程解除。

### 受測介面

- API: `POST /api/auth/password/forgot` → 200 — 申請重設，對外不揭露信箱是否存在
- API: `POST /api/auth/password/reset` → 200 — 以信內憑證設定新密碼
- API: `POST /api/auth/login` → 200 — 重設後以新密碼登入，應回到第二因子而非直接發完整 JWT
- UI: `/login` — 忘記密碼、重設密碼、第二因子挑戰
- 外部相依: 真實 SMTP 與真實信箱

### 前置條件

1. 與上一案相同的真實寄信環境；`AUTH_MAIL_STUB` 未開啟；改 `.env` 後已重啟後端。
2. 準備一個**已完成信箱驗證且已啟用 TOTP** 的帳號，並能打開該信箱、也能拿出當初綁定的驗證器。
3. 本機開 `http://localhost:5173/login`；staging 僅在本分支已部署後使用 `https://cloud360.danniel.cc/login`。

### 測試步驟

| # | 操作 | 預期結果 |
|---|---|---|
| 1 | 在 `/login` 走忘記密碼，提交該已驗證信箱 | 畫面給出已寄出或不揭露是否存在的說明；**不得**出現「此信箱未註冊」這類可枚舉句子 |
| 2 | 打開該真實信箱（含垃圾郵件匣） | 看得到重設信 |
| 3 | 查看重設連結原點 | 本機以 `http://localhost:5173` 開頭；staging 以 `https://cloud360.danniel.cc` 開頭 |
| 4 | 開啟連結並設定一組符合 6–30 長度的新密碼 | 重設完成，可回到登入 |
| 5 | 用該信箱與**新**密碼登入 | 進入第二因子挑戰（`mfa-totp-input` 可見），**不得**直接進入已登入的業務頁 |
| 6 | 輸入驗證器當下的六位數並送出 | 完成登入，側欄顯示該帳號的 `username` |

### 通過條件

- 真實信箱收到重設信，連結原點正確
- 新密碼可通過第一因子，但仍停在第二因子，直到 TOTP 通過

### 追溯

- 實作：`backend/services/identity_session.py`、`frontend/src/pages/LoginPage.tsx`
- 自動化對應：`backend/tests/test_email_mfa_reset.py::PasswordResetTest::test_reset_changes_password_keeps_mfa`
- PR／commit：本分支 `luojingting/feat/email-mfa-auth`
- User story：US5.1

---

## TC: Google 登入會離開本站進入 Google 帳戶或託管授權頁

- plan: Cloud-360 信箱註冊與 MFA（手動）
- priority: P1

### 目的

保護 AC1.2.1、AC2.2.1 與 ADR-0026 D-2：按下 Google 登入後，瀏覽器必須離開 Cloud-360，進入 Google 帳戶頁或 Supabase 託管授權頁；完成後回到本站時，已對應帳號應進入第二因子，且過程不要求輸入本系統密碼。

### 背景

先前本機若 `SUPABASE_URL` 與 `GOOGLE_CLIENT_ID` 都留空，後端走 stub，按 Google 不會出現 Google 帳戶頁。自動化測試只斷言 `GET /api/auth/google/start` 會轉址，看不到真實 Google 頁。

### 受測介面

- API: `GET /api/auth/google/start` → 200 — OpenAPI 宣告 200；實作以轉址離開本站
- API: `GET /api/auth/google/callback` → 200 — Google／託管回呼
- UI: `/login` — `login-google-button`、第二因子挑戰
- 外部相依: Google OAuth 與 Supabase Auth；瀏覽器需能完成真實 Google 登入

### 前置條件

1. 本機後端已填 `SUPABASE_URL`（或本機 Google 用戶端），並已重啟。只跑 stub 時本案前置不成立，不得記為通過。
2. Google Cloud／Supabase 的重新導向 URI 已包含該環境回呼。本機需含 `http://localhost:5173`；staging 需含 `https://cloud360.danniel.cc`。
3. 準備一個 Google 帳號：若要驗 AC2.2.1，該 Google 信箱須已對應本系統且已啟用第二因子的帳號。
4. 使用一般瀏覽器視窗，不要用會自動填入本系統密碼的方式代替 Google。

### 測試步驟

| # | 操作 | 預期結果 |
|---|---|---|
| 1 | 開啟 `/login`，確認同時看得到信箱欄與 `login-google-button` | 兩種登入方式都在 |
| 2 | 按下 Google 登入 | 瀏覽器離開本站；網址列主機名是 `accounts.google.com`，或是該 Supabase 專案的授權主機。**不得**仍停在 `/login` 並直接出現補 username 或已登入畫面 |
| 3 | 在 Google／託管頁完成登入（或選既有帳號） | 回到本站 `/login` 或回呼後的登入步驟 |
| 4 | 若該 Google 信箱已對應且已啟用第二因子 | 出現 `mfa-totp-input`，**不得**出現要求本系統密碼的密碼欄 |
| 5 | 若在 Google 頁取消並回到本站 | 畫面出現「未完成 Google 登入」，且未進入產品 |

### 通過條件

- 按下 Google 登入後網址列離開本站，主機名不是 Cloud-360 自己
- 已對應帳號完成 Google 後停在第二因子，過程沒有本系統密碼欄

### 追溯

- 實作：`backend/services/user_router.py`、`backend/services/identity_adapter.py`、`frontend/src/pages/LoginPage.tsx`
- 自動化對應：`backend/tests/test_email_mfa_challenge.py::ChallengeMfaTest::test_local_google_start_goes_to_accounts_google`
- PR／commit：本分支 `luojingting/feat/email-mfa-auth`
- User story：US2.2

---

## TC: 真實驗證器的 TOTP 可完成綁定與登入挑戰

- plan: Cloud-360 信箱註冊與 MFA（手動）
- priority: P1

### 目的

保護 AC3.1.1 與 AC3.2.1：一般帳號必須用驗證器 App 產生的當下六位數完成綁定；之後每次登入也要用同一驗證器的當下六位數才能取得完整登入。stub 固定碼 `123456` 不能代替這條路徑。

### 受測介面

- API: `POST /api/auth/login` → 200 — 第一因子通過後 `next` 為 `enroll` 或 `challenge`
- API: `POST /api/auth/mfa/enroll` → 200 — 開始綁定，回傳 secret 與 otpauth
- API: `POST /api/auth/mfa/enroll/confirm` → 200 — 以當下 TOTP 完成綁定並回傳恢復碼
- API: `POST /api/auth/mfa/challenge` → 200 — 以當下 TOTP 換完整登入
- UI: `/login` — 綁定頁、挑戰頁、恢復碼列表
- 外部相依: 真實驗證器 App（例如 Google Authenticator、Microsoft Authenticator 或 1Password）與真實 Supabase TOTP

### 前置條件

1. 真實身分服務已接上（`SUPABASE_URL` 已填並重啟）；不要用 stub 固定碼環境跑本案。
2. 準備一個已驗證信箱、尚未啟用 MFA 的一般帳號，以及一支已安裝的驗證器 App。
3. 手機或電腦時間與網路時間接近；差距過大時先校正再測。

### 測試步驟

| # | 操作 | 預期結果 |
|---|---|---|
| 1 | 以該帳號的信箱與密碼登入 | 進入綁定，畫面出現 `enroll-app-hint`，並出現 `enroll-qr` 或可複製的 `enroll-secret` |
| 2 | 用驗證器掃描 QR 或手動輸入密鑰 | 驗證器新增一筆項目，之後會跳出六位數 |
| 3 | 在 `enroll-totp-input` 輸入驗證器**當下**六位數並確認 | 綁定完成，出現 `recovery-codes-list`，列表為 10 枚恢復碼；此時**不得**已進入業務頁 |
| 4 | 勾選已保存並繼續 | 完成後續登入步驟；若帳號仍 pending，進入 `/waiting-approval` |
| 5 | 登出後再次以信箱與密碼登入 | 進入挑戰，出現 `mfa-totp-input`，**不得**直接已登入 |
| 6 | 輸入驗證器當下六位數 | 完成登入，側欄顯示 `username` |
| 7 | 再登入一次，改輸入明顯錯誤的六位數 `000000` | 畫面出現「驗證碼不正確或已過期」，仍停在挑戰，可再輸入正確碼 |

### 通過條件

- 真實驗證器的當下六位數能完成綁定與之後的登入
- 錯誤碼被拒絕且畫面留在挑戰
- 綁定完成當下看得到 10 枚恢復碼

### 追溯

- 實作：`backend/services/identity_session.py`、`backend/services/identity_adapter.py`、`frontend/src/pages/LoginPage.tsx`
- 自動化對應：`backend/tests/test_email_mfa_challenge.py::ChallengeMfaTest::test_enroll_confirm_returns_ten_recovery_codes`（stub 固定碼，不覆蓋真實驗證器）
- PR／commit：本分支 `luojingting/feat/email-mfa-auth`
- User story：US3.1

---

## TC: 真實 TOTP 時窗前後各一步仍可通過

- plan: Cloud-360 信箱註冊與 MFA（手動）
- priority: P2

### 目的

保護 NFR9.1：真實 TOTP 核對允許目前時窗前後各 1 步。用真實驗證器在視窗邊緣送出時，前後一步的碼仍應被接受；再往外的過期碼必須被拒絕。stub 固定碼量不到這個時窗。

### 受測介面

- API: `POST /api/auth/mfa/challenge` → 200 — 正確或時窗內 TOTP 通過
- API: `POST /api/auth/login` → 200 — 先取得挑戰
- UI: `/login` — `mfa-totp-input`
- 外部相依: 真實驗證器 App 與真實 Supabase TOTP 時窗（通常 30 秒一步）

### 前置條件

1. 使用上一案已綁定真實驗證器的帳號。
2. 真實 Supabase TOTP 已接上；stub 環境不得跑本案。
3. 準備能看到驗證器讀秒或系統時鐘秒數的方式。

### 測試步驟

| # | 操作 | 預期結果 |
|---|---|---|
| 1 | 登入到第二因子挑戰，等待驗證器即將跳號（讀秒接近 0） | 挑戰畫面仍在，`mfa-totp-input` 可輸入 |
| 2 | 在跳號前記下六位數 A，等跳號後立刻把 A 送出（此時 A 是前一步） | 登入完成，側欄出現 `username`。若供應商時窗實作拒絕前一步，記錄實際畫面文字，本案失敗 |
| 3 | 登出後再登入到挑戰，輸入驗證器**當下**六位數 | 登入完成 |
| 4 | 再登入到挑戰，故意等待超過兩個完整時窗後，送出兩步之前的舊碼 | 畫面出現「驗證碼不正確或已過期」，仍停在挑戰 |

### 通過條件

- 前一步的碼被接受並完成登入
- 超過時窗的舊碼被拒絕，畫面文字為「驗證碼不正確或已過期」

### 追溯

- 實作：`backend/services/identity_adapter.py`
- 自動化對應：無（`test_stub_totp_accepts_only_fixed_code` 只證明 stub 沒有真實時窗）
- PR／commit：本分支 `luojingting/feat/email-mfa-auth`
- User story：US3.2

---

## TC: 點驗證連結不得誤報連結無效或過期

- plan: Cloud-360 信箱註冊與 MFA（手動）
- priority: P1

### 目的

回歸案例。保護 AC1.1.2：使用者從真實信件點進驗證連結後，應進入綁定或挑戰，不得在帳號其實已驗證時看到失敗。

### 背景

1. **症狀**：信箱註冊後點信內連結，畫面回到登入並顯示失敗，使用者以為驗證信壞了。
2. **錯誤訊息逐字**：`連結無效或過期`
3. **既有自動化層為何沒抓到**：當時的 `GET /api/auth/verify-email` 測試只打一次。真實瀏覽器在 React StrictMode 下會把同一個 effect 跑兩次，第二次請求打到已消耗的 token，舊實作回過期。CI 的 TestClient 不會重送，Playwright 登入案也不走真實信件連結。修正後由 `test_verify_email_second_request_resumes_enroll` 守住第二次請求；本案例守真實信件加上真實瀏覽器。

### 受測介面

- API: `GET /api/auth/verify-email` → 200 — 驗證連結
- API: `POST /api/auth/register` → 200 — 先完成註冊以取得真實信件
- UI: `/login` — 驗證後進入綁定；失敗時 `login-error`
- 外部相依: 真實 SMTP 與真實信箱

### 前置條件

1. 真實寄信環境已就緒（同第一案）。
2. 使用尚未註冊的真實信箱。
3. 用一般瀏覽器開啟連結，不要只用 curl 代替。

### 測試步驟

| # | 操作 | 預期結果 |
|---|---|---|
| 1 | 完成真實信箱註冊並從信件取得驗證連結 | 信箱看得到驗證信 |
| 2 | 在瀏覽器開啟該連結，等待畫面穩定 | 進入綁定（`enroll-qr` 或 `enroll-secret` 可見） |
| 3 | 查看是否出現錯誤 | **不得**出現「連結無效或過期」 |
| 4 | 重新整理同一個已消耗連結 | 仍進入綁定或挑戰，**不得**改口成「連結無效或過期」 |

### 通過條件

- 第一次點擊與重新整理後，畫面都沒有「連結無效或過期」
- 畫面停在綁定或挑戰，而不是被踢回只能重新註冊

### 失敗徵兆與對應肇因

| 看得到的現象 | 可能肇因 |
|---|---|
| 第一次點擊就出現「連結無效或過期」 | 信件原點與目前前端不一致，或 token 未帶上 |
| 第一次似乎成功，穩定後卻出現該句 | 第二次 verify 請求把已消耗連結判成過期（本回歸要防的形狀） |

### 追溯

- 實作：`frontend/src/pages/LoginPage.tsx`、`backend/services/identity_session.py`
- 自動化對應：`backend/tests/test_email_mfa_register.py::RegisterEmailMfaTest::test_verify_email_second_request_resumes_enroll`
- PR／commit：本分支 `luojingting/feat/email-mfa-auth`
- User story：US1.1

---

## TC: 綁定頁出現可掃描 QR 且驗證器標籤為 Cloud-360

- plan: Cloud-360 信箱註冊與 MFA（手動）
- priority: P1

### 目的

回歸案例。保護 AC3.1.1：綁定當下使用者必須看得到可掃描的 QR；掃進驗證器後，項目標籤必須是 Cloud-360，不得是 localhost。

### 背景

1. **症狀**：進入「請安裝驗證器，掃描或複製密鑰後輸入六位數確認」頁，沒有 QR 可掃；或掃進去之後驗證器顯示 localhost。
2. **錯誤訊息逐字**：畫面當時沒有錯誤句，缺的是 QR；驗證器上的錯誤標籤是 `localhost`。
3. **既有自動化層為何沒抓到**：stub 的 enroll 不經過真實 Supabase Site URL。單元測試若只斷言 secret 非空，畫面仍可能沒畫 QR。真實 otpauth 的 issuer 來自託管專案設定，CI stub 不會重現 localhost。修正後 `test_enroll_rewrites_localhost_issuer_from_identity_service` 守住改寫；本案例守真實驗證器畫面。

### 受測介面

- API: `POST /api/auth/mfa/enroll` → 200 — 回傳綁定資料
- API: `POST /api/auth/login` → 200 — 先進入 enroll
- UI: `/login` — `enroll-qr`、`enroll-secret`、`enroll-app-hint`
- 外部相依: 真實 Supabase TOTP 與驗證器 App

### 前置條件

1. 真實 Supabase 已接上並重啟後端。
2. 一般帳號已通過第一因子，停在綁定頁。
3. 驗證器 App 可掃描 QR。

### 測試步驟

| # | 操作 | 預期結果 |
|---|---|---|
| 1 | 查看綁定頁 | 出現 `enroll-app-hint`，並出現可掃描的 `enroll-qr`；同時可看到 `enroll-secret` |
| 2 | 用驗證器掃描該 QR | 驗證器新增項目 |
| 3 | 查看驗證器上的項目標籤 | 標籤包含 `Cloud-360`，**不得**只顯示 `localhost` |

### 通過條件

- 綁定頁看得到 QR
- 驗證器項目標籤包含 `Cloud-360`，且不是 `localhost`

### 追溯

- 實作：`backend/services/identity_session.py`、`frontend/src/pages/LoginPage.tsx`
- 自動化對應：`backend/tests/test_email_mfa_challenge.py::ChallengeMfaTest::test_enroll_rewrites_localhost_issuer_from_identity_service`
- PR／commit：本分支 `luojingting/feat/email-mfa-auth`
- User story：US3.1
