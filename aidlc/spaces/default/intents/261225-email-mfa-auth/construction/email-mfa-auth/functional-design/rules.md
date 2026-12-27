# 業務規則

單元 `email-mfa-auth`。判斷以本檔 YAML 為準。來源含 `requirements`、`components`、`contract-summary`、`unit-of-work` 與 `unit-of-work-story-map`。

## 規則清單


```yaml
rules:
  - id: BR1.1
    statement: 新註冊必須同時提供尚未被使用的信箱與合規 username。
    category: validation
    applies_to: PendingSignup
    trigger: 送出密碼註冊
    logic: IF username 長度 3–20、只含英文數字底線，且信箱與 username 都尚未被 User 或未過期 PendingSignup 使用，THEN 接受註冊申請。username 存庫前轉小寫。
    violation: 欄位不合法則指出該欄並保留已填內容；username 已被使用則拒絕。
    source: FR1.1
  - id: BR1.2
    statement: 信箱比對前正規化，同一正規化信箱不得對應兩個帳號。
    category: constraint
    applies_to: User
    trigger: 註冊或舊帳號綁定信箱
    logic: IF 信箱去除首尾空白並轉小寫後，已被其他 User 或未過期 PendingSignup 使用，THEN 拒絕。不做點號或加號別名合併。
    violation: 錯誤指出信箱已被使用，不建立第二筆帳號。
    source: FR1.2
  - id: BR1.3
    statement: 密碼註冊必須先完成信箱驗證，才建立 pending 帳號。
    category: policy
    applies_to: PendingSignup
    trigger: 註冊送出成功或點驗證連結
    logic: IF 註冊送出成功，THEN 只建立 PendingSignup 並寄驗證信，next 為 verify_email，不發完整登入。IF 驗證連結有效，THEN 建立 authorization_status 為 pending 的 User，之後仍須第二因子。
    violation: 未驗證前不能進入業務功能，也不能取得完整登入狀態。
    source: FR1.3
  - id: BR1.4
    statement: 註冊成功後仍走現行管理員核准。
    category: authorization
    applies_to: User
    trigger: 信箱驗證完成或 Google 新帳號補完 username
    logic: IF 帳號剛建立，THEN authorization_status 為 pending、role 可為空、業務權限不成立，前端進等待核准。拒絕仍依現行硬刪。
    violation: pending 帳號不得使用業務功能。
    source: FR1.4
  - id: BR1.5
    statement: 驗證信寄出失敗時不得假裝已寄出。
    category: policy
    applies_to: EmailLink
    trigger: 註冊或綁定後寄驗證信
    logic: IF 寄信失敗，THEN 畫面顯示失敗並可再試，不把狀態改成已寄出。
    violation: 不得顯示已寄出。
    source: FR9.4
  - id: BR2.1
    statement: 登入頁同時提供 Google 與信箱加密碼；未綁定舊帳號仍看得到 username 欄。
    category: policy
    applies_to: User
    trigger: 開啟登入頁
    logic: IF 開啟登入頁，THEN 顯示信箱欄、密碼欄與 Google 入口。尚未完成信箱綁定的舊帳號入口仍在。
    violation: 缺任一已核准入口即不符合登入頁。
    source: FR2.1
  - id: BR2.2
    statement: 密碼通過或 Google 通過後仍須第二因子，才算登入完成。
    category: authorization
    applies_to: AuthChallenge
    trigger: 第一因子成功
    logic: IF 信箱加密碼或 Google 第一因子成功，且帳號不適用本機豁免，THEN 建立 5 分鐘挑戰，不發完整登入憑證。
    violation: 只通過第一因子不得呼叫業務功能。
    source: FR2.2
  - id: BR2.3
    statement: 登入失敗不得區分帳號不存在與密碼錯誤。
    category: policy
    applies_to: User
    trigger: 信箱或舊帳號密碼登入失敗
    logic: IF 帳號不存在或密碼錯誤，THEN 對外同一句「帳號或密碼錯誤」等級。Google 取消則明示未完成 Google 登入。
    violation: 不得回傳可枚舉帳號是否存在的差異訊息。
    source: FR2.4
  - id: BR2.4
    statement: 停用帳號即使兩因子正確也不得進入產品。
    category: authorization
    applies_to: User
    trigger: 第一因子與第二因子都正確之後
    logic: IF is_active 為 false，THEN 拒絕進入，行為對齊現行 403。
    violation: 不得發出完整登入狀態。
    source: FR2.5
  - id: BR2.5
    statement: 已完成信箱綁定的帳號不再接受 username 登入。
    category: policy
    applies_to: User
    trigger: 以 username 登入
    logic: IF 該帳號已有已驗證信箱，THEN 拒絕 username 登入，須改走信箱加密碼或已對上的 Google。
    violation: 已綁定帳號的 username 登入被拒絕。
    source: FR4.3
  - id: BR3.1
    statement: 未完成 TOTP 或未使用恢復碼前，不得發出完整登入狀態。
    category: authorization
    applies_to: AuthChallenge
    trigger: 呼叫業務 HTTP 或升級大腦或協作連線
    logic: IF 呼叫者只持有挑戰識別或只通過第一因子，THEN 拒絕。完整登入憑證的 sub 仍為 username。
    violation: 業務 HTTP、大腦連線與協作連線都拒絕。
    source: FR3.1
  - id: BR3.2
    statement: 一般使用者每次登入都必須完成第二因子。
    category: policy
    applies_to: User
    trigger: 新註冊、Google 新帳號或已綁定帳號登入
    logic: IF 帳號不適用本機豁免，THEN 每次登入都要 TOTP 或一枚未使用恢復碼。
    violation: 跳過第二因子不得進入產品。
    source: FR3.2
  - id: BR3.3
    statement: bootstrap admin 任何環境可維持單因子；demo persona 僅本機豁免。
    category: authorization
    applies_to: User
    trigger: 登入
    logic: IF 帳號是 bootstrap admin，THEN 任何環境都以 username 加密碼直接完整登入，不必綁定信箱。IF 本機且現行不安全預設開關允許，且帳號是 demo persona，THEN 登入可直接完整登入。staging 上非 admin 帳號不得豁免。一般註冊帳號在任何環境都不得豁免。
    violation: 不符合豁免條件卻跳過第二因子時拒絕。
    source: FR3.3
  - id: BR3.4
    statement: 綁定驗證器必須先成功驗證一次，才算已啟用第二因子。
    category: policy
    applies_to: User
    trigger: 開始或確認綁定
    logic: IF 尚未完成一次成功的六位數驗證，THEN mfa_enabled 維持 false，不得視為已通過第二因子。
    violation: 未完成綁定不得進入產品。
    source: FR3.4
  - id: BR3.5
    statement: 錯誤或過期的 TOTP 拒絕，並允許在同一未逾時挑戰內重試。
    category: validation
    applies_to: AuthChallenge
    trigger: 提交六位數
    logic: IF 挑戰未逾時且六位數錯誤或不在前後各 1 步時窗內，THEN 拒絕並留在同一挑戰。時窗以受信任時鐘計算，一步 30 秒。
    violation: 顯示驗證碼不正確或已過期，不必重做第一因子。連續錯 5 次後該挑戰作廢，須重新登入。
    source: FR3.5
  - id: BR3.6
    statement: 挑戰 5 分鐘後失效，須重新登入。
    category: constraint
    applies_to: AuthChallenge
    trigger: 提交挑戰或再次進入挑戰步驟
    logic: IF 現在時間已到或超過 expires_at，THEN 挑戰作廢，回到登入，須重新開始。
    violation: 逾時後不得再接受該挑戰。
    source: NFR8
  - id: BR4.1
    statement: 尚未綁定信箱的舊帳號第一次仍可用 username 加密碼登入。
    category: policy
    applies_to: User
    trigger: 舊帳號登入
    logic: IF 帳號尚無已驗證信箱，且 username 與密碼由本系統現行雜湊核對成功，THEN 進入強制綁定，不發完整業務登入。
    violation: 密碼錯誤時維持模糊失敗。
    source: FR4.1
  - id: BR4.2
    statement: 舊帳號登入成功後必須綁定信箱、驗證並完成第二因子。
    category: policy
    applies_to: User
    trigger: 舊帳號第一因子成功
    logic: IF 舊帳號尚未完成綁定，THEN 依序綁定尚未被使用的信箱、完成驗證、綁定驗證器並保存恢復碼。未完成不得取得完整業務登入。
    violation: 跳過任一步都不得進入產品。
    source: FR4.2
  - id: BR4.3
    statement: 舊帳號綁定信箱適用與註冊相同的唯一與正規化規則。
    category: constraint
    applies_to: User
    trigger: 送出舊帳號綁定信箱
    logic: IF 正規化信箱已被使用，THEN 拒絕，規則同 BR1.2。
    violation: 錯誤指出信箱已被使用。
    source: FR4.4
  - id: BR4.4
    statement: 綁定完成後，密碼改由外部身分核對，本系統不再用舊雜湊當登入依據。
    category: policy
    applies_to: User
    trigger: 舊帳號完成信箱綁定
    logic: IF 信箱已驗證且外部身分已對上，THEN 之後信箱加密碼登入改核對外部身分密碼。舊雜湊不再用於登入。
    violation: 不得在綁定完成後繼續只靠舊雜湊發出登入挑戰。
    source: FR9.1
  - id: BR5.1
    statement: Google 新帳號必須補上合規 username，且不要求本系統密碼。
    category: validation
    applies_to: User
    trigger: Google 首次成功
    logic: IF 本系統尚無對應帳號，THEN 要求補上符合 BR1.1 的 username。未補完就離開時，下次 Google 登入回到補資料。
    violation: username 不合規或已被使用則拒絕。
    source: FR5.1
  - id: BR5.2
    statement: Google 提供的信箱視為已驗證，不必再寄本系統驗證信。
    category: policy
    applies_to: User
    trigger: Google 新帳號建立
    logic: IF Google 已提供信箱，THEN email_verified 為 true，不再寄本系統驗證信。
    violation: 不得要求 Google 新帳號再走本系統驗證信才能 pending。
    source: FR5.2
  - id: BR5.3
    statement: Google 新帳號仍為 pending，且進入產品前仍須第二因子。
    category: authorization
    applies_to: User
    trigger: Google 新帳號補完 username
    logic: IF Google 新帳號已建立，THEN 仍為 pending，並須完成綁定與挑戰，除非適用 BR3.3。
    violation: 不得因 Google 登入直接變 approved 或跳過第二因子。
    source: FR5.3
  - id: BR5.4
    statement: Google 取消或未完成時明示未完成，且不進入產品。
    category: policy
    applies_to: AuthChallenge
    trigger: Google 回呼取消或失敗
    logic: IF 使用者取消或未完成 Google 登入，THEN 明示未完成 Google 登入，不建立挑戰。
    violation: 不得當成已通過第一因子。
    source: FR2.4
  - id: BR6.1
    statement: 忘記密碼只接受已綁定且已驗證的信箱，並寄出一次性重設連結。
    category: policy
    applies_to: EmailLink
    trigger: 提交重設申請
    logic: IF 信箱已綁定且已驗證，THEN 寄出重設信，連結打開 /login 同一張卡並帶入重設憑證。憑證 1 小時內有效。
    violation: 未綁定舊帳號不得走信箱重設。
    source: FR6.1
  - id: BR6.2
    statement: 重設成功只換密碼，不解除第二因子。
    category: policy
    applies_to: User
    trigger: 以有效重設憑證更換密碼
    logic: IF 重設成功，THEN 只更換密碼。下一次登入仍須 TOTP 或恢復碼。
    violation: 不得因重設而關閉 mfa_enabled 或作廢恢復碼。
    source: FR6.2
  - id: BR6.3
    statement: 重設請求的對外回應不得揭露該信箱是否已註冊。
    category: policy
    applies_to: EmailLink
    trigger: 提交任意信箱申請重設
    logic: IF 收到重設申請，THEN 無論信箱是否存在，對外同一形狀與同一句說明。
    violation: 不得回傳該信箱未註冊或尚未綁定。
    source: FR6.4
  - id: BR7.1
    statement: 綁定完成時產生 10 枚一次性恢復碼，只在該次展示。
    category: policy
    applies_to: RecoveryCode
    trigger: 綁定驗證器成功
    logic: IF 一次成功 TOTP 完成綁定，THEN 產生 10 枚恢復碼並只在該次列出全部。使用者勾選已保存後才能繼續。本系統只保存雜湊。
    violation: 未確認保存不得進入完整登入。之後不再重示原文。
    source: FR7.1
  - id: BR7.2
    statement: 一枚未使用恢復碼效力等同一次成功 TOTP，用過立即失效。
    category: policy
    applies_to: RecoveryCode
    trigger: 挑戰中提交恢復碼
    logic: IF 恢復碼尚未使用且雜湊相符，THEN 視同第二因子成功，該枚立即失效。
    violation: 已使用或不相符的碼拒絕，並留在同一未逾時挑戰。
    source: FR7.2
  - id: BR7.3
    statement: 本輪不提供管理員重設他人第二因子。
    category: authorization
    applies_to: User
    trigger: 尋找重設他人第二因子的操作
    logic: IF 任何人尋找管理員代為重設第二因子，THEN 沒有該畫面或操作。
    violation: 不得提供該能力。
    source: FR7.3
  - id: BR7.4
    statement: 恢復碼用盡且驗證器不可用時，本輪無法登入。
    category: policy
    applies_to: User
    trigger: 第二因子挑戰
    logic: IF 沒有可用驗證器且沒有未使用恢復碼，THEN 無法完成第二因子，也沒有自助恢復路。
    violation: 不得假裝仍能登入。
    source: FR7.4
  - id: BR8.1
    statement: 分享、成員、管理與側欄繼續用 username 指人與顯示。
    category: policy
    applies_to: User
    trigger: 開啟側欄、分享、成員或管理畫面
    logic: IF 已完整登入，THEN 顯示名與指定對象仍用 username，不以信箱搜尋或指定。成員 display_name 仍取 users.username。
    violation: 不得改成以信箱當人名或搜尋鍵。
    source: FR8.1
  - id: BR8.2
    statement: 登入後探測不得拿掉 username，並另回傳 email 與 mfa_enabled。
    category: constraint
    applies_to: User
    trigger: 讀取登入後探測
    logic: IF 持有完整登入憑證，THEN 回傳 username、role、authorization_status、permissions、email、mfa_enabled。舊帳號尚未綁定時 email 可為空。
    violation: 未完整登入回 401。停用回 403。
    source: FR10.3
  - id: BR9.1
    statement: 只有 next 為 session 時才帶完整登入憑證。
    category: constraint
    applies_to: AuthChallenge
    trigger: 登入、註冊、Google、挑戰或綁定成功回應
    logic: IF 回應 next 不是 session，THEN 不得出現可打業務的 access_token。挑戰識別不得當業務 Bearer。
    violation: 呼叫業務功能被拒絕。
    source: FR9.2
  - id: BR9.2
    statement: 外部身分對不到唯一本系統使用者時拒絕進入。
    category: authorization
    applies_to: User
    trigger: Google 或外部身分登入對應
    logic: IF 外部身分對不到唯一本系統使用者，THEN 拒絕，不開匿名業務工作階段。
    violation: 不得進入產品。
    source: FR9.3
  - id: BR9.3
    statement: 這次上線後所有舊的完整登入憑證立即失效。
    category: policy
    applies_to: User
    trigger: 切換到必須完成第二因子的版本
    logic: IF 憑證是切換前發出的，THEN 業務 HTTP、大腦與協作連線都拒絕，持有人須重新登入並完成第二因子。切換後新發的完整登入憑證仍維持現行 8 小時。
    violation: 舊憑證不得繼續打業務。
    source: FR3.1
  - id: BR10.1
    statement: 登入失敗、第二因子錯誤與寄信都有次數上限。
    category: constraint
    applies_to: AttemptWindow
    trigger: 登入失敗、提交第二因子或寄驗證信／重設信
    logic: IF 同一來源加正規化識別字在 15 分鐘內登入失敗達 5 次，或同一挑戰第二因子錯誤達 5 次，或同一正規化信箱同一用途 1 小時內已寄 3 封，THEN 拒絕並請稍後再試。重設申請即使被上限擋住，對外仍不揭露信箱是否存在。
    violation: 超過上限的請求被拒絕，不繼續核對或寄信。
    source: FR2.4
  - id: BR10.2
    statement: 註冊、驗證、登入、第二因子、重設、恢復碼與綁定留下可區分稽核，且不含秘密。
    category: policy
    applies_to: AuditEvent
    trigger: 上述操作成功或失敗
    logic: IF 發生這些事件，THEN 寫入對應 action。日誌不含密碼、TOTP、恢復碼、重設密鑰或完整信箱。
    violation: 缺事件或把秘密寫進日誌都不合格。
    source: NFR7
  - id: BR10.3
    statement: 瀏覽器不直連外部身分服務，也不持有可管理使用者的金鑰。
    category: policy
    applies_to: User
    trigger: 註冊、登入、Google、驗證、重設或第二因子
    logic: IF 瀏覽器要做這些操作，THEN 一律經本系統轉送。
    violation: 畫面不得持有或送出管理金鑰。
    source: FR9.1
  - id: BR10.4
    statement: 同一帳號開出新的第一因子挑戰時，先前未完成挑戰作廢。
    category: constraint
    applies_to: AuthChallenge
    trigger: 同一帳號再次通過第一因子
    logic: IF 該帳號已有未完成挑戰，THEN 舊挑戰作廢，只承認最新一張。兩個分頁不得同時用舊挑戰完成登入。
    violation: 舊挑戰再提交時要求重新登入。
    source: NFR8
```

