# Requirements — 261225-email-mfa-auth

> 權威請求：把登入做成以信箱註冊並使用mfa雙因子驗證  
> 上游：`business-overview.md`、`architecture.md`、`code-structure.md`、`team-practices.md`  
> 作答來源：同目錄 `requirements-analysis-questions.md`（Q1–Q8、F1–F9）。Q2／Q3／Q7／F5 的 Other 原文保留在問題檔；產品行為以追問定案為準。

## 意圖分析

使用者要把現行「username＋密碼、成功即發完整 JWT」改成：以信箱識別帳號、註冊須驗證信箱、登入須完成 MFA。訪談把範圍擴大為兩條登入路（Google 免密碼、信箱＋密碼）、整套身分改走 Supabase Auth、第二因子為驗證器 App 的 TOTP，並補上密碼重設與 TOTP 恢復碼。

目標不是只加一個 email 欄，而是讓未完成第二因子的人拿不到可呼叫業務 API／大腦 WS 的完整登入狀態；既有只有 username 的帳號有可執行的過渡；分享／成員／管理畫面仍用 username 指人。

## 功能需求

### FR1 新帳號以信箱註冊

- **FR1.1** 新註冊必須同時提供尚未被使用的信箱與自訂 `username`。`username` 仍遵守現行規則：長度 3–20、只允許英文數字底線、存庫前轉小寫。[F4=A][business-overview]
- **FR1.2** 信箱在比對前必須正規化（至少去除首尾空白並轉小寫）。同一正規化信箱不得對應兩個帳號；衝突時拒絕註冊，錯誤須指出信箱已被使用，不得建立第二筆帳號。[F4=A]
- **FR1.3** 密碼註冊路徑必須先完成信箱驗證，才建立 `authorization_status=pending` 的帳號並進入等待核准。未驗證前不得發出可呼叫業務功能的完整登入狀態。[Q5=A]
- **FR1.4** 註冊成功後仍走現行管理員核准：核准前 `role` 可為空、業務權限不成立、前端進等待頁。拒絕仍依現行硬刪規則。[business-overview][假設：本站未改核准流]

### FR2 兩條登入路與第一因子

- **FR2.1** 登入頁必須同時提供 Google 登入與信箱＋密碼登入。[F1=A]
- **FR2.2** Google 登入不要求本系統密碼；通過 Google 之後仍必須完成 MFA，才算登入完成。[F1=A][Q2 Other，行為以 F1 為準]
- **FR2.3** 信箱＋密碼路徑：密碼通過後仍必須完成 MFA。密碼長度規則沿用現行 6–30，除非設計階段另有已核可變更。[F1=A]
- **FR2.4** 登入失敗不得區分「帳號不存在」與「密碼錯誤」到可枚舉帳號的程度；對外維持現行「帳號或密碼錯誤」等級的模糊失敗（Google 取消失敗則明示未完成 Google 登入）。[architecture]
- **FR2.5** 停用帳號（`is_active=false`）即使第一因子與 MFA 正確，仍不得進入產品，行為對齊現行 403。[business-overview]

### FR3 MFA（TOTP）

- **FR3.1** 第二因子為驗證器 App 產生的六位數 TOTP。未完成 TOTP（或 FR7 的恢復碼）前，不得發出可呼叫業務 HTTP 或升級大腦／collab WS 的完整登入狀態。[F3=A][architecture：現行無 MFA 中間狀態]
- **FR3.2** 一般使用者每次登入都必須完成 MFA，含新註冊與既有帳號完成綁定之後的登入。[Q4=B][F3=A]
- **FR3.3** bootstrap `admin` 在任何環境都以 `username`＋密碼單因子登入，不必綁定信箱，也不走 TOTP。`ALLOW_INSECURE_DEFAULT_PERSONAS` 種下的 demo persona 僅在現行不安全預設開關允許的本機環境可維持單因子。staging 上除 `admin` 以外的帳號不得套用此豁免。[Q4=B] 2026-12-26 使用者核可：先讓 `admin` 維持不走信箱。
- **FR3.4** 綁定 TOTP 時必須讓使用者完成一次成功驗證後，該帳號才算已啟用 MFA。未完成綁定不得視為已通過第二因子。[F3=A]
- **FR3.5** 錯誤或過期的 TOTP 必須拒絕，並允許在同一挑戰內重試；不得因一次錯誤碼就清掉已通過的第一因子以外的業務資料。[F3=A]

