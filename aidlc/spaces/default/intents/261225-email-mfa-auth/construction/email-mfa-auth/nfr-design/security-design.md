# 安全設計

來源：`performance-requirements`、`security-requirements`、`scalability-requirements`、`reliability-requirements`、`observability-requirements`、`tech-stack-decisions`、`functional-spec`、`contract-summary`。

## 登入門檻

未完成 TOTP 或恢復碼前不發完整 JWT（NFR8.1）。挑戰 5 分鐘失效（NFR8.2）。切換當下記下最早可接受簽發時間；簽發時間早於該值的完整登入憑證一律拒絕，業務 HTTP、大腦與協作連線都套用同一檢查。切換後新發憑證仍維持現行 8 小時。

## 第二因子

TOTP 由外部身分服務核對。時窗設為前後各 1 步，一步 30 秒，使用該服務的受信任時鐘（NFR9.1）。本系統在挑戰上自行累計失敗次數，滿 5 次作廢挑戰（NFR8.5）。若外部服務自己的失敗計數先到上限，該次核對仍失敗，本系統同樣拒絕。恢復碼由本系統核對，不走外部 TOTP。

## 秘密與保存

外部網址與金鑰只從執行環境讀取（NFR7.1、NFR7.2）。密碼、恢復碼與連結憑證不明文入庫（NFR7.3）。恢復碼 10 枚，每枚至少 80 位元亂數，以現行密碼雜湊方式加鹽保存。瀏覽器不持有管理金鑰（NFR7.4）。回呼列入允許清單，staging 走 HTTPS（NFR7.5）。

## 次數與稽核

登入失敗的來源取反向代理後的可信客戶端位址，加上正規化識別字（NFR8.5）。重設即使被上限擋住，對外仍不揭露信箱是否存在。NFR7.6 列的事件都寫入稽核，日誌不含秘密。

## 測試

認證端點用 TestClient（NFR1.1）。寄信在 CI stub（NFR2.1）。登入 e2e 斷言信箱欄與完成第二因子後已登入（NFR3.1）。不擴大 PBT 清單（NFR4.1）。挑戰不放 Redis（NFR5.1）。測試案例管理仍要做完（NFR6.1）。
