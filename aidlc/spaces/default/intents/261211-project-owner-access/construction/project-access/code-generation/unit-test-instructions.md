# 本單元測試方式

## 執行

在第一個測試步驟之前，先確認這兩條命令可以啟動既有測試執行器。實作完成後，同一條命令改跑本單元的新檔。

授權與 HTTP，在 `backend/`：

```bash
python -m unittest tests.test_project_access_roles tests.test_project_access_http
```

畫面，在 `frontend/`：

```bash
npx playwright test tests/e2e/project-access.spec.ts
```

不要用未限定檔案的全專案命令代替這兩條。

## 範圍

標準策略。三個元件各 5 到 8 則：

- `tests.test_project_access_roles`：Project_Owner、可編輯角色、只能檢視的角色、平台管理員的允許與拒絕。
- `tests.test_project_access_http`：清單、分享、收回、刪除的狀態碼與回應形狀。看不到的專案不含內容。刪除失敗時資料還在。
- `tests/e2e/project-access.spec.ts`：兩個清單、空狀態與失敗狀態、分享與刪除確認、對話按鈕。

既有測試保持可通過。這次不對 IaC 產生器、成本計算、agent routing 新增 property-based testing。

## 資料

測試帳號用既有測試建立方式。分享對象必須是已存在的帳號。不把密碼或雲端憑證寫進分享與稽核的斷言樣本。

## 覆蓋

團隊覆蓋目標維持既有宣稱。本單元以這三個檔的允許與拒絕、狀態碼與畫面文字為準，不另開全專案覆蓋率門檻。