### FR4 既有 username 帳號過渡

- **FR4.1** 既有只有 `username`、尚無已驗證信箱的帳號，第一次仍可用 `username`＋密碼登入。[Q1=B][F8=A]
- **FR4.2** 該次登入成功後，必須強制綁定尚未被使用的信箱、完成信箱驗證，並完成 TOTP 綁定，之後才進入產品（若該帳號適用 FR3.2）。未完成綁定不得取得完整業務登入狀態。bootstrap `admin` 不適用本條。[F8=A]
- **FR4.3** 帳號完成信箱綁定後，登入不再接受該帳號的 `username` 作為登入識別字；改走信箱＋密碼或 Google（若該 Google 信箱已對上此帳號）。bootstrap `admin` 仍接受 `username` 登入。[Q1=B][F8=A]
- **FR4.4** 既有帳號綁定信箱時，同樣適用 FR1.2 的唯一與正規化規則。[F8=A]

### FR5 Google 新帳號

- **FR5.1** 以 Google 登入且本系統尚無對應帳號時，必須建立新帳號，並要求補上符合 FR1.1 的自訂 `username`。[F1=A][F4=A]
- **FR5.2** Google 提供的信箱視為已驗證，不必再寄一封本系統驗證信。[F6=A]
- **FR5.3** Google 新帳號仍為 `pending`，須管理員核准後才能使用業務功能。[F6=A]
- **FR5.4** Google 新帳號在進入產品前仍須完成 TOTP 綁定與挑戰（FR3.4、FR3.1），豁免僅適用 FR3.3。[F1=A][Q4=B]

### FR6 密碼重設

- **FR6.1** 必須提供忘記密碼流程：使用者提交已綁定且已驗證的信箱後，系統寄出重設信或等價一次性重設連結／碼。[Q7 Other：建立重設密碼功能]
- **FR6.2** 重設成功只更換密碼，不解除 MFA。重設後下一次登入仍須完成 TOTP 或恢復碼。[F7=A][F9=A]
- **FR6.3** 未綁定信箱的既有帳號不得走信箱重設；須先完成 FR4 綁定，或使用仍被允許的 username 登入後再綁定。[F8=A]
- **FR6.4** 重設請求的對外回應不得揭露該信箱是否已註冊。[corner：身分]

### FR7 TOTP 恢復碼

- **FR7.1** 帳號完成 TOTP 綁定時，必須產生一組一次性恢復碼並只在該次向使用者展示。[F9=A]
- **FR7.2** 登入挑戰接受一枚尚未使用的恢復碼，效力等同一次成功的 TOTP。使用後該枚立即失效。[F9=A]
- **FR7.3** 本輪不提供管理員重設他人 MFA 的產品能力。[F9=A，未選 B／C]
- **FR7.4** 恢復碼遺失且驗證器也不可用時，本輪沒有自助或管理員恢復路徑；需求不假裝仍能登入。[F9=A][範圍外見下]

### FR8 對外仍以 username 指人

- **FR8.1** 分享、成員清單、管理頁、側欄顯示名稱繼續使用 `username`，不改為以信箱搜尋或指定對象。[Q6=B]
- **FR8.2** 成員 `display_name` 仍取 `users.username`（`membership_service.py` 現況）。[code-structure／membership 現況]
- **FR8.3** 登入識別字改信箱，不改變 FR8.1 的顯示與邀請／分享指定方式。[Q6=B][F4=A]

### FR9 身分由 Supabase Auth 承擔

- **FR9.1** 註冊、Google 登入、信箱驗證、密碼、密碼重設、TOTP 與寄信，由 Supabase Auth 承擔。Cloud-360 只接受已完成其登入與 MFA 挑戰的狀態，再套用本系統的 pending、停用與 RBAC。[F2=A]
- **FR9.2** 業務 HTTP 與大腦／collab WS 不得接受「只通過第一因子、尚未完成 MFA」的狀態。[F2=A][FR3.1]
- **FR9.3** 本系統 `users` 列仍是授權與專案歸屬的主體；必須能把 Supabase 身分對到唯一的本系統使用者。對應失敗時拒絕進入，不得開匿名業務工作階段。[F2=A]
- **FR9.4** staging 必須能真實寄出驗證信、重設信與 Supabase 流程所需郵件；本機必須有可驗證「有寄出／寄失敗」的方式（真實信箱或供應商提供的本機／開發收件方式）。[Q8=A]

