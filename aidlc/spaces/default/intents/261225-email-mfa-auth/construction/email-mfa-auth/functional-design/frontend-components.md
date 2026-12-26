# 畫面元件

單元 `email-mfa-auth`。畫面沿用現行 `/login` 單欄卡片。側欄、分享、成員、管理頁只遵守顯示仍是 username，不重畫那些頁。來源含 `requirements`、`contract-summary` 與 `unit-of-work-story-map`。

## 階層

- LoginCard
  - SignInForm
  - RegisterForm
  - VerifyEmailNotice
  - GoogleCompleteUsername
  - MfaChallenge
  - MfaEnroll
  - RecoveryCodes
  - LegacyBindWizard
  - ForgotPassword
  - ResetPassword
- WaitingApproval（沿用現行 `/waiting-approval`）
- AppShell 顯示名（只讀 username）

## LoginCard

同一張卡依後端 `next` 切換步驟。載入時主按鈕不可重送。錯誤用文字，不只靠顏色。每個主要步驟都有預設、載入、錯誤。鍵盤可完成。未保存的輸入在步驟內錯誤時保留。

## SignInForm

預設顯示信箱、密碼、Google、登入。底部有忘記密碼、舊帳號改用 username、前往註冊。username 欄預設收合，只服務尚未綁定的舊帳號。信箱路徑失敗維持「帳號或密碼錯誤」等級。Google 取消顯示「未完成 Google 登入」。超過次數上限顯示稍後再試。

對應：`POST /api/auth/login`、`GET /api/auth/google/start`。

## RegisterForm

收集 username、信箱、密碼、確認密碼、申請角色。欄位錯誤寫在該欄下方。信箱已被使用時指出信箱已被使用。

對應：`POST /api/auth/register`。成功後切到 VerifyEmailNotice。

## VerifyEmailNotice

顯示請至信箱點驗證連結。驗證完成前不能登入。寄信失敗改為失敗說明與可再試。可返回登入。

驗證連結由後端 `GET /api/auth/verify-email` 處理後回到登入卡。

## GoogleCompleteUsername

Google 首次成功後補 username。申請角色欄預留，是否必填仍是已接受缺口。未補完離開時，下次 Google 登入回到本步。

對應：`POST /api/auth/google/complete-username`。

## MfaChallenge

顯示六位數輸入、確認、改用恢復碼、返回重新登入。錯誤顯示「驗證碼不正確或已過期」，留在本步。逾時回到 SignInForm。恢復碼模式改為單行輸入一枚碼。

對應：`POST /api/auth/mfa/challenge`。挑戰識別只放在這段流程，不得拿去打業務。

## MfaEnroll

說明安裝驗證器，顯示可掃描圖樣與可複製密鑰，再收六位數確認。確認失敗留在本步。

對應：`POST /api/auth/mfa/enroll`、`POST /api/auth/mfa/enroll/confirm`。

## RecoveryCodes

一次列出全部 10 枚恢復碼。勾選「我已保存這些恢復碼」後才能繼續。未勾選時繼續按鈕不可用。離開本步後不再顯示原文。

## LegacyBindWizard

頂部顯示「步驟 n／3」：綁定信箱、等待驗證信、綁定驗證器與保存恢復碼。可返回上一步看已填信箱。驗證信步驟不可跳過。

對應：`POST /api/auth/legacy/bind`，其後接驗證與 MfaEnroll。

## ForgotPassword

同一張卡改為信箱欄與送出。送出後不論信箱是否存在，都顯示相同「若此信箱已註冊，你會收到重設說明」。

對應：`POST /api/auth/password/forgot`。

## ResetPassword

重設信連結打開 `/login`，卡片改為新密碼與確認密碼。憑證無效或過期顯示失敗並可回登入。成功後回 SignInForm，並說明下次登入仍須第二因子。

對應：`POST /api/auth/password/reset`。

## WaitingApproval

完整登入後若為 pending，進入現行等待核准頁。

## AppShell 顯示名

側欄顯示 `/me` 的 username，不是信箱。分享、成員、管理仍以 username 指定對象。

對應：`GET /api/auth/me`。未完整登入不得把使用者當成已進入產品。

## 與 next 的對應

| next | 畫面 |
|---|---|
| verify_email | VerifyEmailNotice |
| challenge | MfaChallenge |
| enroll | MfaEnroll，成功後 RecoveryCodes |
| bind_legacy | LegacyBindWizard |
| complete_username | GoogleCompleteUsername |
| session | pending 則 WaitingApproval，否則進入產品 |
