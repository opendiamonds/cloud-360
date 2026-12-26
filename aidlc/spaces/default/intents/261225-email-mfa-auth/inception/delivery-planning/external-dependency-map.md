# 外部依賴對照

上游：`requirements.md`、`components.md`、`contract-summary.md`、`team-practices.md`。
作答：Q5＝A。
**Bolt** 是一次 Construction 建置切片，結束時要有可驗證的完成定義，並交出能跑的結果。本表對到唯一的 B1。

## 結論

有外部依賴。Supabase Auth、Google 登入用戶端、寄信與 staging 回呼網域都在本倉庫之外。沒備妥時，Construction 先用測試替身；真實寄信與 Google 留到手動與 staging 驗證。這不取消 `requirements.md` 對 staging 真實寄出的要求。

開立付費方案、升級方案，或讓用量超出免費額度，都要先問過使用者。本表不預先開通任何付費服務。

| 項目 | 擁有者 | 前置期 | 擋住哪個 Bolt | 若延誤 |
|---|---|---|---|---|
| Supabase 專案與 Auth 設定 | 環境負責人 | 開工前可開始準備；合入前須能在 staging 使用 | 不擋 B1 用替身建置；擋 staging 真實登入驗收 | 建置繼續用替身；staging 驗收延後 |
| Google OAuth 用戶端與回呼允許清單 | 環境負責人 | 同上 | 不擋信箱加密碼路徑的替身建置；擋 Google 真實登入驗收 | Google 路徑以替身測轉送；真實回呼延後 |
| 寄信（驗證信、重設信） | 環境負責人；實作上經 Supabase 流程 | 本機須有可驗證寄出或寄失敗的方式 | 不擋 CI stub；擋「真實信箱收得到」的手動與 staging 驗收 | CI 維持 stub；手動案延後 |
| staging 回呼網域與 HTTPS | 既有 staging 環境負責人 | 沿用 `cloud360.danniel.cc` 與既有隧道 | 擋 Google 回呼與驗證信落點的對外驗證 | 本機與替身繼續；對外驗收延後 |
| 秘密與設定 | 環境負責人；值不進版控 | 非 local 缺漏必要鍵時啟動失敗 | 擋非本機啟動 | 本機可用範本與替身；金鑰不寫進程式庫 |

## 費用

| 項目 | 可能產生費用的時機 | 處置 |
|---|---|---|
| Supabase | 超出免費額度，或改用付費方案 | 先問使用者再升級或加購 |
| Google Cloud／OAuth 相關帳務 | 若專案或配額需要付費方案 | 先問使用者 |
| 寄信供應商 | 超出免費寄送量，或改用付費寄信 | 先問使用者 |

## 內部門控（非外部，記此對照）

| 門控 | 記於 |
|---|---|
| 未完成第二因子不得發完整 JWT | `bolt-plan.md` B1 完成定義 |
| 舊帳號綁定前仍可用 `username` | `bolt-plan.md` B1 完成定義 |
| CI stub 寄信、真實寄信走手動與 TCMS | `team-practices.md`、`requirements.md` |
| 新環境變數寫進範本 | `requirements.md` NFR11 |
