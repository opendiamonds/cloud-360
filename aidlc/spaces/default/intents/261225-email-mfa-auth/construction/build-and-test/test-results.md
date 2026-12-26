# 測試結果

單元 `email-mfa-auth`。本階段指令在修正測試環境後全部結束碼 0。適用目標仍有三項 `Unverified`，本階段不得標為成功。

## 建置狀態

成功。對齊 `build-instructions.md` 的 repo／env／boundary 腳本、frontend lint／types／build、backend import、OpenAPI／WS／MCP `--check` 結束碼皆為 0。lint 0 error、3 則既有 warning。`frontend/dist` 無 openapi 檔。

## 測試結果

| 集合 | 總數 | 通過 | 失敗 | 略過 | 結束碼 |
|---|---|---|---|---|---|
| `test_email_mfa_*.py` | 55 | 55 | 0 | 0 | 0 |
| `test_auth.py` | 14 | 14 | 0 | 0 | 0 |
| `test_me_endpoint.py` | 3 | 3 | 0 | 0 | 0 |
| `tests_pg/test_email_mfa_constraints.py` | 2 | 2 | 0 | 0 | 0 |
| 全量 `backend/tests/test_*.py` | 1827 | 1827 | 0 | 0 | 0 |
| IaC generator PBT | 14 | 14 | 0 | 0 | 0 |
| intent routing PBT | 126 | 126 | 0 | 0 | 0 |
| estimate parser PBT | 21 | 21 | 0 | 0 | 0 |
| Playwright chromium 全量，`BASE_URL=http://localhost:8090` | 259 | 259 | 0 | 0 | 0 |

本 repo 無 coverage.py。classic 不以 80% 行覆蓋率當本階段閘門。

## 失敗細節

最終全量 Playwright 無失敗。先前失敗都已排除，不是產品回歸：

1. `BASE_URL=http://127.0.0.1:5173`：`page.request` 打 Vite 同源 `/api` 得 404；本機 `APP_ENV=local` 不回 `verify_token`。
2. `BASE_URL=http://127.0.0.1:8090`：打包前端的 API 根是 `http://localhost:8090`，CORS 只允許 localhost，真實登入失敗。
3. 測試 stack 繼承本機 `REDIS_URL=redis://localhost:6379/0`，大腦握手 `redis_unreachable`，`entry-page-live` 逾時。清掉覆寫並改打 `localhost:8090` 後 259 則通過，含 `login-email-mfa.spec.ts` 與 live 握手。

## 本機探測

- NFR8.3：20 併發 `/me` p95 45.2 ms，代碼皆 200；挑戰當 Bearer p95 5.4 ms，代碼皆 401。
- NFR8.4：20 併發本機 stub 登入 p95 578.0 ms，低於 3 s。
- NFR8.6：10 登入加 10 `/me` 同時進行時，`/me` p95 89.5 ms。
- NFR8.11：錯誤 TOTP 確認綁定回 401，再登入 `next=enroll` 且無 `access_token`。
- NFR3.4：鍵盤完成錯誤登入、重設拒絕、admin 登入、信箱帳號第二因子後進入 `/waiting-approval`。
- NFR7.6／7.7／7.8：測試庫可依 `action` 與 `occurred_at` 讀回 `signup_requested`、`email_verified`、`login_failed`、`login_first_factor_ok`、`mfa_failed`、`mfa_ok`、`recovery_used`、`legacy_email_bound`、`password_reset_requested`、`session_issued`。`detail` 只有遮罩信箱或短因由。成功與失敗動作不同。`password_reset_ok` 由 `test_reset_changes_password_keeps_mfa` 覆蓋。
- NFR2.2 本機：8090 註冊後 stub 日誌有 `stub mail purpose=verify_email`；寄失敗由 `test_register_mail_failure_does_not_claim_sent` 覆蓋。
- NFR7.5：`GET /api/auth/google/start` 只回到 `AUTH_CALLBACK_ORIGIN`；`https://cloud360.danniel.cc/` 回 200 且憑證驗證結果 0。staging 仍是 2026-12-13 的舊前端，不是這次 MFA 建置。

## Target Verification Matrix

