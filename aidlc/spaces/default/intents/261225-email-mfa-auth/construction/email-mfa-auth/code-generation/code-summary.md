# 程式摘要

單元 `email-mfa-auth`。瀏覽器只打 Cloud-360；身分與寄信經後端轉接。CI 與單元測試 stub 寄信與身分埠，沒有開通付費方案。

## 改了什麼

- `users` 增加 `email`、`supabase_user_id`、`email_verified`、`mfa_enabled`；未綁定舊帳號的 `password_hash` 可空。新表保存 pending 註冊、挑戰、恢復碼、信件連結、次數窗、最早可接受 JWT `iat` 與稽核。
- 登入／註冊成功必回 `next`。只有 `next=session` 才發完整 JWT，`sub` 仍是 username。挑戰識別不能當業務 Bearer。
- 切換門檻寫在 PostgreSQL `auth_settings`。缺列或 `iat` 早於門檻時，業務 HTTP、大腦與協作連線都拒絕。
- bootstrap `admin` 在任何環境都以帳號密碼單因子登入，不必綁定信箱。demo persona 僅在 local 或明確 opt-in 時可單因子。staging 上非 `admin` 帳號不豁免。一般帳號永不豁免。
- 登入頁依 `next` 切步驟；側欄、分享、成員、管理仍顯示 username。重設連結回到 `/login`。
- 環境範本、compose、`render-env.sh`、`DEPLOY.md`、`LOCAL-DEV.md`、`schema_rbac.sql` 已同步。真實寄信不進 CI。

## 測試

- `backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test_email_mfa_*.py' -v`：55 則通過。
- `backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test_auth.py' -v`：14 則通過。
- `backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test_me_endpoint.py' -v`：3 則通過。
- `DATABASE_URL=postgresql+psycopg://…` 跑 `tests_pg/test_email_mfa_constraints.py`：2 則通過。
- `backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test_*.py'`：1827 則通過。啟動補丁 `_ensure_email_mfa_schema` 已列入 `init_db` 替身清單，避免既有啟動順序測試在沒有 PostgreSQL 的 CI 連到 5432。
- `BASE_URL=http://127.0.0.1:5173 npm run test:e2e --prefix frontend -- tests/e2e/login-email-mfa.spec.ts`：1 則通過（攔截 HTTP）。
- `python3 scripts/validate_env_contract.py`、`python3 scripts/validate_repo_contract.py`、OpenAPI dump／`--check` 與 `npm run gen:types` 通過。

## 與計畫的差

步驟 1 到 6 依計畫完成。恢復碼保存確認走 `POST /api/auth/mfa/recovery/ack`，通過後才發 session。本機後端用 `AUTH_CALLBACK_ORIGIN`，不讀部署專用的 `PUBLIC_URL`。p95 負載量測與真實寄信留給手動與後續測試案例管理。驗證時既有套件另有兩處必須補上：`init_db` 替身清單要攔 `_ensure_email_mfa_schema`；登入頁不得在 effect 內同步 setState。另有一則既有 IaC 性質測試在名稱被 `safe_label` 改寫後找不到原文，已在「無法轉換」註解保留原始名稱，測試仍斷言每個輸入名稱都出現。
