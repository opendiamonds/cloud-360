# 邏輯元件

來源：`performance-requirements`、`security-requirements`、`scalability-requirements`、`reliability-requirements`、`observability-requirements`、`tech-stack-decisions`、`functional-spec`、`contract-summary`。

## 元件

| 元件 | 責任 | 失敗域 |
|---|---|---|
| LoginSurface | 登入卡步驟 | 只影響畫面，不持有金鑰 |
| IdentityAndSession | 註冊、登入、挑戰、恢復碼、完整 JWT、次數窗 | 這塊失敗則不能登入；業務在未完整登入時本就拒絕 |
| Authorization | 完整登入後的角色權限 | 不參與第二因子 |
| CollaborationDirectory | 仍用 username 指人 | 不核對密碼 |
| BrainAndCollabAccess | 連線只接受完整 JWT | 未完成第二因子拒絕升級 |
| PostgreSQL | 使用者、挑戰、恢復碼、次數窗、稽核 | 不可用則登入失敗 |
| 外部身分與郵件 | 註冊、Google、驗證、重設、TOTP、寄信 | 逾時則該步失敗，不發完整登入 |
| Google | Google 登入來源 | 取消則明示未完成 |

## 邊界

瀏覽器只跟 LoginSurface 與本系統 HTTP 說話。外連只從 IdentityAndSession 出去。Redis 仍只服務大腦工作階段，不放登入挑戰。
