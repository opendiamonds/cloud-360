# 工作單元

上游：`components.md`、`decisions.md`、`requirements.md`、`stories.md`。
作答：Units Generation Q1–Q5 皆為 A，計畫已核准。一個單元，前後端一起改，仍嵌在現有應用裡同一次部署。

本站只定單元與依賴，不排施工順序。施工先後留給 Delivery Planning。

| Unit ID | Directory | Name |
|---|---|---|
| U1 | u1-email-mfa-auth | `email-mfa-auth` |

## U1 email-mfa-auth

這個單元改現有的後端與前端。它包含 `components.md` 的五個元件：IdentityAndSession、Authorization、LoginSurface、CollaborationDirectory、BrainAndCollabAccess。

- 目錄：`u1-email-mfa-auth`
- 部署：嵌在現有的應用程式裡，不另開服務。合併進 `ut` 後仍同一次部署到自有 staging。
- 複雜度：L
- 種類：不標。它同時有後端行為與畫面，標成單一種類會漏掉其中一邊的設計產物。

負責內容：

- 信箱註冊、驗證、Google 登入、舊帳號綁定、密碼重設。
- 第一因子通過後的短效挑戰、TOTP 綁定與挑戰、本系統自管的恢復碼。
- 第二因子完成後簽發現行格式的 Cloud-360 JWT；業務 HTTP、大腦與協作連線只接受這顆完整登入憑證。
- 登入卡上的註冊、兩條登入路、第二因子、舊帳號三步綁定、忘記密碼與等待核准入口。
- 分享、成員、管理與側欄繼續用 `username` 指人與顯示。
- 完整登入後才套用既有角色權限、pending 與停用。

約束來自 `decisions.md`：身分維持一塊；瀏覽器不直連 Supabase；過渡期舊帳號仍用本系統雜湊核對密碼；挑戰放 PostgreSQL。領域設計核准時接受的兩項審查意見（挑戰作廢、權限與身分互依的程式邊界）不在本站重開。

實作時須同步 `schema_rbac.sql` 與 `DEPLOY.md`（若改資料表或部署必知 seed），並把新環境變數寫進對應範本。CI 與單元測試 stub 寄信埠。新或改的認證 HTTP 端點須有 TestClient。
