# 使用者故事

上游：`requirements.md`、`business-overview.md`、`component-inventory.md`、`team-practices.md`。
作答：Q2＝A（依工作流程）、Q3＝A（一個使用者目標一則）、Q4＝B 後以 F1＝A 收斂（需求寫成必須的行為皆 Must Have）、Q5＝A、Q6＝A、F2＝A。

全部下列故事為 Must Have。本輪不做的項目見文末 Won't Have。

管理員核准／拒絕沿用現行，不另寫故事（Q5＝A）。

---

## US1 註冊與驗證

### US1.1 以信箱註冊並在驗證後進入等待核准

身為一般登入者，我想用尚未被使用的信箱、自訂 `username`、密碼與申請角色完成註冊，並在信箱驗證後進入等待核准，以便帳號能被管理員依現行流程審核。

優先序：Must Have

相依：無

追溯：FR1、FR1.1、FR1.2、FR1.3、FR1.4、FR10.2

INVEST：註冊到 pending 是同一目標；驗證信是此目標的步驟，不另拆。

驗收：

- AC1.1.1 Given 登入頁，When 一般登入者開啟註冊，Then 畫面同時出現 `username`、信箱、密碼與申請角色欄。
- AC1.1.2 Given 信箱尚未被任何帳號使用，且 `username` 長度 3–20、只含英文數字底線，When 送出註冊，Then 系統寄出驗證信，且在信箱驗證完成前，不能進入業務功能，也不能取得可呼叫業務 HTTP 或大腦／collab WS 的完整登入狀態。
- AC1.1.3 Given 已有帳號使用同一正規化信箱（去首尾空白並轉小寫），When 以該信箱再註冊，Then 註冊被拒絕，錯誤指出信箱已被使用，且不會建立第二筆帳號。
- AC1.1.4 Given 信箱已完成驗證，When 查看帳號狀態，Then `authorization_status` 為 pending、業務權限不成立，前端進入等待核准頁。
- AC1.1.5 Given staging 環境完成註冊，When 查收驗證信，Then 真實信箱收得到驗證信；本機可用真實信箱或供應商開發收件方式確認有寄出或寄失敗。

### US1.2 以 Google 第一次登入並補上 username 後進入等待核准

身為一般登入者，我想用 Google 第一次進入系統並補上自訂 `username`，以便不必再設本系統密碼，但仍走現行核准。

優先序：Must Have

相依：無

追溯：FR5、FR5.1、FR5.2、FR5.3、FR2.1、FR2.2

INVEST：只涵蓋「Google 新帳號開戶到 pending」；第二因子見 US3。

驗收：

- AC1.2.1 Given 登入頁，When 一般登入者查看登入方式，Then 同時看得到 Google 登入與信箱＋密碼登入。
- AC1.2.2 Given 此 Google 信箱在本系統尚無對應帳號，When Google 登入成功，Then 系統要求補上符合 US1.1 規則的自訂 `username`，且不要求本系統密碼。
- AC1.2.3 Given Google 已提供信箱，When 新帳號建立，Then 該信箱視為已驗證，不再寄本系統驗證信。
- AC1.2.4 Given Google 新帳號已補上 `username`，When 查看狀態，Then 帳號為 pending，須管理員核准後才能使用業務功能。

---

## US2 登入

### US2.1 以信箱與密碼登入後進入第二因子

身為一般登入者，我想用已綁定的信箱與密碼登入，以便在通過第二因子前不能使用業務功能。

優先序：Must Have

相依：US3.2

追溯：FR2、FR2.1、FR2.3、FR2.4、FR3.1、FR9.2、FR10.1、NFR3

INVEST：本則停在「第一因子通過、尚未完成第二因子」。

驗收：

- AC2.1.1 Given 登入頁，When 一般登入者要走密碼路徑，Then 看得到信箱欄與密碼欄；密碼長度沿用現行 6–30。
- AC2.1.2 Given 信箱與密碼正確且帳號已啟用第二因子，When 送出登入，Then 進入第二因子挑戰，此時仍不得呼叫業務 HTTP 或升級大腦／collab WS。
- AC2.1.3 Given 帳號不存在或密碼錯誤，When 送出登入，Then 對外訊息維持現行「帳號或密碼錯誤」等級，不指出是哪一種。
- AC2.1.4 Given 登入頁，When 以自動化開啟該頁，Then 可斷言出現信箱欄（`team-practices.md` 的登入 e2e 底線；第二因子若出現則同一案走完，見 US3.2）。

### US2.2 以 Google 登入後進入第二因子

身為一般登入者，我想用已對應本系統帳號的 Google 登入，以便不必輸入本系統密碼，但仍須完成第二因子。

優先序：Must Have

相依：US3.2

追溯：FR2.2、FR2.4、FR3.1、FR9.1、FR9.2

INVEST：與 US2.1 分開，因為第一因子不同。

驗收：