### FR10 畫面與契約可見行為

- **FR10.1** `/login` 必須出現信箱欄（新註冊與信箱登入）、Google 登入入口，以及 MFA 挑戰步驟。既有帳號在完成 FR4 前仍看得到 username 登入欄。[Q1=B][F1=A][F8=A]
- **FR10.2** 註冊畫面必須同時收集 `username`、信箱、密碼與申請角色（角色申請沿用現行）。[F4=A][business-overview]
- **FR10.3** `/api/auth/me`（或等價已登入探測）在完整登入後仍回傳 `username`、`role`、`authorization_status`、`permissions`。是否另回傳信箱由設計決定，但不得拿掉 `username`，以免 FR8 畫面失去顯示名。[Q6=B]
- **FR10.4** 新增或改寫的認證 HTTP 契約必須進入 OpenAPI；前端消費欄位變更須能被 ui-regression 斷言信箱欄與已登入狀態（practices Q6=A：第二因子若出現則同案走完）。

## 非功能需求

- **NFR1 測試底線**：新或改的認證 HTTP 端點須有 TestClient，斷言 status 與回應欄位集合（practices Q3=A）。不把認證端點升級成 C1 多向案例義務。
- **NFR2 寄信分桶**：CI 與單元測試 stub／mock 寄信埠；真實寄信走手動＋TCMS（practices Q5=A）。本 NFR 不免除 FR9.4 的 staging／本機真實寄出。
- **NFR3 e2e**：ui-regression 至少斷言登入頁出現信箱欄，且完成必要第二因子後進入已登入狀態（practices Q6=A）。
- **NFR4 PBT**：不把信箱正規化或 TOTP／恢復碼驗證列入 ADR-0006 PBT 硬約束清單；這些函式沿用一般 unittest（practices Q4=A）。IaC generator、cost calculator、agent routing 的既有 PBT 義務不變。
- **NFR5 Redis 測試閘門**：`tests_redis` 維持不在 CI（practices Q7=A）。若 MFA 挑戰狀態用 Redis，以 unit／TestClient 覆蓋應用層。
- **NFR6 TCMS**：construction 仍須跑完 `tcms-test-cases`（practices Q8=A），即使 classic 計畫列 Skip。
- **NFR7 秘密**：Supabase URL、anon／service 金鑰、Google OAuth 客戶端秘密不得寫進版控，不得出現在日誌或前端錯誤原文。非 local 缺漏必要設定時啟動失敗並指出缺的鍵名。[ADR-0006][repo contract]
- **NFR8 工作階段**：未完成 MFA 的中間狀態必須有失效時間；逾時後須重新開始登入。完整登入狀態的撤銷與 TTL 由設計決定，但不得長過「未完成 MFA 卻能打業務 API」。
- **NFR9 時間**：TOTP 驗證必須使用受信任時鐘，並允許業界常用的短時窗；時窗大小由設計寫死並可測。
- **NFR10 文件同步**：若新增或變更資料表／欄位或部署必知 seed，必須同步 `schema_rbac.sql` 與 `DEPLOY.md`；本機前置若變，同步 `LOCAL-DEV.md`。[project.md Mandated]
- **NFR11 設定契約**：新增的 Supabase／Google／郵件相關環境變數必須寫進對應的 `backend/.env.example` 與部署範本，且不得把本機 localhost 值寫進部署設定。[env contract]

## ADR-0006 security baseline 四面向

