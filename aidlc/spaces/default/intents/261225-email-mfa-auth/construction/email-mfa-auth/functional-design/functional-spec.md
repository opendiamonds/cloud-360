# 功能規格

單元 `email-mfa-auth`。行為以本檔的流程與狀態為準。實體形狀以 `entities.md` 為準。判斷以 `rules.md` 為準。

## 來源

本規格承接 `unit-of-work`、`unit-of-work-story-map`、`requirements`、`components` 與 `contract-summary`。

作答：挑戰 5 分鐘；TOTP 前後各 1 步；重設連結落在 `/login` 同一張卡；登入、第二因子與寄信都設次數上限；上線當下所有舊完整登入憑證失效。

## 流程

### 密碼註冊

1. 畫面同時收 username、信箱、密碼、確認密碼與申請角色（BR1.1）。
2. 信箱正規化後若已被使用，拒絕並指出信箱已被使用（BR1.2）。
3. 通過後建立 PendingSignup，寄驗證信。成功則 `next=verify_email`，沒有完整登入（BR1.3、BR9.1）。
4. 寄信失敗顯示失敗並可再試（BR1.5）。同一信箱同一用途受 BR10.1 上限。
5. 寫入 `signup_requested`（BR10.2）。瀏覽器不直連外部身分服務（BR10.3）。

### 驗證信箱

1. 使用者從信箱打開連結。憑證 24 小時內有效，用過或過期拒絕。
2. 驗證完成後建立 `authorization_status=pending` 的 User，刪除 PendingSignup（BR1.3、BR1.4）。
3. 此時仍須第二因子，不能取得完整業務登入。
4. 寫入 `email_verified`。

### 信箱加密碼登入

1. 登入頁有信箱欄與密碼欄（BR2.1）。密碼長度沿用現行 6–30。
2. 失敗對外維持「帳號或密碼錯誤」等級（BR2.3）。失敗次數受 BR10.1。
3. 成功且帳號不適用本機豁免時，建立 5 分鐘挑戰（BR2.2、BR3.6）。同一帳號舊挑戰作廢（BR10.4）。
4. 已啟用第二因子則 `next=challenge`；尚未綁定則 `next=enroll`。
5. 停用帳號即使後續第二因子正確也不得進入（BR2.4）。

### Google 登入

1. 登入頁同時有 Google 入口（BR2.1）。開始與回呼都經本系統轉送（BR10.3）。
2. 取消或未完成時明示未完成 Google 登入（BR5.4）。
3. 已對應本系統帳號：不要求本系統密碼，進入第二因子（BR2.2）。
4. 尚無對應帳號：`next=complete_username`，補上合規 username（BR5.1）。Google 信箱視為已驗證（BR5.2）。新帳號仍為 pending，進入產品前仍須第二因子（BR5.3）。
5. 外部身分對不到唯一本系統使用者時拒絕，不開匿名工作階段（BR9.2）。
6. Google 新帳號要不要收申請角色仍是已接受的產品缺口，本規格不補選擇。

### 舊帳號 username 登入與綁定

1. 尚無已驗證信箱的帳號仍看得到 username 欄（BR2.1、BR4.1）。密碼由本系統現行雜湊核對。
2. 成功後進入三步綁定，不發完整業務登入（BR4.2）：綁定尚未被使用的信箱、完成驗證、綁定驗證器並保存恢復碼。
3. 綁定信箱適用同一正規化與唯一規則（BR4.3）。
4. 綁定完成後，登入不再接受該帳號的 username（BR2.5），密碼改由外部身分核對（BR4.4）。
5. 寫入 `legacy_email_bound`。

### 綁定驗證器與恢復碼

1. 開始綁定時給出可安裝驗證器的資料，此時尚未啟用（BR3.4）。
2. 一次成功的六位數確認後，`mfa_enabled` 才為 true，並只在該次列出 10 枚恢復碼（BR7.1）。
3. 未勾選已保存不得繼續。確認失敗留在本步。
4. Google 新帳號同樣走這段，除非適用本機豁免（BR5.3、BR3.3）。

### 第二因子挑戰

1. 提交六位數或一枚未使用恢復碼（BR3.1、BR3.2）。
2. TOTP 使用受信任時鐘，接受前後各 1 步，一步 30 秒（BR3.5）。
3. 錯誤或過期留在同一未逾時挑戰，可重試。同一挑戰錯 5 次則作廢（BR3.5、BR10.1）。
4. 恢復碼成功則該枚立即失效（BR7.2），寫入 `recovery_used`。
5. 挑戰超過 5 分鐘須重新登入（BR3.6）。
6. 成功且帳號啟用、非停用後，`next=session` 並發完整登入憑證，`sub` 為 username（BR9.1）。pending 仍可完整登入，但業務權限不成立，前端進等待核准。

