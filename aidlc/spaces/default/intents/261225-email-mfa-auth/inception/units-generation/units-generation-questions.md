# Units Generation 訪談問題

> intent `261225-email-mfa-auth`｜深度 Standard
> 上游：`components.md`、`decisions.md`、`requirements.md`、`stories.md`
> 每題最後選項為 `X. Other (please specify)`。
> 因本 harness 每題最多 4 個選項，各題收斂為 A／B／C 與 X。

## 已定案、本站不重問

- 身分維持一塊 `IdentityAndSession`；第二因子完成後仍簽 Cloud-360 JWT；恢復碼由本系統保管；瀏覽器不直連 Supabase（領域設計 Q1–Q4＝A）。
- 信箱與外部識別記在 `users`；後端保存短效挑戰；舊帳號過渡期仍用本系統雜湊核對密碼（Q5、Q6、F1＝A）。
- 現行是模組化單體：一個 FastAPI 行程加一個 React 單頁，合併進 `ut` 後部署到自有 staging。
- walking skeleton 維持關閉。本站只定單元邊界與依賴，不決定先做哪一個（那是 Delivery Planning）。
- 領域設計審查留下的兩項意見已在核准時接受為風險，本站不重開。

本站只問怎麼把已核准的元件收成工作單元、單元之間怎麼接、以及部署是不是仍同一次。

## Q1. 這次的工作要拆成幾個單元？

元件有五個，但它們都在現有的同一個後端與同一個前端裡。這題決定單元邊界。

A. 一個單元，前後端一起改：登入狀態機、權限、登入卡、以 username 指人、大腦與協作連線門檻都在同一個單元
B. 兩個單元：後端身分、權限與連線門檻是一個單元；登入卡與等待核准是另一個單元，畫面依賴後端
C. 三個單元：身分與工作階段、登入畫面、以及 username 協作與連線門檻
X. Other (please specify)

[Answer]: A. 一個單元，前後端一起改：登入狀態機、權限、登入卡、以 username 指人、大腦與協作連線門檻都在同一個單元

## Q2. 單元要多粗？

這題決定一個單元裡塞多少已核准的元件。

A. 粗：相關元件盡量放進同一個單元，少切檔
B. 中：畫面與後端可分開，但同一後端行程裡的身分、權限、連線仍可放在一起
C. 細：一個元件一個單元
X. Other (please specify)

[Answer]: A. 粗：相關元件盡量放進同一個單元，少切檔

## Q3. 沒有互相依賴的單元，要不要標成可以並行？

本站只畫依賴，不排施工順序。這題決定文件怎麼寫並行。

A. 只畫真正的依賴；沒有依賴的單元標成可以並行，施工先後留給 Delivery Planning
B. 即使沒有依賴，也寫成必須依序，避免兩處同時改登入
C. 不標並行，只列單元名稱
X. Other (please specify)

[Answer]: A. 只畫真正的依賴；沒有依賴的單元標成可以並行，施工先後留給 Delivery Planning

## Q4. 單元之間若有接縫，契約用什麼？

登入卡、業務 HTTP、大腦與協作連線，現行都走同一顆 Cloud-360 JWT。這題決定單元接縫。

A. 單元之間走現行 HTTP 與 WebSocket 契約；完整登入仍認 Cloud-360 JWT；不另開新的行程間協定
B. 另寫一份只給單元之間用的內部事件，畫面不直接呼叫身分 HTTP
C. 若只留一個單元，就沒有單元間契約，接縫仍是對外的登入與連線契約
X. Other (please specify)

[Answer]: A. 單元之間走現行 HTTP 與 WebSocket 契約；完整登入仍認 Cloud-360 JWT；不另開新的行程間協定

## Q5. 部署還是不是同一次？

現行合併進 `ut` 後，自有 staging 一次拉起前後端。這題決定單元是不是各自部署。

A. 仍嵌在現有應用裡，同一次部署；不另開服務
B. 身分後端獨立部署，前端與其餘後端另一次部署
C. 每個單元各自部署成獨立服務
X. Other (please specify)

[Answer]: A. 仍嵌在現有應用裡，同一次部署；不另開服務

