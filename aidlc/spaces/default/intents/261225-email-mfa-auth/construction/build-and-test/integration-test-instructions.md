# 整合測試指示

策略：Standard。單元測試加關鍵邊界整合。寄信與 Supabase／Google 在 CI 與單元測試 stub。真實寄信不在本檔執行。

上游：`construction/email-mfa-auth/code-generation/unit-test-instructions.md`。

## 測試框架

- 後端：Python `unittest`、FastAPI `TestClient`。不引入 pytest。
- 真實 PostgreSQL：`backend/tests_pg/`。
- 前端：Playwright。登入案攔截 HTTP，不連真實外部身分。
- 不把 `tests_redis` 納入本階段。

## 本單元後端

```bash
backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test_email_mfa_*.py' -v
backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test_auth.py' -v
backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test_me_endpoint.py' -v
```

涵蓋：註冊、登入、舊帳號綁定、重設、挑戰、恢復碼、工作階段閘門、身分轉接、`/me` 欄位。

## 真實 PostgreSQL 邊界

```bash
cd backend && DATABASE_URL='postgresql+psycopg://postgres:postgres@localhost:5434/cloud360' \
  .venv/bin/python -m unittest discover -s tests_pg -t . -p 'test_email_mfa_constraints.py' -v
```

涵蓋：正規化信箱唯一、恢復碼同時提交只成功一次。

## 全量回歸

```bash
backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test_*.py'
```

核准的驗證指令與 Construction Verification Command 相同。通過條件：結束碼 0。

## 登入 e2e

```bash
cd frontend && BASE_URL=http://localhost:8090 npx playwright test tests/e2e/login-email-mfa.spec.ts --project=chromium
```

通過條件：登入頁出現信箱欄；走完第二因子後進入已登入狀態。結束碼 0。測試 stack 的 CORS 與 `VITE_API_BASE_URL` 都是 `http://localhost:8090`，不要改打 `127.0.0.1`。起 stack 時不要讓本機 shell 的 `REDIS_URL=redis://localhost:6379/0` 覆寫 compose 預設。

相關既有 e2e 至少再跑：

```bash
cd frontend && BASE_URL=http://localhost:8090 npx playwright test tests/e2e/regression.spec.ts tests/e2e/entry-page.spec.ts tests/e2e/entry-page-live.spec.ts --project=chromium
```

## 覆蓋期望

- Standard：每元件 5 到 8 則；本單元後端測試檔合計應高於此底線。
- 新或改的認證 HTTP 端點有 TestClient，斷言 status 與 `response_model` 欄位集合。
- 既有 suite 維持綠燈。
- 本 repo 無 coverage.py 閘門；不以行覆蓋率百分比作為通過條件。

## 測試資料

沿用 `backend/tests/email_mfa_support.py` 與各測試檔的 seed。e2e 攔截層不寫真實資料庫。
