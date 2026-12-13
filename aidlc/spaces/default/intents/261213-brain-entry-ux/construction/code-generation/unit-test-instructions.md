# Unit Test Instructions — 261213-brain-entry-ux

## Framework / posture

- Backend: Python `unittest` + `hypothesis` + `unittest.mock`（**不用 pytest**）。
- Frontend automation: Playwright only（不引入 vitest／jest）。
- Strategy: **Minimal** + bugfix scope floor（targeted regression）+ test-after。
- ADR-0006：agent routing／推薦純函式必須含 Hypothesis PBT。

## Runnable commands（unit-scoped）

在寫／跑本 intent 測試前先確認 runner：

### Backend（本 intent 新增／擴充檔）

在 `backend/` 以專案 venv 執行（系統 python 缺 `langgraph`）：

```bash
cd backend && .venv/bin/python -m unittest \
  tests.test_brain_entry_recommend \
  tests.test_hierarchy_shared_project \
  tests.test_brain_gateway_turn \
  tests.test_ws_contract \
  tests.test_dump_ws_contract \
  -v
```

- `tests.test_brain_entry_recommend`：推薦純函式 example＋Hypothesis 性質、與前端共用導覽的漂移測試、閘道整合（推薦／導頁／入口結構化交辦／deny）。
- `tests.test_hierarchy_shared_project`：共享專案 `list_systems`／解析／命名的 allow／deny。
- `tests.test_brain_gateway_turn`：既有檔，`below_threshold` 的 `kind` 由 `intent` 改為 `recommend` 的預期已更新。

全量回歸（完成後／CI）：

```bash
cd backend && .venv/bin/python -m unittest discover -s tests -v
```

### Frontend（本 intent 案例）

e2e 需要被服務的前端（同源）。本機以正式建置驗證：

```bash
cd frontend && npx vite build && npx vite preview --port 8090 --strictPort   # 另一個終端機
cd frontend && BASE_URL=http://localhost:8090 npx playwright test \
  tests/e2e/brain-entry-ux.spec.ts \
  tests/e2e/entry-page.spec.ts \
  tests/e2e/object-picker.spec.ts \
  tests/e2e/project-access.spec.ts \
  tests/e2e/a11y.spec.ts \
  --project=chromium
cd frontend && npx tsc -b && npm run lint && npm run check:ws-types && npm run check:types
```

- 新檔：`tests/e2e/brain-entry-ux.spec.ts`（8 案例）。
- 既有檔因行為改變而更新的案例：`entry-page.spec.ts`（空狀態卡片、側欄置頂）、`object-picker.spec.ts`（被分享專案可選）、`project-access.spec.ts`（入口卡片）、`a11y.spec.ts`（選單就緒斷言改為 `brain-object-project-18`）。
- `iac-workspace.spec.ts`、`regression.spec.ts` 需要真實後端登入（`admin／admin123`），不在本機攔截層範圍。

## Coverage expectations

- 每個 FR 至少一條可判定自動化斷言（最小有效層）。
- Routing／推薦純函式：example + **PBT**（輸出 ⊆ 權限集合、len≤3、無 exclude 組）。
- 共享專案：allow／deny 雙向。
- 既有 suite 必須維持綠燈。

## Mocking guidance

- Backend DB：沿用 `tests/helpers.py` in-memory SQLite + seed。
- Playwright：攔截 `/api`；新增端點必須 mock（NFR1）。
- WS clarify／recommend：用既有 brain e2e harness／stub，不連真實 LLM。

## Test data

- 使用者：有 K1 + 部分 story view；另一角色缺大功能權限（空入口說明）。
- 專案：自建一筆 + 被分享一筆（owner ≠ 當前使用者）。
- 推薦：輸入可對到架構／成本／IaC 的短句與完全無關短句。