- AC2.2.1 Given 此 Google 信箱已對應本系統帳號且該帳號已啟用第二因子，When Google 登入成功，Then 進入第二因子挑戰，不要求本系統密碼。
- AC2.2.2 Given 使用者取消或未完成 Google 登入，When 回到登入頁，Then 明示未完成 Google 登入，且未進入產品。
- AC2.2.3 Given 只完成 Google 第一因子，When 嘗試進入業務畫面，Then 被拒絕。

### US2.3 停用或未完成第二因子的人進不了產品

身為一般登入者，我想在帳號被停用、或只通過第一因子時被擋在產品外，以便停用與第二因子規則不會被繞過。

優先序：Must Have

相依：US2.1、US2.2

追溯：FR2.5、FR3.1、FR9.2、FR9.3

INVEST：負向結果獨立可測。

驗收：

- AC2.3.1 Given 帳號 `is_active=false`，When 第一因子與第二因子都正確，Then 仍不得進入產品，行為對齊現行 403。
- AC2.3.2 Given 只通過第一因子，When 呼叫業務 HTTP 或大腦／collab WS，Then 被拒絕。
- AC2.3.3 Given 外部身分無法對到唯一的本系統使用者，When 嘗試進入，Then 被拒絕，且不會開出匿名業務工作階段。

### US2.4 既有未綁定帳號仍可用 username 登入一次以開始綁定

身為一般登入者，我想在帳號還只有 `username`、尚未綁定信箱時，仍用原本的 `username` 與密碼登入，以便接著完成綁定而不是被鎖在門外。

優先序：Must Have

相依：US4.1

追溯：FR4、FR4.1、FR10.1

INVEST：只涵蓋過渡期第一因子；綁定本身見 US4.1。

驗收：

- AC2.4.1 Given 既有帳號尚無已驗證信箱，When 開啟登入頁，Then 仍看得到 username 登入欄。
- AC2.4.2 Given 同上且 `username` 與密碼正確，When 送出登入，Then 進入強制綁定，而不是直接取得完整業務登入狀態。
- AC2.4.3 Given 帳號已完成信箱綁定，When 再用該帳號的 `username` 登入，Then 被拒絕，須改走信箱＋密碼或已對上的 Google。

---

## US3 第二因子

### US3.1 綁定驗證器並取得一次性恢復碼

身為一般登入者，我想在第一次需要第二因子時綁定驗證器 App，並拿到只展示一次的恢復碼，以便之後每次登入都能完成挑戰。

優先序：Must Have

相依：US1.1 或 US1.2 或 US2.4

追溯：FR3.4、FR5.4、FR7、FR7.1、FR7.4

INVEST：綁定成功與恢復碼展示是同一目標。

驗收：

- AC3.1.1 Given 帳號尚未完成第二因子綁定且該帳號不適用本機豁免，When 第一因子通過，Then 必須先完成驗證器綁定，並在綁定過程中成功驗證一次六位數 TOTP，該帳號才算已啟用第二因子。
- AC3.1.2 Given 綁定尚未完成一次成功驗證，When 嘗試進入產品，Then 不得視為已通過第二因子。
- AC3.1.3 Given 綁定完成，When 系統產生恢復碼，Then 只在該次向使用者展示一組一次性恢復碼。
- AC3.1.4 Given Google 新帳號，When 進入產品前，Then 同樣須完成綁定與挑戰，除非適用 US3.3。

### US3.2 每次登入都要完成 TOTP 或一枚未使用的恢復碼

身為一般登入者，我想在每次登入時輸入驗證器的六位數，或改用一枚尚未使用的恢復碼，以便未完成第二因子就不能使用業務功能。

優先序：Must Have

相依：US3.1、US2.1 或 US2.2

追溯：FR3、FR3.1、FR3.2、FR3.5、FR7.2、FR9.1、FR9.2、NFR3、NFR8

INVEST：登入挑戰是同一目標；錯誤可在同一挑戰內重試。

驗收：

- AC3.2.1 Given 帳號已啟用第二因子且不適用本機豁免，When 第一因子通過，Then 必須再完成 TOTP 或一枚未使用恢復碼，才發出完整登入狀態。
- AC3.2.2 Given 挑戰中輸入錯誤或過期的 TOTP，When 送出，Then 被拒絕，仍停在同一挑戰，可重試，且不必重做第一因子。
- AC3.2.3 Given 使用一枚尚未使用的恢復碼，When 挑戰成功，Then 效力等同一次成功的 TOTP，該枚立即失效，不能再用。
- AC3.2.4 Given 已核准且完成第二因子的帳號，When 自動化走完登入，Then 可斷言進入已登入狀態。
- AC3.2.5 Given 第二因子挑戰尚未完成且中間狀態已逾時，When 再送出挑戰，Then 須重新開始登入。

### US3.3 bootstrap admin 維持單因子，demo 僅本機豁免

身為一般登入者，我想確定只有 bootstrap `admin` 能在任何環境跳過信箱與第二因子，demo 帳號只在本機豁免，以便 staging 上的一般帳號不會被豁免。

優先序：Must Have

相依：無

追溯：FR3.3

INVEST：豁免範圍獨立可測。

驗收：

