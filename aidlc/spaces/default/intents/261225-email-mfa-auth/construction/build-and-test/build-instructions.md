# 建置指示

單元 `email-mfa-auth`。brownfield：不新增獨立服務。建置驗證對齊 CI 的 repo-contract、frontend、backend import／drift 閘門。

上游：`construction/email-mfa-auth/code-generation/code-generation-plan.md`、`unit-test-instructions.md`、`code-summary.md`。

## 依賴安裝

- Backend：使用 `backend/.venv`，不要用系統 Python。缺依賴時：`backend/.venv/bin/pip install -r backend/requirements.txt`。
- Frontend：`frontend/node_modules` 已存在即可；否則 `cd frontend && npm ci`。
- Playwright 瀏覽器：`cd frontend && npx playwright install chromium`（本機已裝可略過）。

## 環境設定

- 本機後端：`backend/.env`，`APP_ENV=local`，`DATABASE_URL` 指向本機 PostgreSQL（目前 `localhost:5434`）。
- `APP_ENV=local` 且 `SUPABASE_URL` 留空時，身分與寄信走 stub。不開通付費方案。
- 前端：Vite `http://127.0.0.1:5173`；後端：`127.0.0.1:8020`。見 `LOCAL-DEV.md`。
- Redis：`6379`。本單元挑戰不放 Redis，但後端啟動仍要三個 Redis 變數。
- 真實 PostgreSQL 並行測試：`DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5434/cloud360`。

## 建置指令

```bash
python3 scripts/validate_repo_contract.py
python3 scripts/validate_env_contract.py
python3 scripts/validate_cost_calculator_boundary.py
python3 scripts/validate_pricing_lookup_boundary.py
python3 scripts/validate_embedding_provider_value.py
cd frontend && npm run lint
cd frontend && npm run check:types && npm run check:ws-types
cd frontend && npm run build
cd backend && DATABASE_URL='postgresql+psycopg://postgres:postgres@localhost:5432/cloud360' JWT_SECRET=ci_only_not_a_real_secret .venv/bin/python -c "import main; print('app:', main.app.title)"
cd backend && DATABASE_URL='postgresql+psycopg://postgres:postgres@localhost:5432/cloud360' JWT_SECRET=ci_only_not_a_real_secret .venv/bin/python scripts/dump_openapi.py --check
cd backend && .venv/bin/python scripts/dump_ws_contract.py --check
cd backend && .venv/bin/python scripts/gen_mcp_tools.py --check
```

後端無獨立 compile 產物；以 `import main` 與 unittest 能載入為驗證。

## 建置驗證

- 五支 repo／env／boundary 腳本結束碼 0
- `lint` 無 error（既有 hooks warning 可接受）
- `check:types`／`check:ws-types` 通過
- `frontend/dist/index.html` 存在，且 `dist/` 內沒有 `openapi*` 檔
- OpenAPI／WS／MCP dump `--check` 通過

## 常見問題

- 系統 python 缺套件：改用 `backend/.venv/bin/python`。
- OpenAPI import 需要可解析的 `DATABASE_URL` 與 `JWT_SECRET`；不必真的連上 5432，只要 driver 字串合法。
- Playwright 找不到頁面：確認 `BASE_URL` 指向正在跑的 Vite 或 preview。
- ui-regression 對齊 `http://localhost:8090`。`127.0.0.1:8090` 會讓打包後的前端跨來源打 API，CORS 只允許 localhost。
- 起 `deploy/docker-compose.test.yml` 前清掉本機 `REDIS_URL`／`REDIS_USER`／`REDIS_PASSWORD`，否則 backend 會去連容器內的 localhost，大腦握手失敗。