### 忘記密碼

1. 從登入卡進入。提交任意信箱，對外同一句說明（BR6.3）。
2. 只有已綁定且已驗證的信箱會真的寄出重設信（BR6.1）。連結打開 `/login` 同一張卡，憑證 1 小時有效。
3. 未綁定舊帳號不得靠這條完成重設。
4. 重設只換密碼，不解除第二因子（BR6.2）。
5. 寄信受 BR10.1。對外仍不揭露信箱是否存在。

### 完整登入後

1. `/me` 必須仍有 username、role、authorization_status、permissions，並另有 email、mfa_enabled（BR8.2）。
2. 側欄、分享、成員、管理仍用 username（BR8.1）。
3. 業務 HTTP、大腦連線與協作連線只接受完整登入憑證（BR3.1）。大腦維持子協定帶憑證，協作維持查詢字串帶憑證。
4. 本機豁免只適用 BR3.3 的 bootstrap 與 demo 帳號。

### 上線切換

1. 切換當下，所有切換前發出的完整登入憑證失效（BR9.3）。
2. 所有人重新登入並完成第二因子。之後新發憑證仍維持現行 8 小時。

## 狀態

User：`unbound`（舊帳號尚無已驗證信箱）→ `email_bound` → `mfa_enabled`。新註冊在驗證後直接是 pending 的 `email_bound`。`mfa_enabled` 為 false 時不得發出完整業務登入，本機豁免除外。`is_active=false` 拒絕進入。`authorization_status` 仍走 pending／approved／rejected。

PendingSignup：`awaiting_email` → 驗證成功後消失並變成 User；過期後不可再用。

AuthChallenge：`open` → `completed` 或 `expired` 或 `superseded` 或 `locked`（錯滿 5 次）。只有 `open` 可提交第二因子。

RecoveryCode：`unused` → `used`。`used` 不得再用。

EmailLink：`open` → `consumed` 或 `expired`。

```mermaid
stateDiagram-v2
  [*] --> unbound
  unbound --> email_bound: 信箱驗證完成
  email_bound --> mfa_enabled: 一次成功綁定
  mfa_enabled --> mfa_enabled: 每次登入再挑戰
```

文字說明：舊帳號從尚未綁定信箱，到信箱已驗證，再到第二因子已啟用。啟用後每次登入仍要挑戰。

```mermaid
stateDiagram-v2
  [*] --> open
  open --> completed: 第二因子成功
  open --> expired: 超過 5 分鐘
  open --> locked: 錯滿 5 次
  open --> superseded: 同一帳號開出新挑戰
```

文字說明：挑戰只有進行中可提交。完成、逾時、鎖住或被新挑戰取代後，都要重新登入。

## 實體關係

```mermaid
flowchart LR
  PendingSignup --> User
  User --> AuthChallenge
  User --> RecoveryCode
  User --> RoleAuthorizationRequest
  User --> ProjectMember
  User --> EmailLink
  AuthChallenge --> AttemptWindow
```

文字說明：驗證完成後 PendingSignup 變成 User。User 擁有挑戰、恢復碼與授權申請。成員列指向 User。驗證與重設連結對應信箱。次數窗約束挑戰與寄信。RolePermission 是全域旗標，不屬於單一使用者。

## 規則摘要

判斷細節在 `rules.md`。註冊與驗證是 BR1。登入第一因子是 BR2。第二因子是 BR3。舊帳號過渡是 BR4。Google 是 BR5。重設是 BR6。恢復碼是 BR7。username 顯示是 BR8。憑證與對應是 BR9。次數上限、稽核、轉送與挑戰取代是 BR10。

## 角落處置

- 空白信箱或只含空白：正規化後當無效輸入，指出該欄。
- 大小寫不同的同一信箱：視為同一個。
- 挑戰剛好滿 5 分鐘：拒絕，須重新登入。
- TOTP 剛好落在前後第 1 步邊界：接受；再往外一步拒絕。
- 寄信服務暫時失敗：顯示失敗，不假裝已寄出。
- 同一註冊連按兩次：不得建立兩個 PendingSignup 或兩個 User。
- 兩個分頁同時挑戰：只承認最新挑戰。
- 驗證信或重設連結已用過：拒絕。
- 恢復碼清單必須一次列完。
- 日誌與錯誤原文不含密碼、六位數、恢復碼或完整信箱。

## 安全處置

- 身分與權限：未完成第二因子不能打業務或升級連線。停用、pending 與 RBAC 仍在完整登入後套用。本輪沒有管理員重設他人第二因子。
- 加密與密鑰：密碼、恢復碼與連結憑證只保存雜湊。外部金鑰不進版控、不給瀏覽器。
- 網路暴露：外連只從後端出去。回呼網址須在允許清單。
- 稽核：BR10.2 列的事件要留下，且不含秘密。
