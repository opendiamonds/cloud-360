# 自動化測試計畫 — 信箱註冊、Google 登入與 MFA

> Intent：`261225-email-mfa-auth`
> 分桶見 `manual-test-cases.md`。本檔涵蓋「已自動化」的落點、規格註解與突變證據。本 stage 沒有「待自動化」缺口，因此不新寫產品腳本。

## 1. 落點與理由

| 層 | 位置 | 為何落在這裡 |
|---|---|---|
| Backend HTTP 契約 | `backend/tests/test_email_mfa_*.py` | 新／改認證端點須 TestClient 斷言 status 與欄位（team.md 規則 B） |
| 真實 PostgreSQL 約束 | `backend/tests_pg/test_email_mfa_constraints.py` | 同一信箱同時註冊只留一筆、恢復碼只成功一次，需要真實列鎖 |
| Frontend e2e | `frontend/tests/e2e/login-email-mfa.spec.ts` | 前端唯一自動化層是 Playwright；本案攔截 HTTP，不連真實 Supabase |

CI 與單元測試對寄信、Google、TOTP 一律 stub。真實路徑見手動案例，不在本計畫假裝已自動化。

## 2. 已自動化的代表落點

範圍指令：

```
cd backend && .venv/bin/python -m unittest discover -s tests -t . -p 'test_email_mfa_*.py'
```

| # | 行為 | 測試 | 具體斷言 |
|---|---|---|---|
| A-1 | 註冊不發完整登入 | `test_email_mfa_register.py::RegisterEmailMfaTest::test_register_returns_verify_email_without_access_token` | `next=verify_email` 且 `access_token` 為空 |
| A-2 | 正規化信箱唯一 | 同上 `::test_register_duplicate_normalized_email_conflict` | 第二次 409，detail 指出信箱已被使用 |
| A-3 | 驗證連結重送回到綁定 | 同上 `::test_verify_email_second_request_resumes_enroll` | 第二次 200 且 `next=enroll` |
| A-4 | 密碼通過仍無完整 JWT | `test_email_mfa_login.py::LoginEmailMfaTest::test_bound_user_login_returns_challenge_without_token` | `next=challenge` 且無 `access_token` |
| A-5 | 挑戰識別不能當業務 Bearer | `test_email_mfa_session_gate.py::SessionGateTest::test_challenge_id_is_not_business_bearer` | `GET /api/auth/me` 以 challenge id 當 Bearer 得 401 |
| A-6 | 舊 iat 失效 | 同上 `::test_token_issued_before_min_iat_rejected` | 早於門檻的 JWT 打 `/me` 得 401 |
| A-7 | 正確 stub TOTP 才發 session | `test_email_mfa_challenge.py::ChallengeMfaTest::test_totp_success_issues_session` | 通過後有 `access_token` |
| A-8 | 綁定回傳 10 枚恢復碼 | 同上 `::test_enroll_confirm_returns_ten_recovery_codes` | `recovery_codes` 長度 10 |
| A-9 | issuer 不得把 localhost 交給驗證器 | 同上 `::test_enroll_rewrites_localhost_issuer_from_identity_service` | otpauth 含 `Cloud-360`、不含 `localhost` |
| A-10 | 後端重載後正確 TOTP 仍可綁定 | 同上 `::test_enroll_confirm_restores_identity_session_after_memory_wipe` | 清空記憶體 session 後 confirm 仍 200 |
| A-11 | Google 開始由後端轉址 | 同上 `::test_google_start_redirects` | 回應為轉址 |
| A-12 | 恢復碼用過即失效 | `test_email_mfa_recovery.py::RecoveryCodeTest::test_recovery_code_cannot_be_reused_after_success` | 第二次使用被拒 |
| A-13 | 重設不解除 MFA | `test_email_mfa_reset.py::PasswordResetTest::test_reset_changes_password_keeps_mfa` | 重設後登入仍要第二因子 |
| A-14 | 登入 e2e 信箱欄並走完第二因子 | `frontend/tests/e2e/login-email-mfa.spec.ts` › `信箱欄送出後走完第二因子並登入` | 出現 `login-email-input`，送出 TOTP 後離開 `/login` 且看得到 username |
| A-15 | PG：同一正規化信箱併發只留一筆 | `tests_pg/test_email_mfa_constraints.py` | 約束測試綠燈 |

完整測試清單以 `backend/tests/test_email_mfa_*.py` 為準。build-and-test 當時 MFA 單元測試 55 則通過。

## 3. 規格註解

本 intent 新增的 Python 測試在 docstring 內含 `@purpose`／`@api`／`@given`／`@step`／`@pass`／`@story`。Playwright 案在 `test()` 前的 `/** */` 區塊含同樣標記。`tcms_sync.py --spec` 只解析 Playwright，不同步 Python docstring；規格仍寫在 code 旁，避免 TCMS 手寫描述過期。

本 stage 補了回歸 `@note`：

- `test_enroll_confirm_restores_identity_session_after_memory_wipe`：後端重載後正確 TOTP 被說成錯誤。

## 4. 突變驗證

每一項都是：改回錯誤行為 → 跑對應測試 → 確認紅燈 → 還原 → 再跑綠燈。

| # | 突變 | 預期變紅的測試 | 結果 |
|---|---|---|---|
| M1 | 已綁定帳號登入成功時改發 `access_token`，不再只回 `challenge` | `test_bound_user_login_returns_challenge_without_token` | 見下方實跑紀錄 |
| M2 | 驗證連結第二次請求改回「連結無效或過期」 | `test_verify_email_second_request_resumes_enroll` | 見下方實跑紀錄 |
| M3 | 綁定回應不再把 otpauth issuer 改寫成 Cloud-360 | `test_enroll_rewrites_localhost_issuer_from_identity_service` | 見下方實跑紀錄 |

實跑紀錄（2026-12-26，還原後三則測試皆再綠）：

| # | 突變後結果 | 還原後 |
|---|---|---|
| M1 | `AssertionError: 'session' != 'challenge'` | OK |
| M2 | 第二次 `GET /api/auth/verify-email` 得 `400 != 200` | OK |
| M3 | `issuer=Cloud-360` 不在 otpauth，實際為 `issuer=localhost` | OK |

突變期間以取代字串改碼，結束後 `git checkout` 還原，`git diff` 對那兩支服務檔為空。
