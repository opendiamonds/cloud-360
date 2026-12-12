# 程式摘要

單元 `project-access`。沿用既有登入與 `/api/hierarchy`，沒有新的對外入口。

## 改了什麼

- 新增全域角色 `Project_Owner`。可編輯角色仍可建立與編輯。平台管理員看得到全部專案，不能建立、不能編輯，仍可刪除。
- 我的專案與共享專案依建立者與分享分開。平台管理員的兩個清單可同時含同一專案。
- 分享不改變對方角色。同一人只留一筆。收回後下一筆請求生效。
- 刪除只限建立者與平台管理員。系統、成員與分享同一筆移除。架構圖只解除掛載。
- 建立、拒絕平台管理員的寫入、分享、收回、刪除留下稽核，不含密碼或雲端憑證。
- 對話按鈕對應側欄目前看得到的功能。

## 測試

授權與 HTTP：`backend/` 底下 `python -m unittest tests.test_project_access_roles tests.test_project_access_http`，15 則通過。實際執行用既有 `.venv` 的 Python，因為系統 `python` 沒有這個環境的套件。

畫面：`frontend/` 底下 `npx playwright test tests/e2e/project-access.spec.ts`，7 則通過。位址是已在跑的 `http://127.0.0.1:5174`。

## 與計畫的差

步驟 1 到 13 依計畫完成。步驟 14 的追溯寫在 `traceability.json`。沒有新增執行依賴，也沒有改架構圖幾何測試。
