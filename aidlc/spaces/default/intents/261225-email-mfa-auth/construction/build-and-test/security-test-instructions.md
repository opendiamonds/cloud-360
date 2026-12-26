# 安全測試指示

NFR 安全目標存在。本階段跑可在本機與 CI 執行的檢查。不開 SAST／DAST 產品，不開通付費 Supabase／Google。

上游：`construction/email-mfa-auth/nfr-requirements/security-requirements.md`、`nfr-design/security-design.md`。

## 登入門檻與授權

```bash
backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test_email_mfa_login.py' -v
backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test_email_mfa_challenge.py' -v
backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test_email_mfa_session_gate.py' -v
backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test_email_mfa_recovery.py' -v
```

判定：

- NFR8.1／NFR8.2：只持有挑戰識別時，業務 HTTP 拒絕；過期挑戰與舊 JWT 拒絕。
- NFR1.1：認證端點 TestClient 斷言 status 與欄位集合。
- NFR8.5：登入失敗、第二因子失敗、寄信次數上限。
- bootstrap `admin` 任何環境可單因子；demo persona 僅本機允許時豁免；一般帳號不豁免。

## 秘密與網路暴露

```bash
python3 scripts/validate_repo_contract.py
python3 scripts/validate_env_contract.py
```

另抽查：

- 版控與前端原始碼不得出現 service role 金鑰或 Google 用戶端秘密原文。
- `frontend/src` 不得直連 Supabase 管理 API。
- 非 local 缺 `SUPABASE_URL` 時 `configure_auth_env` 失敗且錯誤含鍵名：`test_email_mfa_identity.py`。
- 恢復碼與密碼不明文入庫：`test_email_mfa_recovery.py`。

## 瀏覽器契約

```bash
cd frontend && BASE_URL=http://localhost:8090 npx playwright test tests/e2e/login-email-mfa.spec.ts --project=chromium
```

NFR3.1：登入頁有信箱欄，完成第二因子後已登入。

## 測試分桶

- NFR2.1：單元測試設 `AUTH_MAIL_STUB=1`，不連真實信箱。
- NFR4.1：不把信箱正規化或 TOTP 列入 PBT 硬約束；既有 IaC／cost／routing PBT 仍須綠燈（全量 suite）。
- NFR5.1：挑戰在資料庫；CI 不跑 `tests_redis`。
- NFR6.1：測試案例管理四項產出屬後續 `tcms-test-cases`；本階段只確認該義務仍在，不在本檔假裝已完成。

## TOTP 時窗

NFR9.1：時窗由外部身分服務設定為前後各 1 步、一步 30 秒。本機 stub 只核對固定碼。真實時窗要在已設定的外部身分服務上核對；沒有該服務時不得宣稱已量到邊界。

## 不做

不對第三方做滲透。不把真實寄信放進 CI。
