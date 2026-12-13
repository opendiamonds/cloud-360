# Integration Test Instructions — 261213-brain-entry-ux

## 策略說明

Test Strategy 為 **Minimal**；本檔記載 bugfix 範圍內、跨層邊界的整合驗證（閘道＋WS 契約＋Playwright），不另開新框架。

上游：`code-generation/unit-test-instructions.md`、`code-summary.md`。

## 後端邊界

```bash
cd backend && .venv/bin/python -m unittest \
  tests.test_brain_entry_recommend \
  tests.test_hierarchy_shared_project \
  tests.test_brain_gateway_turn \
  tests.test_ws_contract \
  tests.test_dump_ws_contract \
  -v
```

涵蓋：推薦純函式／PBT、NavDrift、閘道 recommend／capability 交辦、共享專案 hierarchy、WS 契約。

全量回歸：

```bash
cd backend && .venv/bin/python -m unittest discover -s tests -v
```

## 前端 e2e（攔截層）

```bash
cd frontend && npx vite build && npx vite preview --port 8090 --strictPort &
cd frontend && BASE_URL=http://localhost:8090 npx playwright test \
  tests/e2e/brain-entry-ux.spec.ts \
  tests/e2e/entry-page.spec.ts \
  tests/e2e/object-picker.spec.ts \
  tests/e2e/project-access.spec.ts \
  tests/e2e/a11y.spec.ts \
  --project=chromium
```

## 預期

- 單元範圍後端：全過
- discover：全過
- Playwright 上列檔案：全過
- `iac-workspace`／`regression` 需真實登入，不在本階段攔截層義務內