- AC3.3.1 Given bootstrap `admin`，When 以 `username`＋密碼登入，Then 任何環境都可維持單因子，且不必綁定信箱。本機環境且現行不安全預設開關允許時，`ALLOW_INSECURE_DEFAULT_PERSONAS` 種下的 demo persona 也可維持單因子。
- AC3.3.2 Given staging，When 非 `admin` 的帳號登入，Then 不得套用 US3.3 的豁免。
- AC3.3.3 Given 一般已註冊帳號，When 在任何環境登入，Then 不得因為本機開關而跳過第二因子。

---

## US4 既有帳號綁定

### US4.1 既有 username 帳號強制綁定信箱、驗證並完成第二因子

身為一般登入者，我想在舊帳號第一次用 `username` 登入後，綁定尚未被使用的信箱、完成驗證，並完成第二因子，以便之後改走信箱或 Google 登入。

優先序：Must Have

相依：US2.4、US3.1

追溯：FR4.2、FR4.3、FR4.4、FR1.2

INVEST：綁定三步是同一過渡目標。

驗收：

- AC4.1.1 Given 既有帳號剛以 username 登入成功，When 尚未完成綁定，Then 必須綁定尚未被使用的信箱、完成信箱驗證，並完成第二因子綁定；未完成不得取得完整業務登入狀態。
- AC4.1.2 Given 要綁定的信箱已被其他帳號使用，When 送出綁定，Then 被拒絕，規則與新註冊的信箱唯一與正規化相同。
- AC4.1.3 Given 綁定已完成，When 下次登入，Then 不再接受該帳號的 `username`，須走信箱＋密碼或已對上的 Google，並再完成第二因子。

---

## US5 密碼重設與恢復

### US5.1 用已驗證信箱重設密碼且不解除第二因子

身為一般登入者，我想在忘記密碼時提交已綁定且已驗證的信箱並完成重設，以便能再次登入，同時第二因子仍然有效。

優先序：Must Have

相依：US1.1 或 US4.1

追溯：FR6、FR6.1、FR6.2、FR6.3、FR6.4

INVEST：重設是單一目標。

驗收：

- AC5.1.1 Given 帳號已綁定且已驗證信箱，When 提交該信箱申請重設，Then 系統寄出重設信或等價一次性重設連結／碼。
- AC5.1.2 Given 重設成功，When 用新密碼登入，Then 只更換密碼，下一次登入仍須完成 TOTP 或恢復碼。
- AC5.1.3 Given 既有帳號尚未綁定信箱，When 走信箱重設，Then 不被允許；須先完成 US4.1，或在仍允許時用 username 登入後再綁定。
- AC5.1.4 Given 任意信箱（無論是否已註冊），When 提交重設，Then 對外回應不揭露該信箱是否已註冊。
- AC5.1.5 Given staging 環境申請重設，When 查收，Then 真實信箱收得到重設信或等價一次性內容。

### US5.2 驗證器與恢復碼都不可用時無法登入

身為一般登入者，我想清楚知道恢復碼用完且驗證器也遺失時這次沒有自助或管理員重設第二因子的路，以便不會以為還能登入。

優先序：Must Have

相依：US3.1

追溯：FR7.3、FR7.4

INVEST：失敗結局獨立可測。

驗收：

- AC5.2.1 Given 恢復碼已全部失效且驗證器不可用，When 嘗試登入，Then 無法完成第二因子，也沒有自助或管理員重設他人第二因子的產品路徑。
- AC5.2.2 Given 一般登入者，When 尋找管理員代為重設第二因子的畫面或操作，Then 這次不提供該能力。

---

## US6 對外仍用 username 指人

### US6.1 登入後分享、成員、管理與側欄仍用 username

身為一般登入者，我想在登入識別字改成信箱之後，分享、成員清單、管理頁與側欄仍用 `username` 顯示與指定對象，以便邀請與協作方式不變。

優先序：Must Have

相依：US3.2

追溯：FR8、FR8.1、FR8.2、FR8.3、FR10.3、FR10.4

INVEST：顯示與指定方式是單一約束故事（Q6＝A）。

驗收：

- AC6.1.1 Given 已完整登入，When 開啟側欄，Then 顯示名稱是 `username`，不是信箱。
- AC6.1.2 Given 已完整登入，When 在分享或成員畫面指定對象，Then 仍以 `username` 搜尋或指定，不以信箱搜尋或指定。
- AC6.1.3 Given 已完整登入，When 讀取登入後探測（`/api/auth/me` 或等價），Then 仍回傳 `username`、`role`、`authorization_status`、`permissions`；可另回傳信箱，但不得拿掉 `username`。
- AC6.1.4 Given 成員列，When 查看顯示名，Then 仍取 `users.username`。

---

## Won't Have（本輪）

- 簡訊 OTP、WebAuthn、硬體金鑰、以信箱 OTP 當第二因子
- 管理員重設他人第二因子
- 分享／成員／管理改以信箱指人
- 取消管理員核准，或讓 Google 登入直接變 approved
- 管理員核准／拒絕的新故事（沿用現行，Q5＝A）
