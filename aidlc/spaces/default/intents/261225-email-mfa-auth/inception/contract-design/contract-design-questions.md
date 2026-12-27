# Contract Design 訪談問題

> intent `261225-email-mfa-auth`｜深度 Standard
> 上游：`unit-of-work.md`、`unit-of-work-dependency.md`、`components.md`、`requirements.md`
> 每題最後選項為 `X. Other (please specify)`。
> 因本 harness 每題最多 4 個選項，各題收斂為 A／B／C 與 X。

## 已定案、本站不重問

- 只有一個單元 `email-mfa-auth`，沒有單元之間的邊界（Units Generation）。
- 瀏覽器不直連 Supabase；完整登入仍認 Cloud-360 JWT，`sub` 仍為 username（領域設計）。
- 第一因子通過後進入第二因子；未完成前不得發完整登入狀態（需求）。
- `/me` 不得拿掉 `username`、`role`、`authorization_status`、`permissions`（FR10.3）。OQ4（是否另回傳信箱）留給本站。
- 產品行為、元件邊界、單元切法不重問。Google 新帳號申請角色仍是已接受的缺口。

本站只問對外契約：哪些操作要寫進契約、機制、擁有者、版本、失敗行為，以及 `/me` 與登入回應的欄位。

## Q1. 瀏覽器與連線呼叫的登入操作，要不要寫成契約？

只有一個單元，沒有單元之間的邊界。登入、註冊、第二因子、`/me`、大腦與協作連線仍由瀏覽器呼叫本系統。

A. 要。把這次會改到的登入、挑戰、綁定、重設、`/me`，以及大腦與協作連線的登入門檻，寫成這個單元對瀏覽器的契約
B. 只寫 HTTP 登入與 `/me`，連線門檻沿用現行、不另寫
C. 不要。前後端在同一個單元裡，這次不另寫契約
X. Other (please specify)

[Answer]: A. 要。把這次會改到的登入、挑戰、綁定、重設、`/me`，以及大腦與協作連線的登入門檻，寫成這個單元對瀏覽器的契約

## Q2. 這些對外操作走哪一種機制？

現行登入是 HTTP JSON；大腦連線用子協定帶 JWT；協作連線用查詢字串帶 JWT。

A. 維持現行：登入相關走 HTTP JSON；大腦連線維持子協定帶完整 JWT；協作連線維持查詢字串帶完整 JWT。挑戰狀態不得當成業務 Bearer
B. 大腦與協作都改成與 HTTP 相同的 Authorization 標頭
C. 登入改走瀏覽器直連 Supabase，本系統只收完成後的結果（這會推翻已核准的後端轉送）
X. Other (please specify)

[Answer]: A. 維持現行：登入相關走 HTTP JSON；大腦連線維持子協定帶完整 JWT；協作連線維持查詢字串帶完整 JWT。挑戰狀態不得當成業務 Bearer

## Q3. 這些契約由誰擁有？

A. 單元 `email-mfa-auth` 擁有這次改到的登入、挑戰、`/me` 與連線門檻契約
B. 前端擁有畫面契約，後端只實作、不寫規格
C. 不指定擁有者，實作時再對
X. Other (please specify)

[Answer]: A. 單元 `email-mfa-auth` 擁有這次改到的登入、挑戰、`/me` 與連線門檻契約

## Q4. 既有登入路徑要怎麼改才不算悄悄破壞？

現行 `POST /api/auth/login` 與 `register` 成功即回完整 `access_token`。這次第一因子通過後還不能發完整登入。

A. 保留既有路徑名稱；成功回應改成「下一步」（挑戰、綁定或完整登入）。呼叫端必須看下一步，不能再假設一定有完整 token。新增的挑戰與綁定路徑另開
B. 舊的 login／register 維持原回應，另開一組新路徑給信箱與第二因子
C. 直接改舊路徑且不寫下一步欄位，讓舊客戶端自行失敗
X. Other (please specify)

[Answer]: A. 保留既有路徑名稱；成功回應改成「下一步」（挑戰、綁定或完整登入）。呼叫端必須看下一步，不能再假設一定有完整 token。新增的挑戰與綁定路徑另開


## Q5. 登入邊界失敗時，契約怎麼寫？

A. 帳號或密碼錯誤維持現行模糊失敗；只過第一因子呼叫業務或連線回拒絕；挑戰逾時須重新登入；錯誤 TOTP 可在同一挑戰重試；重設請求不揭露信箱是否存在。這些操作不自動重試
B. 失敗一律回同一句錯誤，不區分逾時、第二因子錯誤與未登入
C. 客戶端對登入與挑戰自動重試三次
X. Other (please specify)

[Answer]: A. 帳號或密碼錯誤維持現行模糊失敗；只過第一因子呼叫業務或連線回拒絕；挑戰逾時須重新登入；錯誤 TOTP 可在同一挑戰重試；重設請求不揭露信箱是否存在。這些操作不自動重試

## Q6. `/me` 與完整登入回應要不要多回信箱與第二因子狀態？

FR10.3 鎖定不得拿掉 `username`。OQ4 問是否另回傳信箱與 MFA 狀態。

A. `/me` 維持既有四欄，不新增信箱與第二因子狀態。畫面若需要，另開已登入探測以外的路徑
B. `/me` 在既有四欄之外另回傳 `email` 與 `mfa_enabled`，仍保留 `username`
C. `/me` 改以信箱取代 `username` 當顯示名（這會推翻已核准的對外仍用 username）
X. Other (please specify)

[Answer]: B. `/me` 在既有四欄之外另回傳 `email` 與 `mfa_enabled`，仍保留 `username`

