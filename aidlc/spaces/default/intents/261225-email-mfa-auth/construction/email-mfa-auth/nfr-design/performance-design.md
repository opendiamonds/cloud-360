# 效能設計

來源：`performance-requirements`、`security-requirements`、`scalability-requirements`、`reliability-requirements`、`observability-requirements`、`tech-stack-decisions`、`functional-spec`、`contract-summary`。

## 預算

本機核對挑戰、恢復碼、`/me` 與拒絕未完成第二因子，走既有應用行程與資料庫，目標 p95 不超過 300 毫秒（NFR8.3）。需轉送外部身分或寄信的路徑，目標 p95 不超過 3 秒；外部呼叫 5 秒未回即失敗（NFR8.4、NFR8.14）。

## 作法

不加快取層。挑戰、次數窗與使用者列都讀寫既有 PostgreSQL。登入卡每一步有預設、載入、錯誤三種文字（NFR3.2）。拒絕用文字（NFR3.3）。主要步驟可用鍵盤完成（NFR3.4）。

## 不做

這次不加 CDN、不加獨立登入服務、不為登入路徑加讀取複本。
