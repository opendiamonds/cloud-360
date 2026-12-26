# 可觀測性設計

來源：`performance-requirements`、`security-requirements`、`scalability-requirements`、`reliability-requirements`、`observability-requirements`、`tech-stack-decisions`、`functional-spec`、`contract-summary`。

## 紀錄

稽核事件可依動作與時間讀回（NFR7.7）。成功與失敗分開記（NFR7.8）。沿用既有應用日誌，不新增儀表板或獨立告警產品。

## 遮罩

日誌與錯誤原文不含密碼、TOTP、恢復碼、重設密鑰或完整信箱。挑戰識別不當業務憑證，也不寫進給前端的完整登入狀態。

## 不做

不另設門檻告警。協作連線查詢字串可能進存取日誌，維持現行已知限制。