| 面向 | 判定 | 處置 |
|---|---|---|
| IAM | **適用** | 登入改信箱／Google＋TOTP；完整工作階段仍受 pending、停用、RBAC 約束（FR3、FR9）。本輪不做管理員重設他人 MFA（FR7.3）。 |
| Encryption | **適用** | 密碼、TOTP 種子、恢復碼、OAuth／Supabase 金鑰不得明文入庫或入日誌；傳輸走 HTTPS（staging）與既有本機開發例外。 |
| Network exposure | **適用（新增）** | 新增對 Supabase Auth 與 Google OAuth 的外連；回呼 URL 必須列入允許清單。不把 Supabase service 金鑰暴露給瀏覽器。 |
| Audit logging | **適用** | 註冊、驗證信、登入成功／失敗、MFA 成功／失敗、密碼重設、恢復碼使用、既有帳號綁定信箱，須留可區分事件；日誌不含密碼、TOTP、恢復碼、重設密鑰。 |

Property-based testing：見 NFR4。本 intent 不改 IaC／cost／agent routing 核心。

## 限制

- 文件與本需求用繁體中文；程式識別字維持英文。
- 整合主幹為 `ut`；工作分支 `luojingting/feat/email-mfa-auth`。
- 雲端供應商 production 與 production credentials 仍在範圍外。
- 路徑不得含 `prod`／`production`／`secrets`。
- 測試方法論維持 practices 核可的 `custom`。
- walking skeleton 維持關閉（practices Q1=A）。

## 假設

- **A1** 現行 pending／核准／拒絕硬刪維持不變；本站問題檔前言已預設沿用，使用者未改口。
- **A2** 既有帳號完成信箱綁定後，若 Google 帳號信箱與已驗證信箱相同，允許走 Google 登入再加 MFA。此點未單獨立題，若否決須在閘門提出。
- **A3** Cloud-360 仍以本系統 `users.id` 作為專案、分享、RBAC 的主鍵；Supabase user id 只作為登入對應，不取代業務外鍵。
- **A4** 信箱正規化採去空白＋小寫；不做 Gmail 點號或加號別名合併，除非後續設計另定。
- **A5** 恢復碼數量、字元集與雜湊方式由設計決定，但必須滿足 FR7.1–FR7.2。
- **A6** 本機「可驗證寄出」可用供應商開發收件匣或同等機制，不強制本機架 SMTP。

## 範圍外

- WebAuthn、硬體金鑰、簡訊 OTP。
- 信箱 OTP 作為第二因子（F7 維持 TOTP）。
- 管理員重設他人 MFA（F9 未選）。
- 分享／成員／管理改以信箱指人（Q6=B）。
- 取消管理員核准或讓 Google 登入直接變 approved（F6=A）。
- 把 `tests_redis` 納入 CI。
- 原生行動 App、production 雲端憑證。
- 本輪重做側欄或 RBAC story 矩陣（除非對應登入後 `/me` 契約所必需的欄位）。

## Open questions

- **OQ1** Cloud-360 業務 API 最終要驗證 Supabase access token，還是由後端換成現行自簽 JWT。屬設計；但必須滿足 FR9.1–FR9.2。
- **OQ2** Supabase 專案、Google OAuth 用戶端由誰建立、staging 回呼網域用 `cloud360.danniel.cc` 或另開。屬環境與設計；金鑰仍不得入庫。
- **OQ3** 既有帳號第一次 username 登入時，密碼驗證發生在舊雜湊、匯入 Supabase、或一次性遷移工具。屬設計；必須滿足 FR4。
- **OQ4** `/me` 是否新增 `email`、`mfa_enabled` 欄。屬契約設計；FR10.3 只鎖不得拿掉 `username`。
- **OQ5** A2（綁定後同信箱 Google 登入）若與實作衝突，需在設計前回本需求修正。

## 追溯

| 需求 | 來源 |
|---|---|
| FR1 | 權威請求；F4=A；Q5=A；`business-overview.md` |
| FR2 | F1=A；Q2 Other（以 F1 收斂） |
| FR3 | F3=A；Q4=B；`architecture.md` |
| FR4 | Q1=B；F8=A |
| FR5 | F1=A；F6=A；F4=A |
| FR6 | Q7 Other；F7=A |
| FR7 | F9=A |
| FR8 | Q6=B；`code-structure.md` 所述 username 顯示 |
| FR9 | F2=A；Q8=A |
| FR10 | Q1=B；F8=A；practices Q6=A |
| NFR1–NFR6 | `team-practices.md` 與 practices Q3–Q8＝A |
| NFR7–NFR11 | ADR-0006；project.md schema／env 契約 |
