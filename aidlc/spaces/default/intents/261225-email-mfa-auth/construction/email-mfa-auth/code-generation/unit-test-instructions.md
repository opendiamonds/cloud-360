# 單元測試指示

單元 `email-mfa-auth`。策略為 Standard：每個元件 5 到 8 個測試，加上關鍵邊界的整合測試。本範圍不另加新測試下限，既有套件須維持綠燈。

## 測試框架

- 後端：Python `unittest`、`hypothesis`、`unittest.mock`、FastAPI `TestClient`。不引入 pytest。
- 前端：既有 Playwright。不引入 vitest／jest。
- 不把 `tests_redis` 納入本單元或 CI。
- 寄信與 Supabase／Google 呼叫在單元測試與 CI stub／mock。真實寄信不在本檔執行。

## 先確認跑得動

在寫第一個本單元測試前，先確認既有指令可執行：

```bash
backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test_auth.py' -v
```

前端 e2e 執行器確認：

```bash
cd frontend && npx playwright test tests/e2e/entry-page.spec.ts --list
```

## 本單元指令

只跑本單元新增或改寫的測試，不要用全庫指令代替：

```bash
backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test_email_mfa_*.py' -v
backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test_me_endpoint.py' -v
```

真實 PostgreSQL 並行與唯一約束：

```bash
backend/.venv/bin/python -m unittest discover -s backend/tests_pg -t backend -p 'test_email_mfa_constraints.py' -v
```

登入 e2e：

```bash
cd frontend && npx playwright test tests/e2e/login-email-mfa.spec.ts
```

## 預期數量

| 元件 | 檔案 | 約略數量 |
|---|---|---|
| IdentityAndSession | `test_email_mfa_identity.py`、`test_email_mfa_register.py`、`test_email_mfa_login.py`、`test_email_mfa_legacy_bind.py`、`test_email_mfa_reset.py` | 8 |
| 第二因子與恢復碼 | `test_email_mfa_challenge.py`、`test_email_mfa_recovery.py` | 8 |
| Authorization | 沿用既有授權測試，本單元不改權限矩陣 | 既有 |
| LoginSurface | `frontend/tests/e2e/login-email-mfa.spec.ts` | 1 案走完信箱欄與第二因子後已登入 |
| CollaborationDirectory | 既有成員／分享測試仍用 username | 既有 |
| BrainAndCollabAccess | `test_email_mfa_session_gate.py` | 5 |
| `/me` | `test_me_endpoint.py` | 既有加上 `email`、`mfa_enabled` 欄位 |

每個新或改的認證 HTTP 端點至少一個 TestClient，斷言 status 與 `response_model` 欄位集合。

## 替身

- 寄信埠：測試注入假實作，記錄有寄或寄失敗，不對外連線。
- Supabase Auth 與 Google：mock 轉接層。TOTP 成功／失敗由假轉接回傳。
- 資料庫：沿用 `backend/tests/helpers.py` 的 SQLite 策略；唯一約束與列鎖另用 `tests_pg`。
- `get_db` 與必要時的身分轉接可用 `app.dependency_overrides`。完整登入門檻測試不要覆寫掉 `get_current_user`，以免測不到拒絕。

## 測試資料

- 未綁定舊帳號：只有 username 與 bcrypt 雜湊。
- 已綁定帳號：正規化信箱、已驗證、已啟用 MFA。
- 挑戰：5 分鐘內有效；另備一筆過期挑戰。
- 恢復碼：一枚未使用、一枚已使用。
- 停用帳號、pending 帳號各一。
- 本機豁免只在測試裡打開允許的 local 開關，不得當成 staging 預設。

## 覆蓋目標

維持 `org.md` 的 80% 宣稱。現況無法量測覆蓋率，本單元不以調低門檻換綠燈。本單元以 TestClient、並行約束與登入 e2e 作為可判定底線。

## 通過條件

上列本單元指令結束碼為 0。新測試含 `@purpose`／`@given`／`@step`／`@pass`／`@story` 規格註解，以及 `@api` 或 `@ui`。預期結果不得只寫「正常」或「成功」。
