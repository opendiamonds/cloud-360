# 可靠性設計

來源：`performance-requirements`、`security-requirements`、`scalability-requirements`、`reliability-requirements`、`observability-requirements`、`tech-stack-decisions`、`functional-spec`、`contract-summary`。

## 一致性

驗證完成前不建立可登入的 pending 帳號（NFR8.10）。綁定確認失敗則仍未啟用第二因子（NFR8.11）。結構或部署必知變更同步 `schema_rbac.sql`、`DEPLOY.md`，必要時同步 `LOCAL-DEV.md`（NFR10.1）。環境變數寫進範本，不把本機值寫進部署設定（NFR11.1）。

## 外部失敗

寄信失敗顯示失敗並可再試（NFR8.12、NFR2.2）。外部身分對應失敗拒絕，不開匿名工作階段（NFR8.13）。外部呼叫 5 秒逾時，不自動重試（NFR8.14）。不加重試風暴；客戶端重新開始該步。

## 不做

不另訂全年可用率。行程或資料庫不可用時，登入失敗且不寫半筆帳號。