## 規則摘要

| 編號 | 類別 | 要旨 |
|---|---|---|
| BR1.1–BR1.5 | 驗證／約束／政策 | 註冊、信箱唯一、先驗證再建 pending、核准、寄信失敗 |
| BR2.1–BR2.5 | 政策／授權 | 兩條登入路、第一因子後挑戰、模糊失敗、停用、綁定後拒 username |
| BR3.1–BR3.6 | 授權／驗證／約束 | 未完成第二因子不得發完整登入、每次 MFA、本機豁免、綁定、時窗、5 分鐘逾時 |
| BR4.1–BR4.4 | 政策／約束 | 舊帳號 username 過渡與綁定後改外部核對密碼 |
| BR5.1–BR5.4 | 驗證／政策／授權 | Google 新帳號、已驗證信箱、pending、取消 |
| BR6.1–BR6.3 | 政策 | 重設落點、不解除 MFA、不揭露信箱 |
| BR7.1–BR7.4 | 政策／授權 | 10 枚恢復碼、一次性、無管理員重設、用盡即無法登入 |
| BR8.1–BR8.2 | 政策／約束 | 對外仍用 username；`/me` 保留 username |
| BR9.1–BR9.3 | 約束／授權／政策 | next=session、對應失敗、舊憑證失效 |
| BR10.1–BR10.4 | 約束／政策 | 次數上限、稽核、瀏覽器不直連、新挑戰作廢舊挑戰 |
