# Build Instructions — 261213-brain-entry-ux

## 範圍

本 intent 為 brownfield bugfix，不新增獨立服務或部署堆疊。建置驗證以前端正式 bundle 與後端 import／測試 runner 為準。

上游：`construction/code-generation/code-generation-plan.md`、`unit-test-instructions.md`、`code-summary.md`。

## 依賴與環境

- Backend：`backend/.venv`（含 `langgraph` 等；勿用缺依賴的系統 python）。
- Frontend：`frontend/node_modules`（`npm ci`／既有安裝即可）。
- 本機可選：uvicorn `8020`、vite `5173`（見 `LOCAL-DEV.md`）；Playwright 攔截層以 `vite preview :8090` 即可。

## 建置指令

```bash
cd frontend && npx tsc -b
cd frontend && npm run lint
cd frontend && npm run check:ws-types && npm run check:types
cd frontend && npx vite build
```

後端無獨立 compile 產物；以 unittest 能 import 為驗證。

## 建置驗證

- `tsc -b` exit 0
- `lint` 無 error（既有 3 個 hooks warning 可接受）
- `check:ws-types`／`check:types` 通過
- `frontend/dist/index.html` 存在

## 常見問題

- Playwright 找不到 preview：同一 shell 內起 `vite preview --port 8090 --strictPort` 再跑測試。
- 系統 python 缺 `langgraph`：改用 `backend/.venv/bin/python`。
