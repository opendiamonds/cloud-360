# 擴展設計

來源：`performance-requirements`、`security-requirements`、`scalability-requirements`、`reliability-requirements`、`observability-requirements`、`tech-stack-decisions`、`functional-spec`、`contract-summary`。

## 容量

維持單一應用行程與既有資料庫。同時進行的登入或探測不超過 20 個，使用者列不超過 2000 時，仍要守住本機核對的時間目標（NFR8.6）。

## 並行

同一正規化信箱同時註冊，靠唯一約束只留一筆（NFR8.7）。同一帳號新挑戰作廢舊挑戰（NFR8.8）。同一枚恢復碼以使用時間寫入保證只成功一次（NFR8.9）。

## 不做

這次不做水平擴展、不分區、不加讀取複本。