| Target ID | Source | Expected | Actual | Evidence | Owning Stage | Verdict |
|---|---|---|---|---|---|---|
| TC-BUILD | build-instructions.md | CI 對等建置指令結束碼 0 | 全數結束碼 0 | `/tmp/c360-bt/{repo-contract,env-contract,lint,types,build,import,openapi,ws,mcp}.log` | build-and-test | Met |
| TC-SUITE | Testing Contract／Construction Verification Command | 全量 unittest 結束碼 0 | 1827 則 OK | `/tmp/c360-bt/discover.log` | build-and-test | Met |
| TC-UNIT-MFA | unit-test-instructions.md | `test_email_mfa_*.py` 結束碼 0 | 55 則 OK | `/tmp/c360-bt/mfa-unit.log` | build-and-test | Met |
| TC-PG | unit-test-instructions.md | `test_email_mfa_constraints.py` 結束碼 0 | 2 則 OK | `/tmp/c360-bt/pg.log` | build-and-test | Met |
| TC-E2E | practices Q6／NFR3.1 | 登入 e2e 結束碼 0，信箱欄且已登入 | `login-email-mfa` 通過；全量 259 通過 | `/tmp/c360-bt/e2e-fixed.log` | build-and-test | Met |
| TC-CONTRACT | repo／env contract | 驗證腳本通過 | 兩支腳本通過 | `/tmp/c360-bt/{repo-contract,env-contract}.log` | build-and-test | Met |
| NFR1.1 | security-requirements.md | 認證端點 TestClient | MFA 認證 TestClient 55 則通過 | `/tmp/c360-bt/mfa-unit.log` | build-and-test | Met |
| NFR2.1 | security-requirements.md | CI／單元測試 stub 寄信 | 測試 compose 內嵌 `AUTH_MAIL_STUB=1` | `deploy/docker-compose.test.yml` | build-and-test | Met |
| NFR2.2 | reliability-requirements.md | 本機可驗證有寄出或寄失敗；staging 真實寄信 | 本機 stub 可驗證；staging 真實寄信未執行 | `/tmp/c360-bt/nfr-probes.log`、backend stub 日誌 | build-and-test | Unverified |
| NFR3.1 | security-requirements.md | 登入 e2e 信箱欄與已登入 | 信箱欄與第二因子後離開登入頁 | `/tmp/c360-bt/e2e-fixed.log` | build-and-test | Met |
| NFR3.2 | performance-requirements.md | 登入卡預設／載入／錯誤文字可區分 | 預設「登入系統」、載入「登入中…」、錯誤「帳號或密碼錯誤」 | `frontend/src/pages/LoginPage.tsx`、regression 錯誤密碼案 | build-and-test | Met |
| NFR3.3 | performance-requirements.md | 拒絕用文字說明 | 錯誤與重設拒絕皆有文字 | `/tmp/c360-bt/keyboard-nfr.log` | build-and-test | Met |
| NFR3.4 | performance-requirements.md | 主要步驟可用鍵盤完成 | 鍵盤完成登入、第二因子、重設拒絕 | `/tmp/c360-bt/keyboard-nfr.log` | build-and-test | Met |
| NFR4.1 | security-requirements.md | 不擴大 PBT 清單；既有核心 PBT 綠燈 | IaC／routing／estimate parser 綠燈；未把 TOTP 列入 PBT | `/tmp/c360-bt/{pbt-iac,pbt-routing,pbt-cost}.log` | build-and-test | Met |
| NFR5.1 | security-requirements.md | 挑戰不放 Redis；CI 不跑 tests_redis | 挑戰在資料庫；workflow 無 tests_redis | `backend/models.py`、`.github/workflows` | build-and-test | Met |
| NFR6.1 | security-requirements.md | tcms-test-cases 四項產出與驗證 | 義務仍在；本階段未產出 TCMS 四項 | `TESTING.md`、classic 計畫 Skip | tcms-test-cases | Unverified |
| NFR7.1 | security-requirements.md | 秘密不進版控、日誌、前端錯誤原文 | 前端無 supabase；版控無 service role 實值 | `/tmp/c360-bt/security-grep.log` | build-and-test | Met |
| NFR7.2 | security-requirements.md | 非 local 缺鍵啟動失敗且含鍵名 | `test_non_local_missing_supabase_url_fails_startup` 通過 | `backend/tests/test_email_mfa_identity.py` | build-and-test | Met |
| NFR7.3 | security-requirements.md | 密碼／TOTP／恢復碼／重設憑證不明文入庫或入日誌 | 恢復碼為 `$2b$` 雜湊；綁定帳號 `password_hash` 空、改由身分轉接保管；日誌無 TOTP／恢復碼原文 | 測試庫查詢、`test_recovery_hashes_are_not_plaintext` | build-and-test | Met |
| NFR7.4 | security-requirements.md | 瀏覽器不持有管理金鑰、不直連外部身分 | `frontend/src` 無 supabase／service_role | `/tmp/c360-bt/security-grep.log` | build-and-test | Met |
| NFR7.5 | security-requirements.md | 回呼列入允許清單；staging 走 HTTPS | 回呼只接受設定原點；staging HTTPS 200 | `deploy/.env.example`、curl HTTPS | build-and-test | Met |
| NFR7.6 | security-requirements.md | 稽核事件可區分且不含秘密 | 測試庫事件可區分，信箱已遮罩 | 測試庫 `auth_audit_events` | build-and-test | Met |
| NFR7.7 | observability-requirements.md | 稽核可依動作與時間讀回 | `action` 與 `occurred_at` 可查 | 測試庫查詢 | build-and-test | Met |
| NFR7.8 | observability-requirements.md | 成功與失敗是不同動作 | `mfa_ok` 與 `mfa_failed`、`session_issued` 與 `login_failed` 分開 | 測試庫查詢 | build-and-test | Met |
| NFR8.1 | security-requirements.md | 未完成第二因子不得發完整登入 | 挑戰中 `/me` 拒絕；綁定失敗無 token | MFA unit、`/tmp/c360-bt/nfr-probes.log` | build-and-test | Met |
| NFR8.2 | security-requirements.md | 挑戰 5 分鐘失效；舊 JWT 失效 | 過期挑戰與舊 iat 測試通過 | `test_email_mfa_challenge.py`、`test_email_mfa_session_gate.py` | build-and-test | Met |
| NFR8.3 | performance-requirements.md | p95 ≤ 300 ms（20 併發） | `/me` 45.2 ms；拒絕 5.4 ms | `/tmp/c360-bt/perf-concurrent.log` | build-and-test | Met |
| NFR8.4 | performance-requirements.md | 外部路徑 p95 ≤ 3 s 或明確失敗 | stub 登入 p95 578.0 ms | `/tmp/c360-bt/perf-concurrent.log` | build-and-test | Met |
| NFR8.5 | security-requirements.md | 次數上限生效 | 登入、第二因子、寄信上限測試通過 | MFA unit | build-and-test | Met |
| NFR8.6 | scalability-requirements.md | 20 併發仍守住 NFR8.3 | 同時登入期間 `/me` p95 89.5 ms | `/tmp/c360-bt/perf-overlap.log` | build-and-test | Met |
| NFR8.7 | scalability-requirements.md | 同一信箱同時註冊只留一筆 | PG 約束測試通過 | `/tmp/c360-bt/pg.log` | build-and-test | Met |
| NFR8.8 | scalability-requirements.md | 只承認最新挑戰 | `test_new_login_supersedes_open_challenge` 通過 | MFA unit | build-and-test | Met |
| NFR8.9 | scalability-requirements.md | 同一恢復碼只成功一次 | PG 恢復碼原子消耗通過 | `/tmp/c360-bt/pg.log` | build-and-test | Met |
| NFR8.10 | reliability-requirements.md | 驗證前不建立可登入 pending 帳號 | 註冊只回 `verify_email` | `test_email_mfa_register.py` | build-and-test | Met |
| NFR8.11 | reliability-requirements.md | 綁定失敗則 MFA 仍未啟用 | 錯誤碼後再登入仍 `enroll` | `/tmp/c360-bt/nfr-probes.log` | build-and-test | Met |
| NFR8.12 | reliability-requirements.md | 寄信失敗不假裝已寄出 | 註冊寄信失敗測試通過 | `test_email_mfa_register.py` | build-and-test | Met |
| NFR8.13 | reliability-requirements.md | 身分對不到唯一使用者則拒絕 | session gate 與登入對應失敗拒絕 | `test_email_mfa_session_gate.py` | build-and-test | Met |
| NFR8.14 | reliability-requirements.md | 外部呼叫 5 秒失敗且不自動重試 | `EXTERNAL_TIMEOUT_SEC == 5.0` | `test_external_timeout_is_five_seconds` | build-and-test | Met |
| NFR9.1 | security-requirements.md | TOTP 時窗前後各 1 步 | stub 只承認固定碼 `123456`；未在真實身分服務量到前後各 1 步 | `test_stub_totp_accepts_only_fixed_code`、`identity_adapter.py` | build-and-test | Unverified |
| NFR10.1 | reliability-requirements.md | schema_rbac.sql、DEPLOY.md、LOCAL-DEV.md 已同步 | 三份文件都寫到 MFA 欄位與表 | 檔案抽查 | build-and-test | Met |
| NFR11.1 | reliability-requirements.md | 新環境變數進範本且環境不混用 | env contract 通過 | `/tmp/c360-bt/env-contract.log` | build-and-test | Met |

## 未驗證項

1. **NFR9.1**：設計把時窗交給外部身分服務。本機／CI stub 沒有 30 秒步進時鐘，不能判定邊界內接受、再往外一步拒絕。要量到這條，需要已設定時窗的真實 Supabase，或把 stub 改成可測時窗。開通付費身分服務須先問過。
2. **NFR2.2 staging 子句**：本機 stub 已能看到寄出。這次 MFA 程式尚未部署到 staging，也沒有真實收件匣可查驗證信。classic 計畫跳過部署階段。
3. **NFR6.1**：`tcms-test-cases` 四項產出還沒做。計畫列 Skip，但 Mandated 仍要求做完。

## 就緒評估

建置與本機自動化通過。因上列三項 `Unverified`，本階段失敗，不得進入成功閘門。
