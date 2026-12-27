# Infrastructure Design Questions

單元：`email-mfa-auth`。已核准且不再重開：不換語言與主資料庫、挑戰放 PostgreSQL、瀏覽器不直連外部身分、完整登入仍發 Cloud-360 JWT、staging 走自有主機與既有部署管線、production 不在範圍。

## Q1. 部署與計算模型

這次登入要不要換計算模型？

A. 沿用單一自有主機上的 Docker Compose；不新增計算模型、不另開登入行程
B. 新增獨立登入容器或無伺服器函式
C. 改成雲端供應商託管運算或多區部署

[Answer]: A

## Q2. 基礎設施增量

這次要新增哪些基礎設施？

A. 不新增容器；PostgreSQL 加表與欄；三個環境補環境變數；後端外連既有託管身分與流程郵件。付費方案先問再決定
B. 本機自架身分服務與寄信
C. 把挑戰與次數窗改放到 Redis，並新增快取服務

[Answer]: A

## Q3. 監控與告警

觀察怎麼做？

A. 沿用既有應用日誌、稽核事件與既有部署健康檢查；不新增儀表板或獨立告警產品
B. 新增 Prometheus 與 Grafana
C. 新增外部 APM

[Answer]: A

## Q4. CI/CD 與回滾

管線怎麼走？

A. 沿用現行 `ci.yml` 與 `deploy.yml`；CI 與單元測試 stub 寄信；staging 走既有部署與回滾
B. 改成 canary 或 blue-green
C. 另開第二條部署管線

[Answer]: A

## Q5. 秘密管理

外部金鑰放哪？

A. 只走既有環境範本、`render-env.sh` 與執行環境；不進版控、映像或日誌
B. 新增獨立 vault 產品
C. 寫進映像或前端

[Answer]: A

## Q6. 擴展與成本

容量與費用怎麼處理？

A. 維持單機、不做自動擴展；不在本站開通付費方案，額度不夠先問再決定
B. 先開自動擴展並升級付費方案
C. 加第二台備援主機

[Answer]: A
